import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

const [base, output, englishFile, unclearFile, cameraFirst, cameraSecond] = process.argv.slice(2);
if (!cameraSecond || !process.env.PLAYWRIGHT_MODULE) {
  throw new Error('Set PLAYWRIGHT_MODULE and supply the preview URL, evidence directory, two WAVs, and two camera PNGs.');
}
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE);
const gold = JSON.parse(await readFile(new URL('../fixtures/financial-parity-v1.json', import.meta.url)));
const encode = async file => (await readFile(file)).toString('base64');
const samples = await Promise.all([englishFile, unclearFile, cameraFirst, cameraSecond].map(encode));
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_BINARY,
  args: ['--disable-background-networking', '--autoplay-policy=user-gesture-required'] });
const context = await browser.newContext({ viewport: { width: 1440, height: 920 }, serviceWorkers: 'block',
  acceptsDownloads: true });
const origin = new URL(base).origin;
const requests = [], blocked = [], errors = [], created = new Set();
const json = async response => {
  if (!response.ok()) throw new Error(`${response.status()} ${await response.text()}`);
  return response.json();
};
await mkdir(output, { recursive: true });
await context.route('**/*', async route => {
  const url = new URL(route.request().url());
  if (url.origin === origin) {
    requests.push({ path: url.pathname, method: route.request().method() });
  } else if (['http:', 'https:'].includes(url.protocol)) {
    blocked.push(url.origin);
    return route.abort('internetdisconnected');
  }
  await route.continue();
});

await context.addInitScript(([clear, unclear, first, second]) => {
  const probe = window.experienceProbe = { tracks: [], voices: [], denyCamera: true, useUnclear: false };
  const speak = speechSynthesis.speak.bind(speechSynthesis);
  speechSynthesis.speak = utterance => {
    const voice = { local: utterance.voice?.localService, text: utterance.text, events: [] };
    probe.voices.push(voice);
    for (const name of ['start', 'end', 'error']) utterance.addEventListener(name, () => voice.events.push(name));
    return speak(utterance);
  };
  Object.defineProperty(navigator.mediaDevices, 'getUserMedia', { value: async constraints => {
    if (constraints.audio) {
      const audio = new AudioContext();
      const destination = audio.createMediaStreamDestination();
      const bytes = Uint8Array.from(atob(probe.useUnclear ? unclear : clear), char => char.charCodeAt(0));
      const buffer = await audio.decodeAudioData(bytes.buffer);
      probe.tracks.push(destination.stream.getAudioTracks()[0]);
      probe.play = async () => {
        await audio.resume();
        const recorded = audio.createBufferSource();
        recorded.buffer = buffer;
        recorded.connect(destination);
        await new Promise(resolve => { recorded.onended = resolve; recorded.start(); });
      };
      return destination.stream;
    }
    if (probe.denyCamera) throw new DOMException('Controlled denial', 'NotAllowedError');
    const canvas = document.createElement('canvas');
    const pen = canvas.getContext('2d');
    const frame = async index => {
      const img = new Image();
      img.src = `data:image/png;base64,${[first, second][index]}`;
      await img.decode();
      if (canvas.width !== img.width || canvas.height !== img.height) {
        canvas.width = img.width;
        canvas.height = img.height;
      }
      pen.drawImage(img, 0, 0);
    };
    await frame(1);
    const stream = canvas.captureStream(0);
    const track = stream.getVideoTracks()[0];
    probe.tracks.push(track);
    probe.showCameraPage = async index => {
      await frame(index);
      track.requestFrame();
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    };
    setTimeout(() => track.requestFrame(), 125);
    return stream;
  } });
}, samples);

const page = await context.newPage();
page.on('pageerror', error => errors.push(error.message));
page.on('response', async response => {
  if (new URL(response.url()).pathname === '/api/cases' && response.request().method() === 'POST' && response.ok()) {
    created.add((await response.json()).case_id);
  }
});
const button = name => page.getByRole('button', { name, exact: true });
const visible = locator => locator.waitFor({ state: 'visible', timeout: 20000 });
const post = pathname => page.waitForResponse(response => new URL(response.url()).pathname === pathname &&
  response.request().method() === 'POST', { timeout: 30000 });
const turn = async text => {
  const input = page.getByRole('textbox', { name: /Say or type/ });
  await input.fill(text);
  await input.press('Enter');
};
const heading = name => page.getByRole('heading', { name, exact: true });
const save = (name, settings = {}) => page.screenshot({ path: join(output, `${name}.png`), ...settings });
const viewport = async width => {
  await page.setViewportSize({ width, height: 920 });
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
};
const finding = name => page.locator('article.finding').filter({ has: heading(name) });
const snapshot = caseId => page.request.get(`${origin}/api/cases/${caseId}`).then(json);
const report = {};

try {
  const createdResponse = post('/api/cases');
  await page.goto(origin);
  const caseId = (await json(await createdResponse)).case_id;
  await visible(page.getByText('Voice ready on this device', { exact: true }));
  await page.evaluate(() => document.fonts.ready);
  assert.equal(await page.evaluate(() => fetch('https://example.com/vaadacheck-offline-control').then(() => true,
    () => false)), false);
  assert.deepEqual(blocked.splice(0), ['https://example.com']);
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => document.activeElement.textContent), 'Skip to conversation');
  await page.keyboard.press('Enter');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'voiceguide-title');
  await page.emulateMedia({ reducedMotion: 'reduce', colorScheme: 'light' });
  const motion = await button('Speak to Vaada VoiceGuide').evaluate(element => getComputedStyle(element).transitionDuration);
  assert.ok(motion.split(',').every(part => parseFloat(part) <= 0.02), motion);
  const homeSizes = {};
  for (const width of [320, 390, 768, 1280, 1440]) {
    await viewport(width);
    await page.evaluate(() => window.scrollTo(0, 0));
    const measurement = await button('Speak to Vaada VoiceGuide').evaluate(element => ({
      document: document.documentElement.scrollWidth, micWidth: element.offsetWidth, micHeight: element.offsetHeight,
      focus: (() => { element.focus(); return getComputedStyle(element).outlineStyle; })(),
      liveStatus: Boolean(document.querySelector('.voiceguide-audio-status[aria-live="polite"]')),
      liveLog: Boolean(document.querySelector('[role="log"][aria-live="polite"]')),
    }));
    assert.equal(measurement.document, width);
    assert.ok(measurement.micWidth >= 44 && measurement.micHeight >= 44);
    assert.ok(measurement.liveStatus && measurement.liveLog);
    assert.notEqual(measurement.focus, 'none');
    await page.evaluate(() => document.activeElement.blur());
    await save(`home-${width}`);
    homeSizes[width] = measurement;
  }
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' });
  await save('home-dark-1440');
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
  report.responsiveHome = homeSizes;
  report.reducedMotion = motion;

  const language = page.getByRole('combobox', { name: 'Spoken reply language' });
  await button('Start voice conversation').click();
  const log = page.getByRole('log', { name: 'Conversation' });
  const hindi = log.locator('[lang="hi"]').last();
  await visible(hindi);
  await viewport(320);
  assert.equal(await hindi.evaluate(element => element.scrollWidth <= element.clientWidth), true);
  await save('hindi-320');
  await viewport(1440);
  await language.selectOption('en');

  const asr = post('/api/voice/transcribe');
  const proposed = post('/api/promises');
  await button('Speak to Vaada VoiceGuide').click();
  await visible(page.locator('.voiceguide-audio-status').getByText(/pause to finish/i));
  await page.evaluate(() => window.experienceProbe.play());
  const clipEnded = performance.now();
  const speech = await json(await asr);
  assert.equal(speech.uncertain, false);
  const proposals = await json(await proposed);
  assert.deepEqual(proposals.claims.map(({ category, value, unit }) => ({ category, value, unit })), gold.reported);
  assert.ok(proposals.claims.every(claim => !claim.confirmed));
  assert.equal(requests.filter(request => request.path === '/api/claims/confirm').length, 0);
  await visible(page.getByRole('textbox', { name: 'Correct Processing fee' }));
  await page.waitForFunction(() => window.experienceProbe.tracks[0]?.readyState === 'ended');
  report.speech = { transcript: speech.transcript, claims: gold.reported, autoStopped: true,
    clipEndToProposalMs: Math.round(performance.now() - clipEnded) };
  await page.waitForFunction(() => window.experienceProbe.voices.some(voice => voice.local &&
    /proposed|reported|review/i.test(voice.text) && voice.events.includes('start')));
  await page.locator('.voice-settings summary').click();
  const beforeReplay = await page.evaluate(() => window.experienceProbe.voices.length);
  await button('Replay last reply').click();
  await page.waitForFunction(index => window.experienceProbe.voices[index]?.events.includes('start'), beforeReplay);
  await button('Stop voice playback').click();
  await button('Continue with text').click();
  await page.locator('.voice-settings summary').click();
  report.localPlayback = { localVoiceStarted: true, replayStarted: true, stopSelected: true };
  await page.locator('#claim-review').scrollIntoViewIfNeeded();
  await save('proposed-claims-1440');

  await page.evaluate(() => { window.experienceProbe.useUnclear = true; });
  const unclearResult = post('/api/voice/transcribe');
  await button('Speak to Vaada VoiceGuide').click();
  await visible(page.locator('.voiceguide-audio-status').getByText(/pause to finish/i));
  await page.evaluate(() => window.experienceProbe.play());
  const uncertain = await json(await unclearResult);
  assert.equal(uncertain.uncertain, true);
  await visible(page.getByText(/review or correct the transcript before using it/i));
  assert.equal(await page.getByRole('textbox', { name: /Say or type/ }).inputValue(), uncertain.transcript);
  assert.equal(requests.filter(request => request.path === '/api/promises').length, 1);
  report.uncertain = { transcript: uncertain.transcript, reasons: uncertain.uncertainty_reasons, sentToClaims: false };

  await button('I confirm these reported promises').click();
  await visible(button('Promises confirmed'));
  await button('Take agreement photos').focus();
  await page.keyboard.press('Enter');
  await visible(heading('Capture agreement pages'));
  assert.equal(await page.evaluate(() => document.activeElement.id), 'document-capture-title');
  await button('Start camera').click();
  await visible(page.getByRole('alert').filter({ hasText: 'Camera access was blocked' }));
  await page.evaluate(() => { window.experienceProbe.denyCamera = false; });
  await button('Try camera again').click();
  await visible(page.getByLabel('Live camera preview of the document'));
  await button('Capture page').click();
  await visible(heading('Page 1'));
  await page.evaluate(() => window.experienceProbe.showCameraPage(0));
  await page.waitForFunction(() => document.querySelector('video')?.readyState >= 2);
  await button('Capture page').click();
  await visible(heading('Page 2'));
  await button('Retake page 1 with camera').click();
  await visible(page.getByLabel('Live camera preview of the document'));
  await page.evaluate(() => window.experienceProbe.showCameraPage(1));
  await button('Capture page 1').click();
  await visible(page.getByText('Page ready. 2 pages in the document.', { exact: true }).first());
  await button('Move page 2 earlier').click();
  await viewport(390);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
  await save('camera-review-390');
  await viewport(1440);
  const uploaded = post('/api/documents');
  await button('Use these pages').click();
  const v1 = await json(await uploaded);
  assert.deepEqual(v1.pages.map(item => item.method), ['ocr', 'ocr']);
  await page.waitForFunction(() => window.experienceProbe.tracks.every(track => track.readyState === 'ended'));
  report.camera = { controlledDenial: true, trackedStreamsReleased: true,
    pages: v1.pages.map(({ page: number, method, quality }) => ({ number, method, quality })) };

  const checkFindings = async (expected, document) => {
    const current = await snapshot(caseId);
    for (const [category, expectedFinding] of Object.entries(expected)) {
      const actual = current.findings.find(item => item.category === category);
      assert.ok(actual, `${category} is visible in the active case`);
      assert.equal(actual.status, expectedFinding.status, category);
      assert.equal(actual.document_value, expectedFinding.document_value);
      assert.equal(actual.evidence.page, expectedFinding.page);
      assert.equal(actual.evidence.document_version, document.version);
    }
    return current;
  };
  const fee = finding('Processing fee');
  await visible(fee.getByText('Differs', { exact: true }));
  await checkFindings(gold.documents.v1.findings, v1);
  await visible(fee.getByText('₹3,000', { exact: true }));
  await fee.getByRole('button', { name: 'Show extracted page 1' }).click();
  await page.waitForFunction(() => document.activeElement.id === 'document-page-1');
  await fee.getByRole('button', { name: 'Correct reported value' }).click();
  assert.equal(await page.getByRole('textbox', { name: 'Correct Processing fee' }).evaluate(element =>
    element === document.activeElement), true);
  await fee.getByText('Question for the lender', { exact: true }).click();
  await visible(fee.getByText(/please clarify the processing fee term/i));
  await fee.getByRole('button', { name: 'Check my understanding' }).click();
  const answer = page.getByRole('textbox', { name: 'Explain your understanding' });
  const outcomes = [];
  for (const example of gold.teach_back.slice(0, 2)) {
    const response = post('/api/understanding/answer');
    await answer.fill(example.answer);
    await button('Check my answer').click();
    const result = await json(await response);
    assert.equal(result.status, example.status);
    assert.equal(result.finding_resolved, false);
    outcomes.push(result.status);
  }
  await visible(fee.getByText('Differs', { exact: true }));
  await fee.scrollIntoViewIfNeeded();
  await save('version-1-findings-1440');

  const revised = post('/api/documents');
  await page.locator('input[type=file]').first().setInputFiles(gold.documents.v2.file);
  const v2 = await json(await revised);
  assert.equal(v2.parent_document_id, v1.id);
  assert.equal(v2.pages[0].method, 'pdf_text');
  const changed = Object.fromEntries(v2.revision.changes.map(item => [item.key, item]));
  for (const [category, outcome] of Object.entries(gold.revision)) {
    for (const field of Object.keys(outcome)) assert.equal(changed[category][field], outcome[field]);
  }
  await visible(fee.getByText('Matches', { exact: true }));
  await checkFindings(gold.documents.v2.findings, v2);
  const revisionRegion = page.getByRole('region', { name: 'Changes in this version' });
  for (const status of ['Resolved', 'Still differs', 'New financial term']) {
    await visible(revisionRegion.getByText(status, { exact: true }));
  }
  await turn(gold.clarification);
  const clarification = log.getByText(/clarify the insurance term/i).last();
  await visible(clarification);
  const download = page.waitForEvent('download');
  await button('Download .txt').click();
  const receipt = await readFile(await (await download).path(), 'utf8');
  for (const term of gold.receipt_terms) assert.match(receipt, new RegExp(term, 'i'));
  await writeFile(join(output, 'fictional-receipt.txt'), receipt);
  const resultsSizes = {};
  for (const width of [320, 390, 768, 1280, 1440]) {
    await viewport(width);
    resultsSizes[width] = await page.evaluate(() => document.documentElement.scrollWidth);
    assert.equal(resultsSizes[width], width);
  }
  await heading('Changes in this version').scrollIntoViewIfNeeded();
  await save('version-2-revision-1440');
  report.workflow = { v1: gold.documents.v1.findings, v2: gold.documents.v2.findings, teachBack: outcomes,
    revision: gold.revision, clarification: await clarification.innerText(), receiptBytes: Buffer.byteLength(receipt),
    responsiveResults: resultsSizes };

  await page.locator('.case-menu summary').click();
  const persisted = post(`/api/cases/${caseId}/save`);
  await button('Save case').click();
  assert.equal((await json(await persisted)).saved, true);
  await page.reload();
  await page.locator('.case-menu summary').click();
  await page.getByRole('combobox', { name: 'Open saved case' }).selectOption(caseId);
  await visible(fee.getByText('Matches', { exact: true }));
  const reopened = await snapshot(caseId);
  assert.equal(reopened.case.privacy_mode, 'saved');
  assert.equal(reopened.case.active_document_id, v2.id);
  await page.locator('.case-menu summary').click();
  page.once('dialog', dialog => dialog.dismiss());
  await button('Delete case').click();
  assert.equal((await snapshot(caseId)).case.case_id, caseId);
  page.once('dialog', dialog => dialog.accept());
  const deletion = page.waitForResponse(response => response.request().method() === 'DELETE' &&
    new URL(response.url()).pathname === `/api/cases/${caseId}`);
  await button('Delete case').click();
  assert.equal((await json(await deletion)).deleted, true);
  assert.equal((await page.request.get(`${origin}/api/cases/${caseId}`)).status(), 404);
  report.persistence = { reopened: true, retainedRevision: true, deleteCancellationWorked: true, deleted: true };
  assert.deepEqual(errors, []);
  assert.deepEqual(blocked, []);
  report.network = { blockedNegativeControl: true, externalPageRequests: blocked, pageErrors: errors };
  await writeFile(join(output, 'web-evidence.json'), JSON.stringify(report, null, 2) + '\n');
} catch (error) {
  await save('failed-state', { fullPage: true }).catch(() => {});
  console.error(error, '\nPartial results:', report, '\n', (await page.locator('body').ariaSnapshot()).slice(-8000));
  process.exitCode = 1;
} finally {
  for (const caseId of created) await page.request.delete(`${origin}/api/cases/${caseId}`).catch(() => {});
  await browser.close();
}
