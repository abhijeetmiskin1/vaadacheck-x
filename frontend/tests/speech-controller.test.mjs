import test from 'node:test';
import assert from 'node:assert/strict';
import { SpeechOutputController, chooseLocalVoice } from '../src/speechController.ts';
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
