import test from 'node:test';
import assert from 'node:assert/strict';
import { SpeechOutputController, chooseLocalVoice, replyVoiceLanguage, speechRecoveryMessage } from '../src/speechController.ts';
import { formatFinancialSpeech } from '../src/financialSpeech.ts';

class Utterance {
  constructor(text) { this.text = text; this.lang = ''; this.voice = null; this.onstart = null; this.onend = null; this.onerror = null; }
}
const voice = { name: 'Local Hindi', lang: 'hi-IN', localService: true };
function setup(startTimeout=30,endTimeout=30) {
  const spoken=[], phases=[],cancels=[];
  const controller=new SpeechOutputController({speak:u=>spoken.push(u),cancel:()=>cancels.push(true),createUtterance:t=>new Utterance(t)},r=>phases.push(r),startTimeout,endTimeout);
  return {controller,spoken,phases,cancels};
}
test('local voice selection excludes remote voices and prefers requested language',()=>{
  assert.equal(chooseLocalVoice([{name:'cloud',lang:'hi-IN',localService:false},voice],'hi'),voice);
  assert.equal(chooseLocalVoice([{name:'cloud',lang:'en-US',localService:false}],'en'),null);
  assert.equal(chooseLocalVoice([{name:'English',lang:'en-IN',localService:true}],'hi'),null);
  assert.equal(chooseLocalVoice([{...voice,lang:'hi'}],'hi').lang,'hi');
});
test('reply voice follows the generated script without rewriting the reply', () => {
  assert.equal(replyVoiceLanguage('Of course. Upload your loan agreement.', 'hi'), 'en');
  assert.equal(replyVoiceLanguage('आपका loan agreement तैयार है।', 'en'), 'hi');
  assert.equal(replyVoiceLanguage('₹500', 'hi'), 'hi');
});
test('browser playback failures offer voice and output recovery', () => {
  assert.match(speechRecoveryMessage('not-allowed'), /Tap Replay/);
  assert.match(speechRecoveryMessage('voice-unavailable'), /device voice is unavailable/);
  assert.match(speechRecoveryMessage('audio-hardware'), /output device/);
});
test('financial narration preserves Indian grouping, decimals and sign',()=>{
  assert.equal(formatFinancialSpeech('INR 1,50,000 and ₹500.50', 'hi'),'एक लाख पचास हज़ार रुपये and पाँच सौ दशमलव पाँच शून्य रुपये');
  assert.equal(formatFinancialSpeech('2,50,000 INR; -0.25%', 'en'),'two lakh fifty thousand rupees; minus zero point two five percent');
  assert.equal(formatFinancialSpeech('INR 12,34 is damaged text.', 'en'),'INR 12,34 is damaged text.');
});
test('playback reports requested, started, and completed with its context',()=>{
  const {controller,spoken,phases}=setup();const context={caseId:'case-a',epoch:2,messageId:'msg-3'};
  controller.speak('नमस्ते',voice,context);spoken[0].onstart();spoken[0].onend();
  assert.deepEqual(phases.map(x=>x.phase),['PLAYBACK_REQUESTED','PLAYBACK_STARTED','PLAYBACK_COMPLETED']);
  assert.deepEqual(phases.at(-1).context,context);
  assert.equal(phases[0].startupMs, undefined);
  assert.ok(phases[1].startupMs >= 0);
  assert.equal(phases.at(-1).startupMs, phases[1].startupMs);
  assert.ok(phases.at(-1).playbackMs >= 0);
});
test('missing start and end events time out',async()=>{
  const first=setup(10,10);first.controller.speak('x',voice,{caseId:'c',epoch:0,messageId:'1'});
  await new Promise(r=>setTimeout(r,20));assert.equal(first.phases.at(-1).phase,'PLAYBACK_TIMEOUT');assert.equal(first.cancels.length,1);
  const second=setup(30,10);second.controller.speak('x',voice,{caseId:'c',epoch:0,messageId:'2'});second.spoken[0].onstart();
  await new Promise(r=>setTimeout(r,20));assert.equal(second.phases.at(-1).phase,'PLAYBACK_TIMEOUT');
});
test('speech errors fail visibly without being counted as completion',()=>{
  const {controller,spoken,phases}=setup();controller.speak('x',voice,{caseId:'c',epoch:0,messageId:'err'});spoken[0].onerror({error:'not-allowed'});
  assert.equal(phases.at(-1).phase,'PLAYBACK_FAILED');assert.equal(phases.at(-1).detail,'not-allowed');
});
test('cancelled utterance cannot report completion after replacement',()=>{
  const {controller,spoken,phases}=setup();controller.speak('old',voice,{caseId:'c',epoch:0,messageId:'old'});
  controller.speak('new',voice,{caseId:'c',epoch:0,messageId:'new'});spoken[0].onend();spoken[1].onstart();spoken[1].onend();
  assert.deepEqual(phases.map(x=>x.phase),['PLAYBACK_REQUESTED','PLAYBACK_CANCELLED','PLAYBACK_REQUESTED','PLAYBACK_STARTED','PLAYBACK_COMPLETED']);
});
test('financial spoken text expands INR and percentages using Indian scales',()=>{
  assert.equal(formatFinancialSpeech('INR 100000, INR 3000, INR 500 and 12.5%', 'hi'),'एक लाख रुपये, तीन हज़ार रुपये, पाँच सौ रुपये and बारह दशमलव पाँच प्रतिशत');
  assert.equal(formatFinancialSpeech('INR 100000 and 12.5%', 'en'),'one lakh rupees and twelve point five percent');
  assert.equal(formatFinancialSpeech('100000 rupees', 'hi'),'एक लाख रुपये');
});

test('replay starts a new utterance after completion, manual stop, and failure', () => {
  const { controller, spoken, phases, cancels } = setup();
  const context = { caseId: 'case', epoch: 3, messageId: 'reply', language: 'hi' };
  const reply = 'प्रोसेसिंग फ़ीस तीन हज़ार रुपये है।';
  const play = playbackId => controller.speak(reply, voice, { ...context, playbackId });

  play('original');
  spoken[0].onstart();
  spoken[0].onend();
  play('after-completion');
  spoken[1].onstart();
  controller.cancel();
  play('after-stop');
  spoken[1].onerror({ error: 'interrupted' });
  spoken[1].onend();
  spoken[2].onerror({ error: 'not-allowed' });
  play('after-failure');
  spoken[2].onstart();
  spoken[3].onstart();
  spoken[3].onend();

  assert.deepEqual(spoken.map(item => item.text), Array(4).fill(reply));
  assert.equal(cancels.length, 1);
  assert.deepEqual(phases.map(({ phase, context }) => [phase, context.playbackId]), [
    ['PLAYBACK_REQUESTED', 'original'], ['PLAYBACK_STARTED', 'original'], ['PLAYBACK_COMPLETED', 'original'],
    ['PLAYBACK_REQUESTED', 'after-completion'], ['PLAYBACK_STARTED', 'after-completion'], ['PLAYBACK_CANCELLED', 'after-completion'],
    ['PLAYBACK_REQUESTED', 'after-stop'], ['PLAYBACK_FAILED', 'after-stop'],
    ['PLAYBACK_REQUESTED', 'after-failure'], ['PLAYBACK_STARTED', 'after-failure'], ['PLAYBACK_COMPLETED', 'after-failure'],
  ]);
});

test('rapid replay neither cancels nor overlaps the current copy of a reply', () => {
  const { controller, spoken, phases, cancels } = setup();
  const context = { caseId: 'case', epoch: 0, messageId: 'latest', language: 'hi' };
  controller.speak('latest reply', voice, { ...context, playbackId: '1' });
  controller.speak('latest reply', voice, { ...context, playbackId: '2' });
  spoken[0].onstart();
  controller.speak('latest reply', voice, { ...context, playbackId: '3' });
  spoken[0].onend();

  assert.equal(spoken.length, 1);
  assert.equal(cancels.length, 0);
  assert.deepEqual(phases.map(item => item.phase), ['PLAYBACK_REQUESTED', 'PLAYBACK_STARTED', 'PLAYBACK_COMPLETED']);
});

test('end without start is a visible failure and allows a retry', () => {
  const { controller, spoken, phases } = setup();
  const context = { caseId: 'case', epoch: 0, messageId: 'latest' };
  controller.speak('latest reply', voice, context);
  spoken[0].onend();
  assert.equal(phases.at(-1).phase, 'PLAYBACK_FAILED');
  assert.match(phases.at(-1).detail, /without a start event/);

  controller.speak('latest reply', voice, context);
  spoken[1].onstart();
  spoken[1].onend();
  assert.equal(phases.at(-1).phase, 'PLAYBACK_COMPLETED');
});

test('native cancellation failure blocks a new utterance from overlapping until the queue resets', () => {
  const spoken = [];
  const phases = [];
  let canCancel = false;
  const controller = new SpeechOutputController({
    speak: utterance => spoken.push(utterance),
    cancel: () => { if (!canCancel) throw new Error('native cancel failed'); },
    createUtterance: text => new Utterance(text),
  }, result => phases.push(result));
  const context = { caseId: 'case', epoch: 0, messageId: 'first' };
  controller.speak('first', voice, context);
  spoken[0].onstart();
  controller.cancel();
  controller.speak('second', voice, { ...context, messageId: 'second' });
  assert.equal(spoken.length, 1);
  assert.equal(phases.at(-1).phase, 'PLAYBACK_FAILED');
  assert.match(phases.at(-1).detail, /native cancel failed/);

  canCancel = true;
  controller.speak('second', voice, { ...context, messageId: 'second' });
  spoken[0].onend();
  spoken[1].onstart();
  spoken[1].onend();
  assert.equal(phases.at(-1).phase, 'PLAYBACK_COMPLETED');
  assert.equal(phases.at(-1).context.messageId, 'second');
});

test('native utterance creation failure is visible and leaves playback retryable', () => {
  const spoken = [];
  const phases = [];
  let available = false;
  const controller = new SpeechOutputController({
    speak: utterance => spoken.push(utterance),
    cancel: () => {},
    createUtterance: text => {
      if (!available) throw new Error('SpeechSynthesisUtterance unavailable');
      return new Utterance(text);
    },
  }, result => phases.push(result));
  const context = { caseId: 'case', epoch: 0, messageId: 'latest' };
  controller.speak('latest reply', voice, context);
  assert.deepEqual(phases.map(({ phase }) => phase), ['PLAYBACK_FAILED']);
  assert.match(phases[0].detail, /Utterance unavailable/);
  assert.equal(spoken.length, 0);

  available = true;
  controller.speak('latest reply', voice, context);
  spoken[0].onstart();
  spoken[0].onend();
  assert.equal(phases.at(-1).phase, 'PLAYBACK_COMPLETED');
});

test('Safari/Chrome cancel-then-speak delay sequences replacement cleanly and exposes isSpeaking lock', async () => {
  const spoken = [];
  const phases = [];
  const cancels = [];
  const controller = new SpeechOutputController(
    { speak: u => spoken.push(u), cancel: () => cancels.push(true), createUtterance: t => new Utterance(t) },
    r => phases.push(r),
    200,
    200,
    { cancelDelayMs: 15 },
  );
  const context = { caseId: 'c', epoch: 0, conversationRevision: 1, messageId: 'm1', language: 'en', playbackId: '1' };
  assert.equal(controller.isSpeaking(), false);
  controller.speak('first reply', voice, context);
  assert.equal(controller.isSpeaking(), true);
  spoken[0].onstart();

  controller.speak('second reply', voice, { ...context, messageId: 'm2', playbackId: '2' });
  assert.equal(cancels.length, 1);
  assert.equal(spoken.length, 1);
  await new Promise(r => setTimeout(r, 25));
  assert.equal(spoken.length, 2);
  spoken[1].onstart();
  spoken[1].onend();
  assert.equal(controller.isSpeaking(), false);
  assert.equal(phases.at(-1).phase, 'PLAYBACK_COMPLETED');
});
