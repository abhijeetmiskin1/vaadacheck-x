import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';

const [base, fixtureDir, engineName = 'chromium'] = process.argv.slice(2);
assert.ok(base && fixtureDir && ['chromium', 'webkit'].includes(engineName));
const { [engineName]: engine } = await import(process.env.PLAYWRIGHT_MODULE ?? 'playwright');
const browser = await engine.launch(engineName === 'chromium' ? {
  executablePath: process.env.CHROMIUM_BINARY,
  args: ['--disable-background-networking'],
} : {});
const context = await browser.newContext({ serviceWorkers: 'block' });
const page = await context.newPage();
const origin = new URL(base).origin;
const outside = [], errors = [], caseIds = new Set();
const files = ['natural-pause-amount', 'unsupported-es', 'short-command'];
const waves = Object.fromEntries(await Promise.all(files.map(async name => [
  name, (await readFile(join(fixtureDir, `${name}.wav`))).toString('base64'),
])));

await context.route('**/*', route => {
  const url = new URL(route.request().url());
  if (['http:', 'https:'].includes(url.protocol) && url.origin !== origin) {
    outside.push(url.origin);
    return route.abort('internetdisconnected');
  }
  return route.continue();
});
await context.addInitScript(recordings => {
  const probe = window.voiceRecoveryProbe = { name: '', takes: [], phases: [], setupErrors: [] };
  let current;
  const start = MediaRecorder.prototype.start;
  MediaRecorder.prototype.start = function(...args) {
    current.mimeType = this.mimeType;
    this.addEventListener('dataavailable', event => { current.mimeType ||= event.data.type; });
    return start.apply(this, args);
  };
  const fixtureMedia = async constraints => {
    if (!constraints.audio || !(probe.name in recordings)) throw new Error('Expected the selected microphone fixture');
    const audio = new AudioContext();
    const output = audio.createMediaStreamDestination();
    const bytes = Uint8Array.from(atob(recordings[probe.name]), char => char.charCodeAt(0));
    const decoded = await audio.decodeAudioData(bytes.buffer);
    // A real microphone keeps supplying quiet frames after speech ends.
    const padded = audio.createBuffer(decoded.numberOfChannels, decoded.length + 3 * audio.sampleRate, audio.sampleRate);
    for (let channel = 0; channel < decoded.numberOfChannels; channel++) {
      padded.copyToChannel(decoded.getChannelData(channel), channel);
    }
    const track = output.stream.getAudioTracks()[0];
    const take = { track, mimeType: '', durationSeconds: decoded.duration, sourceRate: audio.sampleRate };
    const stop = track.stop.bind(track);
    track.stop = () => {
      if (track.readyState === 'ended') return;
      stop();
      void audio.close();
    };
    probe.play = async () => {
      await audio.resume();
      const source = audio.createBufferSource();
      source.buffer = padded;
      source.connect(output);
      const muted = audio.createGain();
      muted.gain.value = 0;
      source.connect(muted).connect(audio.destination);
      take.fixtureEndedAt = performance.now() + decoded.duration * 1000;
      source.start();
    };
    current = take;
    probe.takes.push(take);
    return output.stream;
  };
  Object.defineProperty(navigator.mediaDevices, 'getUserMedia', { value: async constraints => {
    try { return await fixtureMedia(constraints); }
    catch (error) { probe.setupErrors.push(`${error.name}: ${error.message}`); throw error; }
  } });
  const observer = new MutationObserver(() => {
    const phase = document.querySelector('.voiceguide-audio-status')?.dataset.phase;
    if (phase && phase !== probe.phases.at(-1)?.phase) probe.phases.push({ phase, time: performance.now() });
  });
  observer.observe(document, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-phase'] });
}, waves);
page.on('pageerror', error => errors.push(error.message));
page.on('response', async response => {
  if (new URL(response.url()).pathname === '/api/cases' && response.request().method() === 'POST' && response.ok()) {
    caseIds.add((await response.json()).case_id);
  }
});

const recognition = page.getByLabel('Speech recognition language');
const input = page.getByRole('textbox', { name: 'Say or type a message to Vaada VoiceGuide' });
const phase = page.locator('.voiceguide-audio-status');
const voiceMic = page.getByRole('button', { name: 'Speak to Vaada VoiceGuide', exact: true });
const request = pathname => {
  const pending = page.waitForResponse(response =>
    new URL(response.url()).pathname === pathname && response.request().method() === 'POST', { timeout: 35000 });
  void pending.catch(() => {});
  return pending;
};
const body = async response => {
  const data = await response.json();
  assert.ok(response.ok(), JSON.stringify(data));
  return data;
};
const getCase = caseId => page.request.get(`${origin}/api/cases/${caseId}`).then(body);

async function recordedTurn(name) {
  await page.evaluate(value => { window.voiceRecoveryProbe.name = value; }, name);
  const reply = request('/api/voice/transcribe');
  await voiceMic.click();
  let response;
  try {
    await phase.getByText('Listening', { exact: true }).waitFor({ timeout: 12000 });
    await phase.getByText(/pause to finish/).waitFor({ timeout: 12000 });
    await page.evaluate(() => window.voiceRecoveryProbe.play());
    response = await body(await reply);
  } catch (error) {
    const state = await phase.innerText();
    const alert = await page.getByRole('alert').allTextContents();
    const probe = await page.evaluate(() => ({ takes: window.voiceRecoveryProbe?.takes.length,
      setupErrors: window.voiceRecoveryProbe?.setupErrors }));
    throw new Error(`Fixture ${name}: ${state} ${alert.join(' ')} ${JSON.stringify(probe)}`, { cause: error });
  }
  const capture = await page.evaluate(() => {
    const probe = window.voiceRecoveryProbe;
    const take = probe.takes.at(-1);
    const transcribingAt = probe.phases.findLast(event => event.phase === 'transcribing')?.time;
    return {
      mimeType: take.mimeType, fixtureSeconds: take.durationSeconds, sourceRate: take.sourceRate,
      pauseToTranscribeMs: Math.round(transcribingAt - take.fixtureEndedAt),
      trackState: take.track.readyState,
    };
  });
  assert.equal(capture.trackState, 'ended');
  assert.match(capture.mimeType, /^audio\/(webm|mp4|ogg)/i);
  assert.ok(capture.pauseToTranscribeMs > 1000, `Recording ended before the final pause: ${JSON.stringify(capture)}`);
  return { ...response, ...capture };
}

try {
  const created = request('/api/cases');
  await page.goto(origin);
  const { case_id: caseId } = await body(await created);
  assert.equal(await recognition.inputValue(), 'auto');
  await page.getByLabel('Spoken reply language').selectOption('en');
  await page.locator('.voice-settings summary').click();
  await page.getByRole('button', { name: 'Continue with text', exact: true }).click();
  await page.getByText('Voice ready on this device', { exact: true }).waitFor();
  await recognition.selectOption('en');
  const english = await recordedTurn('natural-pause-amount');
  assert.equal(english.requested_language, 'en');
  assert.equal(english.language_probability, null);
  assert.equal(english.uncertain, false);
  assert.match(english.transcript, /100,?000/);
  assert.match(english.transcript, /500/);
  const confirm = page.getByRole('button', { name: 'I confirm these reported promises', exact: true });
  await confirm.waitFor();
  const proposals = (await getCase(caseId)).claims;
  assert.deepEqual(Object.fromEntries(proposals.map(claim => [claim.category, claim.normalized_value])), {
    principal: '100000', processing_fee: '500',
  });
  assert.ok(proposals.every(claim => !claim.confirmed));
  await confirm.click();
  await page.getByRole('button', { name: 'Promises confirmed', exact: true }).waitFor();

  const beforeRecovery = await getCase(caseId);
  await recognition.selectOption('auto');
  const unsupported = await recordedTurn('unsupported-es');
  assert.equal(unsupported.requested_language, 'auto');
  assert.ok(unsupported.uncertainty_reasons.includes('unsupported_language'));
  await phase.getByText('Review required', { exact: true }).waitFor();
  assert.equal(await input.inputValue(), unsupported.transcript);
  assert.deepEqual(await getCase(caseId), beforeRecovery);

  await input.fill('What should I ask my agent?');
  await page.getByRole('button', { name: 'Send', exact: true }).click();
  await page.getByRole('log').getByText('What should I ask my agent?', { exact: true }).waitFor();
  assert.equal(await page.getByText(/Automatic recognition could not identify/).count(), 0);
  assert.deepEqual(await getCase(caseId), beforeRecovery);

  await recognition.selectOption('en');
  const short = await recordedTurn('short-command');
  assert.equal(short.uncertain, false);
  assert.match(short.transcript, /^stop\W*$/i);
  await page.getByRole('button', { name: 'Resume guidance', exact: true }).waitFor();
  assert.deepEqual(await getCase(caseId), beforeRecovery);
  assert.deepEqual(outside, []);
  assert.deepEqual(errors, []);
  console.log(JSON.stringify({ engine: engineName, version: browser.version(), english, unsupported, short,
    proposals: proposals.map(({ category, normalized_value }) => [category, normalized_value]),
    uncertainTurnPreservedCase: true, correctionClearedWarning: true, shortCommandPreservedCase: true,
    externalRequests: outside, errors,
  }, null, 2));
} finally {
  for (const caseId of caseIds) await page.request.delete(`${origin}/api/cases/${caseId}`);
  await browser.close();
}
