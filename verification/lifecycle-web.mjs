import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { join } from 'node:path';

const [base, output, englishAudio] = process.argv.slice(2);
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE);
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_BINARY,
  args: ['--disable-background-networking', '--autoplay-policy=user-gesture-required'] });
const context = await browser.newContext({ viewport: { width: 1440, height: 950 }, reducedMotion: 'reduce',
  serviceWorkers: 'block', acceptDownloads: true });
const page = await context.newPage();
page.setDefaultTimeout(12000);
const origin = new URL(base).origin;
const external = [], failures = [], calls = [], created = new Set();
await mkdir(output, { recursive: true });
await context.route('**/*', route => {
  const url = new URL(route.request().url());
  if (url.origin !== origin && ['https:', 'http:'].includes(url.protocol)) {
    external.push(url.origin);
    return route.abort('internetdisconnected');
  }
  calls.push(`${route.request().method()} ${url.pathname}`);
  return route.continue();
});

await context.addInitScript(waveform => {
  const probe = window.lifecycleProbe = { tracks: [], voices: [] };
  const nativeSpeak = speechSynthesis.speak.bind(speechSynthesis);
  speechSynthesis.speak = utterance => {
    utterance.addEventListener('start', () => probe.voices.push(utterance.voice?.localService === true));
    return nativeSpeak(utterance);
  };
  Object.defineProperty(navigator.mediaDevices, 'getUserMedia', { value: async constraints => {
    if (!constraints.audio) throw new DOMException('Controlled microphone fixture only', 'NotAllowedError');
    const audio = new AudioContext();
    const output = audio.createMediaStreamDestination();
    const bytes = Uint8Array.from(atob(waveform), char => char.charCodeAt(0));
    const buffer = await audio.decodeAudioData(bytes.buffer);
    probe.tracks.push(output.stream.getAudioTracks()[0]);
    probe.play = async () => {
      await audio.resume();
      const recorded = audio.createBufferSource();
      recorded.buffer = buffer;
      recorded.connect(output);
      await new Promise(resolve => { recorded.onended = resolve; recorded.start(); });
    };
    return output.stream;
  } });
}, (await readFile(englishAudio)).toString('base64'));

page.on('pageerror', error => failures.push(error.message));
page.on('response', async response => {
  if (new URL(response.url()).pathname === '/api/cases' && response.request().method() === 'POST' && response.ok()) {
    created.add((await response.json()).case_id);
  }
});
const json = async response => {
  if (!response.ok()) throw new Error(`${response.status()}: ${await response.text()}`);
  return response.json();
};
const responseFor = (path, method = 'POST', kind) => page.waitForResponse(response =>
  new URL(response.url()).pathname === path && response.request().method() === method &&
    (!kind || response.request().postDataJSON()?.kind === kind), { timeout: 25000 });
const get = path => page.request.get(`${origin}/api${path}`).then(json);
const post = (path, data) => page.request.post(`${origin}/api${path}`, { data }).then(json);
const button = name => page.getByRole('button', { name, exact: true });
const visible = locator => locator.waitFor({ state: 'visible', timeout: 18000 });
const turn = async text => {
  const input = page.getByRole('textbox', { name: /Say or type/ });
  await input.fill(text);
  await input.press('Enter');
};
const fixture = type => `fixtures/fictional-${type.startsWith('repayment-') ? type : `lifecycle-${type}`}.pdf`;
const capture = (name, where) => where.screenshot({ path: join(output, `${name}.png`) });
const report = {};
let savedCase;

try {
  const creation = responseFor('/api/cases');
  await page.goto(origin);
  const caseId = (await json(await creation)).case_id;
  const prefix = `/cases/${caseId}`;
  const lifecycle = () => get(`${prefix}/lifecycle`);
  const costs = () => get(`${prefix}/costs`);
  const claims = async () => (await get(prefix)).claims;
  const protectedPage = await page.request.get(origin);
  assert.match(protectedPage.headers()['content-security-policy'] ?? '', /connect-src 'self'/);
  assert.equal(await page.evaluate(() => fetch('https://example.com/directive-23-offline').then(() => true, () => false)), false);
  assert.deepEqual(external, []);
  const deniedOrigin = await page.request.post(`${origin}/api/cases`, {
    data: {}, headers: { Origin: 'https://other.invalid', 'Sec-Fetch-Site': 'cross-site' },
  });
  assert.equal(deniedOrigin.status(), 403);
  const deniedHost = await page.request.get(`${origin}/api/health`, { headers: { Host: 'other.invalid' } });
  assert.equal(deniedHost.status(), 400);
  const tooLarge = await page.request.post(`${origin}/api/cases`, {
    data: Buffer.alloc(1024 * 1024 + 1, 32), headers: { 'Content-Type': 'application/json' },
  });
  assert.equal(tooLarge.status(), 413);
  const malformed = async (path, mimeType, name, bytes, multipart = {}) => page.request.post(`${origin}${path}`, {
    multipart: { ...multipart, file: { name, mimeType, buffer: Buffer.from(bytes) } },
  });
  const badDocument = await malformed('/api/documents', 'application/pdf', 'invalid.pdf', 'not a document', { case_id: caseId });
  const badAudio = await malformed('/api/voice/transcribe', 'audio/wav', 'invalid.wav', 'not a recording');
  assert.ok([400, 415, 422].includes(badDocument.status()), await badDocument.text());
  assert.ok([400, 415, 422].includes(badAudio.status()), await badAudio.text());
  const ocrCase = (await post('/cases', {})).case_id;
  created.add(ocrCase);
  const ocr = await json(await page.request.post(`${origin}/api/documents`, { multipart: {
    case_id: ocrCase, file: { name: 'fictional-two-page.pdf', mimeType: 'application/pdf',
      buffer: await readFile('submission/fictional-ocr-upload-v1.pdf') },
  } }));
  assert.deepEqual(ocr.pages.map(item => item.method), ['ocr', 'ocr']);
  const openedOriginal = await page.request.get(`${origin}/api/documents/${ocr.id}/file?case_id=${ocrCase}`);
  assert.equal(openedOriginal.status(), 200);
  assert.match(openedOriginal.headers()['content-type'], /application\/pdf/);
  assert.equal(openedOriginal.headers()['cache-control'], 'no-store');
  report.security = { deniedOriginStatus: deniedOrigin.status(), deniedHostStatus: deniedHost.status(),
    oversizedStatus: tooLarge.status(), malformedDocumentStatus: badDocument.status(), malformedAudioStatus: badAudio.status(),
    ocrPages: ocr.pages.map(({page,method}) => ({page,method})), privateInlineDocument: true };
  await visible(page.getByText('Voice ready on this device', { exact: true }));
  await page.getByRole('combobox', { name: 'Spoken reply language' }).selectOption('en');
  const localVoice = await page.waitForFunction(() => speechSynthesis.getVoices().some(voice =>
    voice.localService && /^en(?:-|$)/i.test(voice.lang)), undefined, { timeout: 4000 }).then(() => true, () => false);
  const transcription = responseFor('/api/voice/transcribe');
  const proposals = responseFor('/api/promises');
  await button('Speak to Vaada VoiceGuide').click();
  await visible(page.locator('.voiceguide-audio-status').getByText(/pause to finish/i));
  await page.evaluate(() => window.lifecycleProbe.play());
  const voiceEnd = performance.now();
  const speech = await json(await transcription);
  const parsed = await json(await proposals);
  assert.equal(speech.uncertain, false);
  assert.deepEqual(parsed.claims.map(item => [item.category, item.value, item.confirmed]), [
    ['principal', '100000', false], ['processing_fee', '0', false], ['insurance', 'optional', false],
  ]);
  await page.waitForFunction(() => window.lifecycleProbe.tracks[0]?.readyState === 'ended');
  const clipEndToProposalMs = Math.round(performance.now() - voiceEnd);
  if (localVoice) await page.waitForFunction(() => window.lifecycleProbe.voices.includes(true));
  report.voice = { transcript: speech.transcript, localPlaybackStarted: localVoice, released: true, clipEndToProposalMs };
  assert.equal(calls.filter(call => call === 'POST /api/claims/confirm').length, 0);
  await button('I confirm these reported promises').click();
  await visible(button('Promises confirmed'));
  const confirmed = await claims();

  const upload = async type => {
    const received = responseFor('/api/documents');
    const verification = responseFor('/api/verify');
    await page.locator('#written input[type="file"]').setInputFiles(fixture(type));
    return [await json(await received), await json(await verification)];
  };
  const [v1, verifiedV1] = await upload('agreement-v1');
  const fee = verifiedV1.findings.find(item => item.category === 'processing_fee');
  assert.equal(fee.status, 'CONTRADICTED');
  const firstCosts = await costs();
  assert.equal(firstCosts.net_disbursement.classification, 'INSUFFICIENT_EVIDENCE');
  assert.equal(firstCosts.net_disbursement.value, null);
  assert.match(firstCosts.net_disbursement.missing.join(' '), /processing fee.*deduct|deduct.*processing fee/i);
  const log = page.getByRole('log', { name: 'Conversation' });
  await turn('How much money will I actually receive?');
  await visible(log.getByText(/processing fee.*deduct|deduct.*processing fee/i).last());
  const costPanel = page.getByRole('region', { name: 'Costs and consequences' });
  await visible(costPanel);
  await capture('unknown-costs-desktop', costPanel);

  const supporting = async (type, sourceType, relationship) => {
    if (!await page.locator('#add-supporting-document').evaluate(element => element.open)) {
      await page.getByText('Add a supporting document', { exact: true }).click();
    }
    await page.getByRole('combobox', { name: 'Source type', exact: true }).selectOption(sourceType);
    await page.getByRole('combobox', { name: 'Relationship to the agreement', exact: true }).selectOption(relationship);
    await page.getByLabel('Supporting file', { exact: true }).setInputFiles(fixture(type));
    assert.equal(await button('Add supporting document').isEnabled(), false);
    await page.getByLabel('I confirm the source type and its relationship to this agreement.').check();
    const received = responseFor(`/api${prefix}/supporting-documents`);
    await button('Add supporting document').click();
    return json(await received);
  };
  const disclosure = await supporting('disclosure', 'financial_disclosure', 'supplements');
  const v1Timeline = await lifecycle();
  const crossFee = v1Timeline.comparisons.find(item => item.category === 'processing_fee');
  assert.equal(crossFee.status, 'DIFFERS');
  assert.equal(crossFee.agreement_evidence.document_id, v1.id);
  assert.ok(crossFee.evidence.document_id !== v1.id);
  assert.equal((await get(prefix)).case.active_document_id, v1.id);

  const [v2, verifiedV2] = await upload('agreement-v2');
  assert.equal(v2.parent_document_id, v1.id);
  const indexed = Object.fromEntries(verifiedV2.findings.map(item => [item.category, item]));
  assert.equal(indexed.processing_fee.status, 'MATCHED');
  assert.equal(indexed.insurance.status, 'CONTRADICTED');
  assert.equal(indexed.administration_fee.document_value, '500');
  const secondCosts = await costs();
  assert.equal(secondCosts.net_disbursement.value, '100000');
  assert.equal(secondCosts.net_disbursement.classification, 'DOCUMENT_SUPPORTED');
  assert.equal(secondCosts.apr.value, null);

  await page.getByText('Test a what-if scenario', { exact: true }).click();
  await page.getByLabel('Processing fee (₹)', { exact: true }).fill('2000');
  await page.getByRole('combobox', { name: 'How the processing fee is collected', exact: true }).selectOption('deducted_from_disbursement');
  const scenarioResponse = responseFor(`/api${prefix}/scenarios`);
  await button('Calculate scenario').click();
  const hypothetical = await json(await scenarioResponse);
  assert.equal(hypothetical.scenario.classification, 'USER_ASSUMPTION');
  assert.equal((await costs()).net_disbursement.value, '100000');
  assert.deepEqual(await claims(), confirmed);

  const admin = page.locator('article.finding').filter({ has: page.getByRole('heading', { name: 'Administration fee', exact: true }) });
  await admin.getByRole('button', { name: 'Check how this fee is collected', exact: true }).click();
  await visible(page.getByText(/Will this fee be deducted from the amount credited/i).first());
  for (const [answer, status] of [['yes', 'MISUNDERSTOOD'], ['no', 'UNDERSTOOD']]) {
    await page.getByRole('textbox', { name: 'Explain your understanding', exact: true }).fill(answer);
    const evaluation = responseFor('/api/understanding/answer');
    await button('Check my answer').click();
    const assessed = await json(await evaluation);
    assert.equal(assessed.status, status);
    assert.equal(assessed.finding_resolved, false);
  }
  assert.equal((await get(prefix)).findings.find(item => item.category === 'administration_fee').status, 'ADDITIONAL_TERM');

  const observed = await supporting('disbursement', 'disbursement_receipt', 'records_event');
  const timeline = await lifecycle();
  const gap = timeline.comparisons.find(item => item.status === 'UNEXPLAINED_DIFFERENCE');
  assert.equal(gap.difference, '3000');
  assert.equal(gap.agreement_value, '100000');
  assert.equal(gap.supporting_value, '97000');
  assert.equal(gap.comparison_category, 'net_disbursement');
  const docPanel = page.getByRole('region', { name: 'Documents and timeline' });
  await visible(docPanel.getByText(/unexplained difference/i).first());
  const issue = docPanel.locator('.record-row').filter({ hasText: /Unexplained difference/ }).first();
  const draft = responseFor(`/api${prefix}/clarifications`);
  await issue.getByRole('button', { name: 'Draft a clarification question' }).click();
  const draftRecord = await json(await draft);
  const clarificationEvents = `/api${prefix}/clarifications/${draftRecord.id}/events`;
  assert.equal(draftRecord.state, 'DRAFT');
  await page.getByRole('textbox', { name: 'Question for the lender', exact: true }).fill('Please identify the deduction and provide its written basis.');
  await button('Save question').click();
  await page.getByLabel('I shared the saved question with the lender.').check();
  const shared = responseFor(clarificationEvents, 'POST', 'shared');
  await button('Record as shared').click();
  assert.equal((await json(await shared)).state, 'PENDING_RESPONSE');
  await page.getByRole('textbox', { name: 'Response from the lender', exact: true }).fill('Fictional response requests a later itemized statement.');
  const recorded = responseFor(clarificationEvents, 'POST', 'responded');
  await button('Record response').click();
  const clarification = await json(await recorded);
  assert.equal(clarification.state, 'RESPONSE_RECORDED');
  assert.equal(clarification.issue_state, 'PENDING');
  assert.deepEqual(clarification.events.map(item => item.kind), ['generated', 'edited', 'shared', 'responded']);
  await capture('document-timeline-desktop', docPanel);
  await turn('What should I ask my agent?');
  await visible(log.getByText(/clarify the Insurance term/i).last());

  const [repaymentDocument, verifiedRepayment] = await upload('repayment-agreement');
  assert.equal(repaymentDocument.parent_document_id, v2.id);
  const currentCosts = await costs();
  const schedule = currentCosts.repayment.schedule;
  assert.equal(currentCosts.repayment.emi, '8884.88');
  assert.equal(schedule.classification, 'ESTIMATE');
  assert.equal(schedule.installments.length, 12);
  assert.equal(schedule.installments[0].due_date, '2027-01-15');
  assert.equal(schedule.installments[1].due_date, '2027-02-15');
  assert.equal(schedule.installments[2].due_date, null);
  assert.equal(Number(schedule.installments.at(-1).outstanding_principal), 0);
  await turn('How much will I repay?');
  await visible(log.getByText(/total repayment.*1,?06,?618|total repayment.*106618|total repayment.*lakh/i).last());

  const matchedReceipt = await supporting('repayment-match', 'payment_receipt', 'records_event');
  const partialReceipt = await supporting('repayment-partial', 'payment_receipt', 'records_event');
  const duplicateReceipt = await supporting('repayment-partial', 'payment_receipt', 'records_event');
  assert.equal(duplicateReceipt.duplicate, true);
  assert.equal(duplicateReceipt.document.id, partialReceipt.document.id);
  const afterPayments = await lifecycle();
  const byInstallment = Object.fromEntries(afterPayments.repayments.records.map(record => [record.installment_number, record]));
  assert.equal(byInstallment[1].status, 'MATCHES');
  assert.equal(byInstallment[1].document_id, matchedReceipt.document.id);
  assert.equal(byInstallment[2].status, 'PARTIAL');
  assert.equal(Number(byInstallment[2].difference), -384.88);
  assert.equal(byInstallment[2].expected_amount, '8884.88');
  assert.equal(byInstallment[2].evidence.document_id, partialReceipt.document.id);
  assert.ok(afterPayments.repayments.missing_evidence.length > 0);
  await turn("Why was this month's payment different?");
  await visible(log.getByText(/partial|receipt|repayment evidence/i).last());
  const repayments = page.locator('#repayment-evidence');
  await visible(repayments.getByText(/partial/i).first());
  await capture('repayment-reconciliation-desktop', repayments);

  const beforeScenario = await get(prefix);
  await turn('What if I repay over two years?');
  const tenure = page.getByLabel('Tenure (months)', { exact: true });
  await tenure.fill('24');
  const extendedScenario = responseFor(`/api${prefix}/scenarios`);
  await button('Calculate scenario').click();
  const alternative = (await json(await extendedScenario)).scenario;
  assert.equal(alternative.repayment.schedule.installments.length, 24);
  assert.equal(alternative.repayment.emi, '4707.35');
  assert.ok(alternative.repayment.schedule.installments.every(installment => installment.due_date === null));
  await capture('repayment-scenario-desktop', costPanel);
  await button('Reset to agreement').click();
  assert.equal(await tenure.inputValue(), '');
  assert.deepEqual((await costs()).repayment, currentCosts.repayment);
  assert.deepEqual(await claims(), confirmed);
  const afterScenario = await get(prefix);
  for (const section of ['claims', 'findings', 'understanding_checks', 'revisions', 'documents']) {
    assert.deepEqual(afterScenario[section], beforeScenario[section]);
  }
  assert.equal(verifiedRepayment.findings.find(item => item.category === 'insurance').status, 'CONTRADICTED');
  assert.deepEqual((await lifecycle()).repayments.records, afterPayments.repayments.records);
  report.repayments = {
    baseline: { emi: currentCosts.repayment.emi, total: currentCosts.repayment.value, schedule },
    reconciliation: afterPayments.repayments, duplicateReused: true,
    scenario: { emi: alternative.repayment.emi, installments: alternative.repayment.schedule.installments.length },
    baselineUnchanged: true,
  };

  await docPanel.getByText('Export case evidence', { exact: true }).click();
  await page.getByRole('checkbox', { name: 'Case timeline', exact: true }).check();
  await page.getByRole('checkbox', { name: 'Repayment evidence', exact: true }).check();
  const packageDownload = page.waitForEvent('download');
  await button('Download evidence JSON').click();
  const downloaded = await readFile(await (await packageDownload).path());
  const digest = page.getByLabel('SHA-256 digest');
  await visible(digest);
  const hash = data => createHash('sha256').update(data).digest('hex');
  assert.equal(hash(downloaded), await digest.inputValue());
  assert.notEqual(hash(Buffer.concat([downloaded, Buffer.from(' ')])), await digest.inputValue());
  const evidence = JSON.parse(downloaded);
  assert.deepEqual(evidence.sections, ['claims', 'documents', 'findings', 'repayments', 'timeline']);
  assert.equal(evidence.clarifications, undefined);
  assert.ok(evidence.documents.every(item => item.sha256 && !('filename' in item) && !('pages' in item)));
  assert.ok(evidence.findings.every(item => !item.evidence?.text));
  assert.equal(evidence.repayments.records.length, 2);
  assert.ok(evidence.repayments.records.every(record => !record.evidence?.text));
  assert.ok(evidence.timeline.length >= 4);
  await writeFile(join(output, 'fictional-evidence-package.json'), downloaded);
  await writeFile(join(output, 'fictional-evidence-package.sha256'), (await digest.inputValue()) + '\n');
  report.workflow = { v1: { fee: fee.document_value, cost: firstCosts.net_disbursement },
    v2: { findings: verifiedV2.findings.map(({ category, status, document_value }) => ({ category, status, document_value })),
      cost: secondCosts.net_disbursement }, disclosureLinked: Boolean(disclosure), observedLinked: Boolean(observed),
    difference: gap, hypothetical: hypothetical.scenario, timelineEvents: timeline.timeline.map(item => item.kind),
    practicalTeachBack: true, clarificationEvents: clarification.events.map(item => item.kind),
    evidencePackage: { bytes: downloaded.length, modifiedBytesRejected: true, selectedSections: evidence.sections } };

  for (const width of [320, 390, 768, 1280, 1440]) {
    await page.setViewportSize({ width, height: 950 });
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
    if (width === 390) await capture('document-timeline-mobile', docPanel);
  }
  report.responsiveWidths = [320, 390, 768, 1280, 1440];
  const metrics = {};
  for (const [key, sample] of Object.entries({ costs, lifecycle, package: () => get(`${prefix}/evidence-package`),
    scenario: () => post(`${prefix}/scenarios`, { insurance: 'optional' }) })) {
    const readings = [];
    for (let trial = 0; trial < 5; trial++) {
      const start = performance.now();
      await sample();
      readings.push(Math.round((performance.now() - start) * 100) / 100);
    }
    const ordered = [...readings].sort((a, b) => a - b);
    metrics[key] = { samplesMs: readings, medianMs: ordered[2], maxMs: ordered[4] };
  }
  report.timings = metrics;
  assert.deepEqual(failures, []);
  assert.deepEqual(external, []);
  report.network = { negativeControlBlocked: true, externalApplicationRequests: 0, pageErrors: 0 };
  await post(`${prefix}/save`, {});
  savedCase = caseId;
  const temporaryAfterSave = (await post('/cases', {})).case_id;
  await writeFile(join(output, 'lifecycle-web.json'), JSON.stringify(report, null, 2) + '\n');
  await writeFile(join(output, 'isolated-saved-case.txt'), caseId + '\n');
  await writeFile(join(output, 'isolated-temporary-case.txt'), temporaryAfterSave + '\n');
} catch (error) {
  console.error(error, '\nPartial results:', report, '\n', (await page.locator('body').ariaSnapshot()).slice(-6000));
  process.exitCode = 1;
} finally {
  for (const caseId of created) {
    if (caseId !== savedCase) await page.request.delete(`${origin}/api/cases/${caseId}`).catch(() => {});
  }
  await browser.close();
}
