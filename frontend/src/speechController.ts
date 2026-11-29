export type SpeechPhase='VOICE_AVAILABLE'|'PLAYBACK_REQUESTED'|'PLAYBACK_STARTED'|'PLAYBACK_COMPLETED'|'PLAYBACK_CANCELLED'|'PLAYBACK_FAILED'|'PLAYBACK_TIMEOUT';
export type SpeechContext={caseId:string;epoch:number;conversationRevision:number;messageId:string;language:string;playbackId:string};
export type SpeechResult={phase:SpeechPhase;context:SpeechContext;detail?:string};
export type SpeechAdapter={speak:(utterance:SpeechSynthesisUtterance)=>void;cancel:()=>void;createUtterance?:(text:string)=>SpeechSynthesisUtterance};
export function localVoices(voices:SpeechSynthesisVoice[]){return voices.filter(v=>v.localService);}
export function chooseLocalVoice(voices:SpeechSynthesisVoice[],language:'hi'|'en'){
 const available=localVoices(voices).filter(voice=>voice.lang.toLowerCase().split(/[-_]/)[0]===language);
 return available.find(voice=>voice.lang.toLowerCase().replace('_','-')===`${language}-in`)||available[0]||null;
}
export class SpeechOutputController{
 private generation=0;private active:{utterance:SpeechSynthesisUtterance;context:SpeechContext;started:boolean;startTimer:ReturnType<typeof setTimeout>;endTimer:ReturnType<typeof setTimeout>|0}|null=null;
 private adapter:SpeechAdapter;private report:(result:SpeechResult)=>void;private startTimeout:number;private endTimeout:number;
 constructor(adapter:SpeechAdapter,report:(result:SpeechResult)=>void,startTimeout=5000,endTimeout=30000){this.adapter=adapter;this.report=report;this.startTimeout=startTimeout;this.endTimeout=endTimeout;}
 speak(text:string,voice:SpeechSynthesisVoice,context:SpeechContext){
  this.cancel();const token=++this.generation;const utterance=this.adapter.createUtterance?this.adapter.createUtterance(text):new SpeechSynthesisUtterance(text);utterance.voice=voice;utterance.lang=voice.lang;
  const active={utterance,context,started:false,startTimer:setTimeout(()=>finish('PLAYBACK_TIMEOUT','No playback start event was received.'),this.startTimeout),endTimer:0 as ReturnType<typeof setTimeout>|0};this.active=active;
  const current=()=>this.generation===token&&this.active===active;
  const finish=(phase:SpeechPhase,detail?:string)=>{if(!current())return;clearTimeout(active.startTimer);clearTimeout(active.endTimer||undefined);this.active=null;if(phase==='PLAYBACK_TIMEOUT'){this.generation++;this.adapter.cancel();}this.report({phase,context,detail});};
  utterance.onstart=()=>{if(!current())return;active.started=true;clearTimeout(active.startTimer);active.endTimer=setTimeout(()=>finish('PLAYBACK_TIMEOUT','Playback did not finish in time.'),this.endTimeout);this.report({phase:'PLAYBACK_STARTED',context});};
  utterance.onend=()=>finish('PLAYBACK_COMPLETED');utterance.onerror=e=>finish('PLAYBACK_FAILED',e.error||'speech error');
  this.report({phase:'PLAYBACK_REQUESTED',context});try{this.adapter.speak(utterance);}catch(e){finish('PLAYBACK_FAILED',String(e));}
 }
 cancel(){const active=this.active;if(!active)return;this.generation++;clearTimeout(active.startTimer);clearTimeout(active.endTimer||undefined);this.active=null;this.adapter.cancel();this.report({phase:'PLAYBACK_CANCELLED',context:active.context});}
}
