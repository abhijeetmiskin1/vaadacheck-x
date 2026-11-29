/** Measure one automatic speech turn per temporary case using real local TTS. */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { performance } from 'node:perf_hooks';
import { pathToFileURL } from 'node:url';

const [base, audioPath, count = '6'] = process.argv.slice(2);
const { chromium } = await import(pathToFileURL(process.env.PERF_PLAYWRIGHT_MODULE));
const audio = await readFile(audioPath);
const otherOrigins = [];
const offlineProxy = createServer((request, response) => {
  otherOrigins.push(request.url);
  response.writeHead(502).end('Offline speech performance');
});
offlineProxy.on('connect', (request, socket) => {
  otherOrigins.push(request.url);
  socket.end('HTTP/1.1 502 Offline speech performance\r\n\r\n');
});
offlineProxy.listen(0, '127.0.0.1');
await once(offlineProxy, 'listening');

let browser;
try {
  browser = await chromium.launch({
    executablePath: process.env.PERF_CHROMIUM,
    headless: true,
    proxy: { server: `http://127.0.0.1:${offlineProxy.address().port}`, bypass: '127.0.0.1,localhost' },
    args: ['--disable-background-networking', '--autoplay-policy=user-gesture-required'],
  });
  const ctx = await browser.newContext({ serviceWorkers: 'block', viewport: { width: 1280, height: 900 } });
  const externalPageOrigins = [];
  await ctx.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== new URL(base).origin && ['http:', 'https:'].includes(url.protocol)) {
      externalPageOrigins.push(url.origin);
      return route.abort('internetdisconnected');
    }
    return route.continue();
  });
  await ctx.addInitScript(({ waveform }) => {
    const timing = { playback: [] };
    window.performanceProbe = timing;
    const synth = window.speechSynthesis;
    const speak = synth.speak.bind(synth);
    synth.speak = utterance => {
      const turn = { requestMs: performance.now(), local: utterance.voice.localService, language: utterance.lang };
      timing.playback.push(turn);
      utterance.addEventListener('start', () => { turn.startMs = performance.now(); });
      return speak(utterance);
    };
    Object.defineProperty(navigator.mediaDevices, 'getUserMedia', {
      value: async constraints => {
        if (!constraints.audio) throw new Error('Only fictional audio is available in this probe');
        const context = new AudioContext();
        const destination = context.createMediaStreamDestination();
        const data = Uint8Array.from(atob(waveform), char => char.charCodeAt(0));
        const buffer = await context.decodeAudioData(data.buffer);
        timing.track = destination.stream.getAudioTracks()[0];
        timing.play = async () => {
          await context.resume();
          const source = context.createBufferSource();
          source.buffer = buffer;
          source.connect(destination);
          await new Promise(resolve => {
            source.onended = () => {
              timing.clipEndedMs = performance.now();
              resolve();
            };
            source.start();
          });
        };
        return destination.stream;
      },
    });
  }, { waveform: audio.toString('base64') });

  const page = await ctx.newPage();
  const samples = [];
  for (let index = 0; index < Number(count); index += 1) {
    const response = path => page.waitForResponse(item => new URL(item.url()).pathname === path &&
      item.request().method() === 'POST', { timeout: 35000 });
    const newCase = response('/api/cases');
    const navigationStarted = performance.now();
    await page.goto(base);
    const caseResponse = await newCase;
    assert.equal(caseResponse.status(), 200);
    const { case_id: caseId } = await caseResponse.json();
    try {
      await page.locator('.voice-state').getByText(/Local Whisper model ready/i).waitFor();
      const navigationToReady = Math.round((performance.now() - navigationStarted) * 100) / 100;
      await page.getByRole('combobox', { name: 'Spoken reply language' }).selectOption('en');
      await page.waitForFunction(() => speechSynthesis.getVoices().some(voice =>
        voice.localService && /^en(?:-|$)/i.test(voice.lang)));
      const transcription = response('/api/voice/transcribe');
      const proposals = response('/api/promises');
      await page.getByRole('button', { name: 'Speak to Vaada VoiceGuide', exact: true }).click();
      await page.locator('.voiceguide-audio-status').getByText(/pause to finish/i).waitFor();
      await page.evaluate(() => window.performanceProbe.play());
      const transcript = await (await transcription).json();
      const claims = await (await proposals).json();
      assert.equal(transcript.uncertain, false);
      assert.deepEqual(claims.claims.map(item => [item.category, item.value, item.confirmed]),
        [['principal', '100000', false], ['processing_fee', '0', false], ['insurance', 'optional', false]]);
      await page.waitForFunction(() => window.performanceProbe.playback.some(
        item => item.startMs && item.requestMs > window.performanceProbe.clipEndedMs));
      const sample = await page.evaluate(() => {
        const { clipEndedMs, playback, track } = window.performanceProbe;
        const turn = playback.find(item => item.startMs && item.requestMs > clipEndedMs);
        return {
          tts_request_to_start_ms: Math.round((turn.startMs - turn.requestMs) * 100) / 100,
          clip_end_to_spoken_reply_ms: Math.round((turn.startMs - clipEndedMs) * 100) / 100,
          local: turn.local, language: turn.language, track: track.readyState,
        };
      });
      assert.equal(sample.local, true);
      assert.equal(sample.track, 'ended');
      samples.push({ temperature: index === 0 ? 'first_turn' : 'warm_turn', navigation_to_ready_ms: navigationToReady,
        ...sample });
    } finally {
      await page.request.delete(new URL(`/api/cases/${caseId}`, base).href);
    }
  }
  assert.deepEqual(externalPageOrigins, []);
  const stats = key => {
    const sorted = samples.slice(1).map(sample => sample[key]).sort((a, b) => a - b);
    if (sorted.length === 0) return null;
    const middle = Math.floor(sorted.length / 2);
    const median = sorted.length % 2 === 0 ? (sorted[middle - 1] + sorted[middle]) / 2 : sorted[middle];
    return { n: sorted.length, median_ms: Math.round(median * 100) / 100, max_ms: sorted.at(-1) };
  };
  console.log(JSON.stringify({
    browser: browser.version(),
    audio_sha256: createHash('sha256').update(audio).digest('hex'),
    browser_background_requests_blocked_by_proxy: otherOrigins.length,
    page_external_requests_blocked: externalPageOrigins.length,
    warm_navigation_to_ready: stats('navigation_to_ready_ms'),
    warm_tts_request_to_start: stats('tts_request_to_start_ms'),
    warm_clip_end_to_spoken_reply: stats('clip_end_to_spoken_reply_ms'),
    samples,
  }, null, 2));
} finally {
  await browser?.close();
  offlineProxy.close();
}
