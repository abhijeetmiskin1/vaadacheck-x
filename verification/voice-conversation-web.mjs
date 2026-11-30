import assert from 'node:assert/strict';

const [base] = process.argv.slice(2);
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE ?? 'playwright');
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_BINARY,
  args: ['--use-fake-device-for-media-stream', '--disable-background-networking'],
});
const context = await browser.newContext({ serviceWorkers: 'block', permissions: ['microphone'] });
await context.addInitScript(() => {
  const device = navigator.mediaDevices;
  const getUserMedia = device?.getUserMedia.bind(device);
  if (!getUserMedia) return;
  window.diagnosticTracks = [];
  device.getUserMedia = async constraints => {
    const stream = await getUserMedia(constraints);
    window.diagnosticTracks.push(...stream.getTracks());
    return stream;
  };
});
const page = await context.newPage();
const outsiders = [], errors = [], mutations = [], transcript = [];
const origin = new URL(base).origin;
await context.route('**/*', route => {
  const url = new URL(route.request().url());
  if (['http:', 'https:'].includes(url.protocol) && url.origin !== origin) {
    outsiders.push(url.origin);
    return route.abort();
  }
  if (route.request().method() !== 'GET') mutations.push(route.request().method() + ' ' + url.pathname);
  return route.continue();
});
page.on('pageerror', error => errors.push(error.message));

const send = async text => {
  const replies = page.locator('.guide-message.assistant p');
  const count = await replies.count();
  const start = performance.now();
  await page.getByRole('textbox', { name: /Say or type a message/ }).fill(text);
  await page.getByRole('button', { name: 'Send', exact: true }).click();
  const reply = replies.nth(count);
  await reply.waitFor({timeout: 12000});
  const response = await reply.innerText();
  assert.doesNotMatch(response, /I’m not sure what you mean/);
  transcript.push({text, response, automation_wall_ms: Math.round(performance.now() - start)});
  return response;
};

let caseId;
try {
  const created = page.waitForResponse(r => r.url() === origin + '/api/cases' && r.request().method() === 'POST');
  await page.goto(origin);
  caseId = (await (await created).json()).case_id;
  assert.ok(caseId);
  await page.locator('.guide-message.assistant').first().waitFor();
  await page.getByLabel('Spoken reply language').selectOption('en');
  await page.locator('.voice-settings summary').click();
  await page.getByRole('button', {name:'Continue with text',exact:true}).click();
  const getCase = async () => (await page.request.get(origin + '/api/cases/' + caseId)).json();
  const before = await getCase();
  for (const text of ['Hello.', 'I need help with my loan agreement.', 'Can you help me?', 'What can you do?',
    'Thank you.', 'I have a loan document.', 'What should I do next?', "I don't understand.",
    'Please explain again.', 'How much money will I receive?']) await send(text);
  assert.deepEqual(await getCase(), before, 'ordinary conversation must not mutate the case');
  await send('What should I tell you?');
  await send('He promised one lakh rupees.');
  await send('Processing is free.');
  const { claims } = await getCase();
  assert.deepEqual(Object.fromEntries(claims.map(row => [row.category, row.normalized_value])), { principal:'100000', processing_fee:'0' });
  assert.ok(claims.every(row => !row.confirmed));
  await send('Thank you.');
  assert.deepEqual((await getCase()).claims, claims);
  assert.ok(!mutations.some(route => /confirm|documents|transcribe/.test(route)));
  await page.getByText('Microphone check', {exact:true}).click();
  await page.getByRole('button', {name:'Record test clip',exact:true}).click();
  await page.getByText('Recording test clip.', {exact:true}).waitFor();
  await page.waitForFunction(() => window.diagnosticTracks.length === 1);
  await page.getByRole('button', {name:'Stop recording',exact:true}).click();
  const preview = page.getByLabel('Replay your test clip');
  await preview.waitFor();
  assert.match(await preview.getAttribute('src'), /^blob:/);
  await page.waitForFunction(() => window.diagnosticTracks[0].readyState === 'ended');
  await page.getByRole('button', {name:'Discard test clip',exact:true}).click();
  assert.equal(await preview.count(), 0);
  assert.deepEqual((await getCase()).claims, claims);
  assert.ok(!mutations.some(route => route.includes('/voice/transcribe')));
  assert.deepEqual(outsiders, []);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ transcript, financialProposals: claims.map(({category, normalized_value, confirmed}) => ({category, normalized_value, confirmed})), localMicPreviewDiscarded: true, outsiders, errors }, null, 2));
} finally {
  if (caseId) await page.request.delete(origin + '/api/cases/' + caseId);
  await browser.close();
}
