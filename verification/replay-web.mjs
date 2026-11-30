import assert from 'node:assert/strict';

const [base, browserName, mode = 'controlled'] = process.argv.slice(2);
assert.ok(base && ['chromium', 'webkit'].includes(browserName), 'Usage: replay-web.mjs URL chromium|webkit [controlled|native]');
assert.ok(['controlled', 'native'].includes(mode), 'Mode must be controlled or native');

const { [browserName]: engine } = await import(process.env.PLAYWRIGHT_MODULE ?? 'playwright');
const browser = await engine.launch(browserName === 'chromium' && process.env.CHROMIUM_BINARY
  ? { executablePath: process.env.CHROMIUM_BINARY, args: ['--disable-background-networking'] }
  : {});
const context = await browser.newContext({ serviceWorkers: 'block' });
const page = await context.newPage();
const origin = new URL(base).origin;
const outside = [];
const pageErrors = [];
const caseIds = new Set();

await context.route('**/*', route => {
  const url = new URL(route.request().url());
  if (url.origin !== origin && ['http:', 'https:'].includes(url.protocol)) {
    outside.push(url.origin);
    return route.abort('internetdisconnected');
  }
  return route.continue();
});
await context.addInitScript(controlled => {
  const synth = window.speechSynthesis;
  const probe = window.replayProbe = { requests: [], microphoneCalls: 0, canceled: 0, behavior: 'complete', localVoiceAvailable: true };
  if (navigator.mediaDevices) {
    const getUserMedia = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia = (...args) => {
      probe.microphoneCalls++;
      return getUserMedia(...args);
    };
  }
  if (!synth) return;
  if (controlled) {
    window.SpeechSynthesisUtterance = class extends EventTarget {
      constructor(text) { super(); this.text = text; }
    };
    const voice = { name: 'Controlled local English', localService: true, lang: 'en-IN', voiceURI: 'test:english' };
    synth.getVoices = () => probe.localVoiceAvailable ? [voice] : [{ ...voice, localService: false }];
    let active;
    synth.cancel = () => {
      probe.canceled++;
      const previous = active;
      active = undefined;
      if (previous) previous.onerror({ error: 'interrupted' });
    };
    synth.speak = utterance => {
      if (active) throw new Error('Two utterances were queued simultaneously');
      active = utterance;
      const behavior = probe.behavior;
      const call = { text: utterance.text, language: utterance.lang, events: [] };
      probe.requests.push(call);
      queueMicrotask(() => {
        if (active !== utterance) return;
        if (behavior === 'fail') {
          active = undefined;
          call.events.push('not-allowed');
          utterance.onerror({ error: 'not-allowed' });
          return;
        }
        call.events.push('start');
        utterance.onstart();
        if (behavior === 'complete') {
          active = undefined;
          call.events.push('end');
          utterance.onend();
        }
      });
    };
  } else {
    const nativeSpeak = synth.speak.bind(synth);
    synth.speak = utterance => {
      const call = { text: utterance.text, language: utterance.lang, local: utterance.voice?.localService, events: [] };
      probe.requests.push(call);
      utterance.addEventListener('start', () => call.events.push('start'));
      utterance.addEventListener('end', () => call.events.push('end'));
      utterance.addEventListener('error', event => call.events.push(event.error || 'error'));
      nativeSpeak(utterance);
    };
  }
}, mode === 'controlled');
page.on('pageerror', error => pageErrors.push(error.message));
page.on('response', async response => {
  if (new URL(response.url()).pathname === '/api/cases' && response.request().method() === 'POST' && response.ok()) {
    caseIds.add((await response.json()).case_id);
  }
});

const button = name => page.getByRole('button', { name, exact: true });
const latestAssistant = page.locator('.guide-message.assistant p').last();
const phase = page.locator('.voiceguide-audio-status');
const requests = () => page.evaluate(() => window.replayProbe.requests);
const completed = () => page.waitForFunction(() => document.querySelector('.voiceguide-audio-status')?.getAttribute('data-phase') === 'completed');
const behavior = value => page.evaluate(action => { window.replayProbe.behavior = action; }, value);
const expectPhase = async value => {
  await page.waitForFunction(expected => document.querySelector('.voiceguide-audio-status')?.getAttribute('data-phase') === expected, value);
  assert.equal(await phase.getAttribute('data-phase'), value);
};

try {
  await page.goto(origin);
  await page.getByText('Temporary case', { exact: true }).waitFor();
  await page.getByLabel('Spoken reply language', { exact: true }).selectOption('en');
  if (mode === 'native') {
    const available = await page.waitForFunction(() => speechSynthesis.getVoices().some(voice =>
      voice.localService && /^en(?:-|_|$)/i.test(voice.lang)), null, { timeout: 8000 }).then(() => true, () => false);
    if (!available) {
      console.log(JSON.stringify({ browser: browserName, version: browser.version(), mode, result: 'no-device-local-English-voice' }));
      process.exitCode = 2;
    } else {
      await button('Start voice conversation').click();
      await completed();
      const reply = await latestAssistant.innerText();
      await page.locator('.voice-settings summary').click();
      await button('Replay last reply').click();
      await page.waitForFunction(() => window.replayProbe.requests[1]?.events.includes('end'));
      const completedCalls = await requests();
      assert.ok(completedCalls.every(call => call.local && call.events.join(',') === 'start,end'));

      await button('Replay last reply').click();
      await expectPhase('speaking');
      await button('Replay last reply').click();
      await button('Replay last reply').click();
      assert.equal((await requests()).length, 3);
      await button('Stop voice playback').click();
      await button('Replay last reply').click();
      await page.waitForFunction(() => window.replayProbe.requests[3]?.events.includes('end'));
      const calls = await requests();
      assert.deepEqual(calls.map(call => call.text), Array(4).fill(reply));
      assert.ok(calls.every(call => call.local));
      assert.deepEqual(calls[3].events, ['start', 'end']);
      console.log(JSON.stringify({ browser: browserName, version: browser.version(), mode, requests: calls, microphoneRequests: 0 }));
    }
  } else {
    await button('Start voice conversation').click();
    await completed();
    const greeting = await latestAssistant.innerText();
    assert.equal((await requests()).at(-1).text, greeting);
    await page.locator('.voice-settings summary').click();
    await button('Test speaker').click();
    await completed();
    assert.notEqual((await requests()).at(-1).text, greeting);
    await button('Replay last reply').click();
    await completed();
    assert.equal((await requests()).at(-1).text, greeting, 'speaker test must not replace the assistant reply');

    await behavior('hold');
    await button('Replay last reply').click();
    await expectPhase('speaking');
    const activeRequests = (await requests()).length;
    await button('Replay last reply').click();
    await button('Replay last reply').click();
    assert.equal((await requests()).length, activeRequests, 'rapid replays must share the active utterance');
    await button('Stop voice playback').click();
    await behavior('complete');
    await button('Replay last reply').click();
    await completed();
    assert.equal((await requests()).at(-1).text, greeting);

    await behavior('fail');
    await button('Replay last reply').click();
    await expectPhase('error');
    assert.equal((await requests()).at(-1).events[0], 'not-allowed');
    await behavior('complete');
    await button('Replay last reply').click();
    await completed();
    assert.equal((await requests()).at(-1).text, greeting);

    const beforeMissing = (await requests()).length;
    await page.evaluate(() => { window.replayProbe.localVoiceAvailable = false; });
    await button('Replay last reply').click();
    await expectPhase('error');
    await page.getByText('No device-local English voice found.', { exact: true }).waitFor();
    assert.equal(await latestAssistant.innerText(), greeting);
    assert.equal((await requests()).length, beforeMissing);
    await page.evaluate(() => { window.replayProbe.localVoiceAvailable = true; });
    await page.getByLabel('Spoken reply language', { exact: true }).selectOption('hi');
    await button('Replay last reply').click();
    await completed();
    assert.equal((await requests()).at(-1).language, 'en-IN', 'replay retains the language used by the original reply');
    await page.getByLabel('Spoken reply language', { exact: true }).selectOption('en');

    const previousCount = (await requests()).length;
    await page.getByRole('textbox', { name: 'Say or type a message to Vaada VoiceGuide' }).fill('What should I ask my agent?');
    await button('Send').click();
    await page.waitForFunction(previous => {
      const latest = [...document.querySelectorAll('.guide-message.assistant p')].at(-1)?.textContent;
      return latest && latest !== previous;
    }, greeting);
    const newReply = await latestAssistant.innerText();
    assert.notEqual(newReply, greeting);
    await button('Replay last reply').click();
    await completed();
    const calls = await requests();
    assert.ok(calls.length > previousCount);
    assert.equal(calls.at(-1).text, newReply);

    console.log(JSON.stringify({
      browser: browserName, version: browser.version(), mode, latestAssistantReplayed: true,
      completionStopFailureAndRetry: true, duplicateReplayCoalesced: true,
      localVoiceFallbackAndRetry: true, replyLanguagePreserved: true,
      microphoneRequests: await page.evaluate(() => window.replayProbe.microphoneCalls),
      controlledAdapterCalls: calls.length, outOfOriginRequests: outside.length,
    }));
  }
  assert.equal(await page.evaluate(() => window.replayProbe.microphoneCalls), 0);
  assert.deepEqual(outside, []);
  assert.deepEqual(pageErrors, []);
} finally {
  for (const id of caseIds) {
    await context.request.delete(`${origin}/api/cases/${encodeURIComponent(id)}`);
  }
  await browser.close();
}
