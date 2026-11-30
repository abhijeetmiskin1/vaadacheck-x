import { MicrophoneDiagnostics } from './MicrophoneDiagnostics';
import { createVoiceRecorder, prepareAudioUpload } from './audioCapture';
import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowDown, ArrowUpRight, AudioLines, Calculator, Camera, Check, ChevronDown, ChevronRight, CircleAlert, Clipboard, Download, FileText, History, Info, Mic, Send, ShieldCheck, Square, Trash2, Upload, Volume2 } from 'lucide-react';
import './style.css';
import DocumentCapture from './DocumentCapture';
import { CostPanel, LifecyclePanel } from './CaseRecords';
import { EvidencePackage } from './EvidencePackage';
import { describeCostCalculation, describeCosts, describeLifecycle, describeRepaymentEvidence } from './caseDetails';
import { useCaseDetails } from './useCaseDetails';
import { deriveVoiceStage, guideVoice, requestedReplyLanguage, type VoiceGuideContext } from './voiceguide';
import { buildPostUploadGuidance, buildSpokenVerificationSummary, deriveWorkflowGuidance, summarizeFindingsBreakdown } from './workflowCoordinator';
import { chooseLocalVoice, localVoices, replyVoiceLanguage, speechRecoveryMessage, SpeechOutputController, type SpeechPhase } from './speechController';
import { formatFinancialSpeech } from './financialSpeech';
import { RecordingSession } from './recordingSession';
import { RecordingPauseMonitor } from './recordingPause';

type Claim={id:string;category:string;segment:string;value:string|null;unit:string;confirmed:boolean;selected?:boolean;revision?:number;previous_values?:string[];ambiguity_indicators?:string[];candidate_interpretation?:{text:string;value:string|null;unit:string;confidence:string};source_reference?:{raw_transcript?:string;transcript_source?:string}};
type Evidence={page:number;text:string;document_hash:string;method?:string;quality?:number|null;document_id?:string|null;document_version?:number|null};
type Finding={finding_id:string;category:string;status:string;promised_value:string|null;document_value:string|null;unit?:string|null;document_unit?:string|null;evidence:Evidence|null;explanation:string};
type RevisionChange={key:string;category:string;explanation:string;previous_conflicted_with_promise?:boolean|null;current_conflicted_with_promise?:boolean|null;previous?:{value:string|null;unit?:string|null;evidence?:{page:number;text:string}};current?:{value:string|null;unit?:string|null;evidence?:{page:number;text:string}}};
type CapabilityValue=boolean|{available:boolean;detail?:string;languages?:string[]};
type CapabilityReport={app_version?:string;verification_engine_version?:string;source_commit?:string;build_id?:string;pdf_engine?:{name:string;version:string};storage?:{ready:boolean;mode?:string};capabilities?:Record<string,CapabilityValue>};
const API='';
const labels:Record<string,string>={principal:'Loan amount',processing_fee:'Processing fee',transaction_fee:'Transaction fee',administration_fee:'Administration fee',insurance:'Insurance',interest_rate:'Interest rate',reported_promise:'Reported promise'};
const amountFormat=new Intl.NumberFormat('en-IN');
const chargeFindingCategories=new Set(['processing_fee','documentation_fee','administration_fee','platform_fee','service_charge','transaction_fee',
  'insurance_premium','late_payment_charge','foreclosure_charge','prepayment_charge','penalty','tax','security_deposit']);
const deductionCheckStatuses=new Set(['CONTRADICTED','AMBIGUOUS','CONDITIONAL','ADDITIONAL_TERM']);
const unresolvedPromiseStatuses=new Set(['CONTRADICTED','AMBIGUOUS','CONDITIONAL','NOT_FOUND']);

function displayTerm(value:string|null|undefined,unit:string|null|undefined,fallback='No clear value'){
  if(value==null)return fallback;
  if(unit==='INR'){
    const amount=/^(-?)(\d+)(\.\d+)?$/.exec(value);
    return amount?`${amount[1]}₹${amountFormat.format(BigInt(amount[2]))}${amount[3]??''}`:value;
  }
  return unit==='percent'?`${value}%`:value;
}


const hindiTerms:Record<string,string>={principal:'लोन की राशि',processing_fee:'प्रोसेसिंग शुल्क',insurance:'बीमा',interest_rate:'ब्याज दर',administration_fee:'प्रशासन शुल्क',documentation_fee:'दस्तावेज़ शुल्क',apr:'वार्षिक प्रतिशत दर',disbursed_amount:'मिली हुई लोन राशि',net_disbursement:'कटौती के बाद मिली राशि',sanctioned_amount:'मंज़ूर राशि'};
function termLabel(category:string,language:'hi'|'en'){
  return (language==='hi'?hindiTerms[category]:undefined)||labels[category]||category.replace(/_/g,' ');
}
function displayVoiceValue(value:string|null,category:string,unit:string,language:'hi'|'en'){
  if(value===null)return language==='hi'?'जाँच बाकी है':'needs review';
  if(category==='insurance'){
    if(language==='hi')return ({optional:'वैकल्पिक है',required:'अनिवार्य है',not_required:'अनिवार्य नहीं है',absent:'नहीं है'} as Record<string,string>)[value]||value;
    return ({optional:'is optional',required:'is compulsory',not_required:'is not required',absent:'is not included'} as Record<string,string>)[value]||value;
  }
  if(value==='0'&&unit==='INR')return language==='hi'?'शून्य रुपये':'zero rupees';
  if(!/^\d+(?:\.\d+)?$/.test(value))return value;
  return unit==='INR'?(language==='hi'?`${value} रुपये`:`₹${amountFormat.format(BigInt(value.split('.')[0]))}${value.includes('.')?'.'+value.split('.')[1]:''}`):unit==='percent'?`${value}%`:value;
}
function naturalClaimPhrase(claim:Claim,language:'hi'|'en'){
  const label=termLabel(claim.category,language);
  const val=displayVoiceValue(claim.value,claim.category,claim.unit,language);
  if(language==='hi')return claim.category==='insurance'?`${label} ${val}`:`${label} ${val} है`;
  if(claim.category==='insurance')return `${label.toLowerCase()} ${val}`;
  return `the ${label.toLowerCase()} is ${val}`;
}
function describeFinding(f:Finding,language:'hi'|'en'){
  if(language==='en')return `${termLabel(f.category,language)}: ${f.explanation}${f.evidence?` Page ${f.evidence.page} says: ${f.evidence.text}`:''}`;
  const reported=f.promised_value!==null?` आपको ${displayVoiceValue(f.promised_value,f.category,f.unit??'',language)} बताया गया था।`:'';
  const written=f.document_value!==null&&['MATCHED','CONTRADICTED','ADDITIONAL_TERM'].includes(f.status)
    ?` लिखित शर्त: ${displayVoiceValue(f.document_value,f.category,f.document_unit??'',language)}।`:'';
  const states:Record<string,string>={MATCHED:'लिखित शर्त आपके बताए वादे से मिलती है।',CONTRADICTED:'लिखित शर्त आपके बताए वादे से अलग है।',NOT_FOUND:'यह शर्त दस्तावेज़ में नहीं मिली।',AMBIGUOUS:'लिखित शर्त साफ़ नहीं है। इसे जाँचें।',CONDITIONAL:'इस रकम या नियम पर एक शर्त लागू होती है।',ADDITIONAL_TERM:'दस्तावेज़ में एक अतिरिक्त शर्त मिली।'};
  return `${termLabel(f.category,language)}। ${states[f.status]||'यह शर्त जाँचें।'}${reported}${written}${f.evidence?` प्रमाण पेज ${f.evidence.page} पर है।`:''}`;
}

function App(){
  const [transcript,setTranscript]=useState(''); const [claims,setClaims]=useState<Claim[]>([]); const [promisesConfirmed,setPromisesConfirmed]=useState(false);
  const [caseId,setCaseId]=useState(''); const [caseSaved,setCaseSaved]=useState(false); const [savedCases,setSavedCases]=useState<{case_id:string;created_at:string}[]>([]);
  const [doc,setDoc]=useState<{id:string;name:string;pages:{page:number;text:string;method?:string;quality?:number}[]}|null>(null);
  const [findings,setFindings]=useState<Finding[]>([]); const [selectedEvidencePage,setSelectedEvidencePage]=useState<number|null>(null); const [busy,setBusy]=useState(''); const [error,setError]=useState('');
  const [revisionChanges,setRevisionChanges]=useState<RevisionChange[]>([]); const [revisionSummary,setRevisionSummary]=useState('');
  const [capabilityReport,setCapabilityReport]=useState<CapabilityReport|null>(null); const [capabilityState,setCapabilityState]=useState<'checking'|'ready'|'unavailable'>('checking');
  const [playbackState,setPlaybackState]=useState<SpeechPhase|'idle'>('idle');
  const [deviceVoices,setDeviceVoices]=useState<SpeechSynthesisVoice[]>([]);
  const [speechLanguage,setSpeechLanguage]=useState<'hi'|'en'>(()=>/^hi(?:-|$)/i.test(navigator.language ?? '')?'hi':'en');
  const [recognitionLanguage,setRecognitionLanguage]=useState<'auto'|'hi'|'en'>('auto');
  const [speechEnabled,setSpeechEnabled]=useState(true); const [guidedSession,setGuidedSession]=useState(false);
  const [latestReply,setLatestReply]=useState<{text:string;id:string;language:'hi'|'en'}|null>(null);
  const [speechDetail,setSpeechDetail]=useState(''); const speechController=useRef<SpeechOutputController|null>(null);
  const playbackSequence=useRef(0);
  const [listening,setListening]=useState(false); const [voiceStatus,setVoiceStatus]=useState('checking'); const [question,setQuestion]=useState(''); const [answer,setAnswer]=useState(''); const [understanding,setUnderstanding]=useState(''); const [understandingStatus,setUnderstandingStatus]=useState(''); const [receiptMessage,setReceiptMessage]=useState(''); const [checkId,setCheckId]=useState(''); const [selectedFinding,setSelectedFinding]=useState('');
  const [autoStopReady,setAutoStopReady]=useState(false);
  const [diagnosticActive,setDiagnosticActive]=useState(false);
  const [handsFreeMode,setHandsFreeMode]=useState(false);
  const handsFreeRef=useRef(false);
  const guidedSessionRef=useRef(false);
  useEffect(()=>{handsFreeRef.current=handsFreeMode;},[handsFreeMode]);
  useEffect(()=>{guidedSessionRef.current=guidedSession;},[guidedSession]);
  const [transcriptReview,setTranscriptReview]=useState<{purpose:'guide'|'promise'|'answer'|'navigation';warning:string;heard?:string;suggested?:string}|null>(null);
  const [guideInput,setGuideInput]=useState(''); const [guideMessages,setGuideMessages]=useState<{id:number;role:'assistant'|'citizen';text:string}[]>([]); const [guidePaused,setGuidePaused]=useState(false); const [pendingGuideConfirmation,setPendingGuideConfirmation]=useState(false); const [cameraOpen,setCameraOpen]=useState(false); const guideMessageId=useRef(0);
  const guideLog=useRef<HTMLDivElement>(null);
  const followGuide=useRef(true);
  const inputRef=useRef<HTMLInputElement>(null); const caseIdRef=useRef(''); const caseSwitchEpoch=useRef(0);
  const {costs,lifecycle,scenario,supporting,clarification,resetVersion,resetDetails,loadCosts,loadLifecycle,runScenario,clearScenario,attachSupporting,changeClarification}=useCaseDetails(caseIdRef,caseSwitchEpoch);
  const detailScopeReady=!!caseId&&caseIdRef.current===caseId;
  const detailCaseEpoch=caseSwitchEpoch.current;
  useEffect(()=>{
    if(!detailScopeReady)return;
    if(doc?.id)void loadCosts(caseId);
    void loadLifecycle(caseId);
  },[detailScopeReady,caseId,doc?.id,loadCosts,loadLifecycle]);

  const recorderRef=useRef<MediaRecorder|null>(null); const audioAcquisition=useRef<AbortController|null>(null); const recordingSession=useRef(new RecordingSession()); const voicePurpose=useRef<'promise'|'answer'|'navigation'|'guide'>('promise');
  const promptCategory=useRef<string>(); const correctionCategory=useRef<string>(); const guideRun=useRef(0); const guideSpeechPaused=useRef(false); const verifyInFlight=useRef<string|null>(null);
  const pendingConfirmation=useRef<string|null>(null);
  function confirmationSnapshot(items:Claim[]){return JSON.stringify(items.map(c=>[c.id,c.value,c.revision,c.selected!==false]));}
  function setConfirmation(items:Claim[]|null){pendingConfirmation.current=items?confirmationSnapshot(items):null;setPendingGuideConfirmation(!!items);}
  function cancelRecording(){if(recordingSession.current.cancel()){setListening(false);setBusy(status=>['Requesting microphone access','Transcribing audio'].includes(status)?'':status);}}
  async function refreshSavedCases(){const r=await fetch(`${API}/api/cases`);if(r.ok){const d=await r.json();setSavedCases(d.cases.filter((c:{privacy_mode:string})=>c.privacy_mode==='saved'));}}
  async function createTemporaryCase(){const epoch=caseSwitchEpoch.current;const r=await fetch(`${API}/api/cases`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({privacy_mode:'temporary'})});if(!r.ok)throw new Error('Could not start a private case.');const c=await r.json();if(epoch!==caseSwitchEpoch.current)return;caseIdRef.current=c.case_id;setCaseId(c.case_id);setCaseSaved(false);}
  useEffect(()=>{
    const synth=window.speechSynthesis;
    if(!synth||typeof window.SpeechSynthesisUtterance!=='function')return;
    const updateVoices=()=>{
      const voices=localVoices(synth.getVoices());
      setDeviceVoices(voices);
      if(voices.length)setPlaybackState(stage=>stage==='idle'?'VOICE_AVAILABLE':stage);
    };
    const controller=new SpeechOutputController({
      speak:u=>{if(synth.paused)synth.resume();synth.speak(u);},
      cancel:()=>synth.cancel(),
      resume:()=>synth.resume(),
      isPaused:()=>synth.paused,
    },result=>{
      setPlaybackState(result.phase);
      setSpeechDetail(result.detail?speechRecoveryMessage(result.detail):'');
      if(result.phase==='PLAYBACK_COMPLETED'&&handsFreeRef.current&&guidedSessionRef.current&&!guideSpeechPaused.current&&result.context.messageId!=='speaker-test'&&result.context.caseId===caseIdRef.current&&result.context.epoch===caseSwitchEpoch.current){
        const expectedCase=result.context.caseId, expectedEpoch=result.context.epoch, expectedRun=guideRun.current;
        window.setTimeout(()=>{
          if(handsFreeRef.current&&guidedSessionRef.current&&!guideSpeechPaused.current&&caseIdRef.current===expectedCase&&caseSwitchEpoch.current===expectedEpoch&&guideRun.current===expectedRun&&!speechController.current?.isSpeaking()&&!audioAcquisition.current){
            void capture('guide');
          }
        },450);
      }
    },5000,30000,{cancelDelayMs:40,keepAliveMs:10000});
    speechController.current=controller;
    const visibility=()=>{if(document.visibilityState==='hidden')controller.cancel();};
    updateVoices();
    synth.addEventListener('voiceschanged',updateVoices);
    document.addEventListener('visibilitychange',visibility);
    return()=>{
      controller.cancel();
      speechController.current=null;
      synth.removeEventListener('voiceschanged',updateVoices);
      document.removeEventListener('visibilitychange',visibility);
    };
  },[]);
  useEffect(()=>{fetch(`${API}/api/capabilities`).then(async r=>{if(!r.ok)throw new Error('Runtime capabilities are unavailable.');return r.json();}).then((d:CapabilityReport)=>{setCapabilityReport(d);setCapabilityState('ready');const asr=d.capabilities?.local_asr;const available=typeof asr==='boolean'?asr:!!asr?.available;setVoiceStatus(available?'ready':'unavailable');}).catch(()=>{setCapabilityState('unavailable');fetch(`${API}/api/voice/status`).then(r=>r.json()).then(d=>setVoiceStatus(d.status==='ready'?'ready':'unavailable')).catch(()=>setVoiceStatus('unavailable'));});refreshSavedCases().then(()=>createTemporaryCase()).catch(e=>setError(String(e)));return()=>{recordingSession.current.cancel();};},[]);
  async function parse(text=transcript, source:'typed'|'asr'='typed', target?:string, rawTranscript=text):Promise<Claim[]|null>{
    if(!caseId||caseIdRef.current!==caseId){setError('Starting your private case…');return null;}
    const requestCaseId=caseId, epoch=caseSwitchEpoch.current;
    const current=()=>caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch;
    setBusy('Checking what you said');setError('');
    try{
      const r=await fetch(`${API}/api/promises`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({transcript:text,transcript_source:source,case_id:requestCaseId,correction_category:target,raw_transcript:rawTranscript})});
      const d=await r.json();
      if(!r.ok)throw new Error(d.detail||'Could not read that promise. Try saying it another way.');
      if(!current())return null;
      const usableClaims=(d.claims as Claim[]).filter(c=>!target||c.category===target);
      if(!usableClaims.length)return null;
      setClaims(old=>mergeClaims(old,usableClaims));
      setConfirmation(null);setPromisesConfirmed(false);setFindings([]);setUnderstanding('');setUnderstandingStatus('');setQuestion('');setCheckId('');setSelectedFinding('');setSelectedEvidencePage(null);
      return usableClaims;
    }catch(e){if(current())setError(String(e));return null;}
    finally{if(current())setBusy('');}
  }
  function mergeClaims(existing:Claim[], incoming:Claim[]){
    const merged=new Map(existing.map(c=>[c.category,c]));
    for(const claim of incoming){const previous=merged.get(claim.category);merged.set(claim.category,{...previous,...claim,revision:claim.revision||1,previous_values:claim.previous_values||[]});}
    return [...merged.values()];
  }
  async function capture(purpose:'promise'|'answer'|'navigation'|'guide'='promise'){
    if(diagnosticActive||speechController.current?.isSpeaking())return;
    if(recorderRef.current?.state==='recording'){recorderRef.current.stop();return;}
    const recordingCaseId=caseId, epoch=caseSwitchEpoch.current;
    if(!recordingCaseId||caseIdRef.current!==recordingCaseId){setError('Starting your private case…');return;}
    if(voiceStatus!=='ready'){setError((capability('local_asr').detail||'Local speech recognition is unavailable.')+' You can type the same words instead.');return;}
    if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){setError('This browser cannot record audio here. Use localhost or HTTPS, or type your words.');return;}
    const attempt=recordingSession.current.begin();
    if(!attempt)return;
    const {signal}=attempt;
    audioAcquisition.current=attempt;
    const current=()=>!signal.aborted&&caseIdRef.current===recordingCaseId&&caseSwitchEpoch.current===epoch;
    cancelSpeech();
    setError('');setTranscriptReview(null);setPlaybackState('idle');setSpeechDetail('');
    setBusy('Requesting microphone access');setAutoStopReady(false);voicePurpose.current=purpose;
    let stream:MediaStream|undefined, recorder:MediaRecorder|undefined, timer:number|undefined;
    let pauseMonitor:RecordingPauseMonitor|undefined;
    let noSpeech=false;
    try{pauseMonitor=new RecordingPauseMonitor();}catch{/* Manual stop remains available. */}
    const cleanup=()=>{
      if(audioAcquisition.current===attempt)audioAcquisition.current=null;
      if(timer!==undefined)window.clearTimeout(timer);
      pauseMonitor?.close();
      pauseMonitor=undefined;
      stream?.getTracks().forEach(track=>track.stop());
      if(recorderRef.current===recorder)recorderRef.current=null;
    };
    signal.addEventListener('abort',()=>{
      try{if(recorder?.state==='recording')recorder.stop();}finally{cleanup();}
    },{once:true});
    try{
      stream=await navigator.mediaDevices.getUserMedia({audio:true});
      if(!current()){cleanup();recordingSession.current.finish(attempt);return;}
      const activeRecorder=createVoiceRecorder(stream);
      recorder=activeRecorder;recorderRef.current=activeRecorder;
      const chunks:Blob[]=[];
      activeRecorder.ondataavailable=e=>{if(!signal.aborted&&e.data.size)chunks.push(e.data);};
      activeRecorder.onerror=()=>{
        if(!current())return;recordingSession.current.cancel();
        setListening(false);setBusy('');setError('Recording stopped unexpectedly. Try again or type your words.');
      };
      activeRecorder.onstop=async()=>{
        cleanup();
        if(!current())return;
        setListening(false);
        if(noSpeech){
          recordingSession.current.finish(attempt);
          setBusy('');setError('No speech was detected. Tap the microphone and try again, or type your words.');
          return;
        }
        const prepared=await prepareAudioUpload(chunks,activeRecorder.mimeType,'promise-audio');
        if(!prepared.ok){recordingSession.current.finish(attempt);setBusy('');setError(prepared.error);return;}
        setBusy('Transcribing audio');
        try{
          const form=new FormData();form.append('file',prepared.blob,prepared.filename);form.append('language',recognitionLanguage);
          const response=await fetch(`${API}/api/voice/transcribe`,{method:'POST',body:form,signal});
          const data=await response.json();
          if(!response.ok)throw new Error(data.detail||'Speech transcription failed.');
          if(!current())return;
          if(data.uncertain){
            const reasons=Array.isArray(data.uncertainty_reasons)?data.uncertainty_reasons:[];
            const unsupported=reasons.includes('unsupported_language');
            const sigWarnings:string[]=Array.isArray(data.audio_diagnostics?.warnings)?data.audio_diagnostics.warnings:[];
            const micHint=sigWarnings.includes('input_very_quiet')?' Microphone audio was very quiet — check input gain or Microphone check.':sigWarnings.includes('input_clipping')?' Microphone audio clipped — move slightly back from the mic.':'';
            const warning=data.clarification_prompt
              ?`Heard: “${data.transcript}”. ${data.clarification_prompt} Review or edit the transcript before sending.${micHint}`
              :data.suggested_transcript
                ?`Heard: “${data.transcript}”. Did you mean “${data.suggested_transcript}”? Review or edit before sending.${micHint}`
                :unsupported||reasons.includes('language_unclear')
                  ?`Automatic recognition could not identify the language confidently. Choose English or Hindi and retry, or correct the transcript before using it.${micHint}`
                  :`Speech recognition is uncertain (heard: “${data.transcript}”). Try recording again or correct the transcript before using it.${micHint}`;
            if(purpose==='guide'||purpose==='navigation')setGuideInput(data.transcript);
            else if(purpose==='answer')setAnswer(data.transcript);
            else if(purpose==='promise')setTranscript(data.transcript);
            setTranscriptReview({purpose,warning,heard:data.transcript,suggested:data.suggested_transcript||undefined});return;
          }
          if(purpose==='answer')await assess(data.transcript);
          else if(purpose==='navigation')navigateToFinding(data.transcript);
          else if(purpose==='guide')await handleGuideTurn(data.transcript,'asr');
          else{setTranscript(data.transcript);await parse(data.transcript,'asr');}
        }catch(e){if(current())setError(String(e));}
        finally{if(recordingSession.current.finish(attempt)&&current())setBusy('');}
      };
      activeRecorder.start();setListening(true);setBusy('');
      try{
        pauseMonitor?.watch(stream,()=>{if(current())setAutoStopReady(true);},reason=>{
          if(!current()||activeRecorder.state!=='recording')return;
          noSpeech=reason==='no-speech';
          activeRecorder.stop();
        });
      }catch{pauseMonitor?.close();pauseMonitor=undefined;}
      timer=window.setTimeout(()=>{if(current()&&activeRecorder.state==='recording'){setError('Recording stopped at the 60-second limit.');activeRecorder.stop();}},60000);
    }catch{
      cleanup();recordingSession.current.finish(attempt);
      if(current()){setBusy('');setError('Microphone recording could not start. You can type your words instead.');}
    }
  }
  async function upload(file?:File):Promise<boolean>{if(!file||!caseId||caseIdRef.current!==caseId||busy||listening)return false;const requestCaseId=caseId, epoch=caseSwitchEpoch.current;const parentDocumentId=doc?.id;setBusy('Reading your agreement');setError('');try{const form=new FormData();form.append('file',file);form.append('case_id',requestCaseId);if(parentDocumentId)form.append('parent_document_id',parentDocumentId);const r=await fetch(`${API}/api/documents`,{method:'POST',body:form});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Document could not be read.');if((caseIdRef.current!==requestCaseId||caseSwitchEpoch.current!==epoch))return false;if(d.duplicate&&d.id===parentDocumentId){addGuideMessage('assistant','This file is identical to the current agreement. Your findings and understanding check are still available.',true);return true;}resetDetails();setDoc(d);setSelectedEvidencePage(null);setSelectedFinding('');setFindings([]);setUnderstanding('');setUnderstandingStatus('');setAnswer('');const changes=d.revision?.changes||[];const revSummary=changes.length?describeRevision(changes):'';setRevisionChanges(changes);setRevisionSummary(revSummary);setQuestion('');setCheckId('');if(changes.length)setUnderstanding('A new version was compared with the previous agreement. Review the changed terms before continuing.');const postUpload=buildPostUploadGuidance(d,claims,promisesConfirmed,revSummary,speechLanguage);if(postUpload.promptConfirmation)setConfirmation(claims);addGuideMessage('assistant',postUpload.message,!promisesConfirmed);if(promisesConfirmed&&claims.length)await verifyDocument(d.id,requestCaseId);return true;}catch(e){if(caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch){setError(String(e));addGuideMessage('assistant','I could not read that document. Your current case remains available; try another file or capture again.',true);}return false;}finally{if(caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch){setBusy('');if(inputRef.current)inputRef.current.value='';}} }
  async function verifyDocument(documentId:string,requestCaseId:string,overrideClaims?:Claim[]):Promise<boolean>{const activeClaims=overrideClaims??claims;const isConfirmed=overrideClaims?true:promisesConfirmed;if(!documentId||!activeClaims.length||!isConfirmed||caseIdRef.current!==requestCaseId)return false;const key=`${requestCaseId}:${documentId}:${confirmationSnapshot(activeClaims)}`;if(verifyInFlight.current===key)return false;verifyInFlight.current=key;const epoch=caseSwitchEpoch.current;setBusy('Comparing promises with evidence');setError('');try{const r=await fetch(`${API}/api/verify`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({case_id:requestCaseId,document_id:documentId,promises:activeClaims})});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Could not compare these terms.');if((caseIdRef.current!==requestCaseId||caseSwitchEpoch.current!==epoch))return false;const all=d.findings as Finding[];setFindings(all);const spoken=buildSpokenVerificationSummary(all,speechLanguage);addGuideMessage('assistant',spoken,true);return true;}catch(e){if(caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch){setError(String(e));addGuideMessage('assistant','The document was read, but verification did not complete. Please try the compare action again.',true);}return false;}finally{if(verifyInFlight.current===key)verifyInFlight.current=null;if(caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch)setBusy('');}}
  async function verify(){if(!doc||!claims.length||!promisesConfirmed)return;await verifyDocument(doc.id,caseId);}
  function updateClaim(id:string,value:string){setClaims(old=>old.map(c=>c.id===id?{...c,value,confirmed:false,ambiguity_indicators:value.trim()?[]:c.ambiguity_indicators,candidate_interpretation:value.trim()?undefined:c.candidate_interpretation}:c));setConfirmation(null);setPromisesConfirmed(false);setFindings([]);setUnderstanding('');setUnderstandingStatus('');setQuestion('');setCheckId('');}
  function toggleClaim(id:string,selected:boolean){setClaims(old=>old.map(item=>item.id===id?{...item,selected}:item));setConfirmation(null);setPromisesConfirmed(false);setFindings([]);setUnderstanding('');setUnderstandingStatus('');setQuestion('');setCheckId('');}
  async function confirmPromises(autoCompare=true):Promise<Claim[]|null>{const selected=claims.filter(c=>c.selected!==false);if(!caseId||caseIdRef.current!==caseId||!selected.length){setError('Select at least one reported promise to confirm.');return null;}if(selected.some(c=>c.ambiguity_indicators?.length)){setError('Review and correct every unclear financial value before confirming.');return null;}const requestCaseId=caseId, epoch=caseSwitchEpoch.current;setBusy('Saving your confirmed promises');setError('');try{const updated=await fetch(`${API}/api/claims`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({case_id:requestCaseId,claims:selected.map(c=>({claim_id:c.id,normalized_value:c.value,expected_revision:c.revision||1}))})});const updatedBody=await updated.json();if(!updated.ok)throw new Error(updatedBody.detail||'Could not save the corrected values.');if((caseIdRef.current!==requestCaseId||caseSwitchEpoch.current!==epoch))return null;const currentClaims=(updatedBody.claims||[]).map((c:Record<string,any>)=>({id:c.claim_id,revision:c.revision_number}));const returnedRevisionMap=Object.fromEntries(currentClaims.map((c:{id:string;revision:number})=>[c.id,c.revision]));const revisionMap=Object.fromEntries(claims.map(c=>[c.id,returnedRevisionMap[c.id]||c.revision||1]));const confirmation=await fetch(`${API}/api/claims/confirm`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({case_id:requestCaseId,claim_ids:selected.map(c=>c.id),claim_revisions:revisionMap})});const confirmationBody=await confirmation.json();if(!confirmation.ok)throw new Error(confirmationBody.detail||'Could not confirm the extracted promises.');if((caseIdRef.current!==requestCaseId||caseSwitchEpoch.current!==epoch))return null;const confirmedIds=new Set(selected.map(c=>c.id));const nextClaims=claims.map(c=>({...c,confirmed:confirmedIds.has(c.id),revision:revisionMap[c.id]||c.revision}));setPromisesConfirmed(true);setConfirmation(null);setClaims(nextClaims);if(autoCompare&&doc?.id){setBusy('');await verifyDocument(doc.id,requestCaseId,nextClaims);}return nextClaims;}catch(e){if(caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch)setError(String(e));return null;}finally{if(caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch)setBusy('');}}
  async function saveCurrentCase(){if(!caseId||caseIdRef.current!==caseId)return;const epoch=caseSwitchEpoch.current;try{const r=await fetch(`${API}/api/cases/${caseId}/save`,{method:'POST'});if(!r.ok)throw new Error('The case could not be saved locally.');if(epoch!==caseSwitchEpoch.current)return;setCaseSaved(true);await refreshSavedCases();}catch(e){setError(String(e));}}
  function resetGuide(){
    resetDetails();
    ++guideRun.current;guideSpeechPaused.current=false;promptCategory.current=undefined;correctionCategory.current=undefined;
    cancelSpeech();cancelRecording();setCameraOpen(false);setGuideMessages([]);setGuideInput('');setConfirmation(null);setTranscriptReview(null);
    setLatestReply(null);setPlaybackState('idle');setSpeechDetail('');setReceiptMessage('');setGuidedSession(false);setGuidePaused(false);
  }
  async function openSavedCase(id:string){
    const epoch=++caseSwitchEpoch.current;
    resetGuide();caseIdRef.current='';setBusy('Opening saved case');setError('');
    try{
      const r=await fetch(`${API}/api/cases/${id}`);
      if(!r.ok)throw new Error('Saved case could not be opened.');
      const d=await r.json();
      if(epoch!==caseSwitchEpoch.current)return;
      const active=d.case.active_document_id;
      let nextDoc=null;
      if(active){
        const documentResponse=await fetch(`${API}/api/documents/${active}?case_id=${encodeURIComponent(id)}`);
        if(!documentResponse.ok)throw new Error('The saved agreement could not be opened.');
        nextDoc=await documentResponse.json();
      }
      if(epoch!==caseSwitchEpoch.current)return;
      const nextClaims:Claim[]=d.claims.map((c:Record<string,any>)=>({id:c.claim_id,category:c.category,segment:c.original_text,value:c.normalized_value,unit:c.unit||'',confirmed:c.confirmed,selected:c.confirmed||!d.findings?.length,revision:c.revision_number,source_reference:c.source_reference,ambiguity_indicators:c.ambiguity_indicators}));
      const revisions=d.revisions||[];
      const changes:RevisionChange[]=revisions.length?revisions[revisions.length-1].changed_terms||[]:[];
      caseIdRef.current=id;setCaseId(id);setCaseSaved(true);setClaims(nextClaims);setDoc(nextDoc);setSelectedEvidencePage(null);
      setPromisesConfirmed(nextClaims.some(c=>c.confirmed)&&nextClaims.every(c=>c.selected===false||c.confirmed));
      setTranscript(nextClaims.map(c=>c.segment).join(' '));setFindings(d.findings||[]);setQuestion('');setAnswer('');setUnderstanding('');setUnderstandingStatus('');setCheckId('');setSelectedFinding('');
      setRevisionChanges(changes);setRevisionSummary(changes.length?describeRevision(changes):'');
    }catch(e){if(epoch===caseSwitchEpoch.current){caseIdRef.current=caseId;setError(String(e));}}
    finally{if(epoch===caseSwitchEpoch.current)setBusy('');}
  }
  async function deleteCase(){
    const prompt=caseSaved?'Delete this saved case and its documents from this device?':'Clear this temporary case and its document from memory?';
    if(!caseId||caseIdRef.current!==caseId||!window.confirm(prompt))return;
    const epoch=++caseSwitchEpoch.current;
    resetGuide();caseIdRef.current='';setBusy('Clearing case');setError('');
    let deleted=false;
    try{
      const r=await fetch(`${API}/api/cases/${caseId}`,{method:'DELETE'});
      if(!r.ok)throw new Error('The case could not be deleted.');
      deleted=true;
      if(epoch!==caseSwitchEpoch.current)return;
      setCaseId('');setClaims([]);setDoc(null);setSelectedEvidencePage(null);setFindings([]);setRevisionChanges([]);setRevisionSummary('');setTranscript('');setQuestion('');setAnswer('');setUnderstanding('');setUnderstandingStatus('');setCheckId('');setSelectedFinding('');setPromisesConfirmed(false);setCaseSaved(false);
      await createTemporaryCase();await refreshSavedCases();
    }catch(e){if(epoch===caseSwitchEpoch.current){if(!deleted)caseIdRef.current=caseId;setError(String(e));}}
    finally{if(epoch===caseSwitchEpoch.current)setBusy('');}
  }

  async function remove(){
    if(!doc||!caseId||caseIdRef.current!==caseId||busy||listening)return;
    const epoch=caseSwitchEpoch.current;
    setBusy('Removing agreement');setError('');
    try{
      const r=await fetch(`${API}/api/documents/${doc.id}?case_id=${encodeURIComponent(caseId)}`,{method:'DELETE'});
      if(epoch!==caseSwitchEpoch.current)return;
      if(!r.ok)throw new Error('Could not remove the agreement.');
      resetDetails();setDoc(null);setSelectedEvidencePage(null);setSelectedFinding('');setFindings([]);setRevisionChanges([]);setRevisionSummary('');setUnderstanding('');setUnderstandingStatus('');setQuestion('');setCheckId('');setAnswer('');
    }catch(e){if(epoch===caseSwitchEpoch.current)setError(String(e));}
    finally{if(epoch===caseSwitchEpoch.current)setBusy('');}
  }
  async function ask(findingId=selectedFinding,questionType?:'deduction'){const unresolved=findings.filter(f=>['CONTRADICTED','AMBIGUOUS','CONDITIONAL','ADDITIONAL_TERM','NOT_FOUND'].includes(f.status));const item=unresolved.find(f=>f.finding_id===findingId)||unresolved[0];if(!item){setError('There is no unresolved finding to check yet.');return false;}const requestCaseId=caseId,epoch=caseSwitchEpoch.current;setBusy('Preparing an understanding check');setError('');try{const r=await fetch(`${API}/api/understanding/start`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({case_id:requestCaseId,finding_id:item.finding_id,language:speechLanguage==='hi'?'hi-IN':'en',question_type:questionType})});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Could not start the understanding check.');if((caseIdRef.current!==requestCaseId||caseSwitchEpoch.current!==epoch))return;setSelectedFinding(item.finding_id);setCheckId(d.check_id);setQuestion(d.question);addGuideMessage('assistant',d.question,true);setUnderstanding('');setUnderstandingStatus('');setAnswer('');return true;}catch(e){if(caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch)setError(String(e));return false;}finally{if(caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch)setBusy('');}}
  async function assess(text=answer){setAnswer(text);if(!checkId)return;const requestCaseId=caseId,epoch=caseSwitchEpoch.current;const requestCheckId=checkId;setBusy('Checking your explanation');setError('');try{const r=await fetch(`${API}/api/understanding/answer`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({case_id:requestCaseId,check_id:requestCheckId,answer:text})});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Could not evaluate your explanation.');if((caseIdRef.current!==requestCaseId||caseSwitchEpoch.current!==epoch))return;const labels:Record<string,string>={UNDERSTOOD:'Understanding checked',MISUNDERSTOOD:'Needs another explanation',UNCERTAIN:'Answer unclear',DECLINED_TO_ANSWER:'No answer provided',NOT_CHECKED:'Not checked',INVALIDATED_BY_REVISION:'Check needs to be repeated'};const statusLabel=labels[d.status]||'Understanding check complete';setUnderstandingStatus(statusLabel);const explanation=`${statusLabel}. ${d.explanation}${d.finding_resolved===false?' The written agreement finding remains open; understanding does not resolve that discrepancy.':''}`;setUnderstanding(explanation);addGuideMessage('assistant',explanation,true);}catch(e){if(caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch)setError(String(e));}finally{if(caseIdRef.current===requestCaseId&&caseSwitchEpoch.current===epoch)setBusy('');}}
  function navigateToFinding(text:string){const normalized=text.toLowerCase();const keywords:Record<string,string[]>={processing_fee:['processing fee','fee','charge','फीस','शुल्क'],insurance:['insurance','बीमा'],interest_rate:['interest','rate','ब्याज'],principal:['loan amount','principal','loan','लोन','राशि']};let target=findings.find(item=>keywords[item.category]?.some(word=>normalized.includes(word)));if(!target&&/(next|अगला|आगे)/i.test(text)){target=findings.find(item=>item.status!=='MATCHED')||findings[0];}if(!target){say('Please name a term, such as processing fee or insurance.');return;}const element=document.querySelector(`[data-finding-id="${target.finding_id}"]`);element?.scrollIntoView({behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'center'});if(target.evidence)jumpToEvidence(target.evidence.page);say(`${labels[target.category]||target.category}. ${target.explanation}${target.evidence?` Page ${target.evidence.page} says: ${target.evidence.text}`:''} The page text is highlighted below. Open the original document if you need to inspect its layout.`);}
  function describeRevision(changes:RevisionChange[]){const resolved=changes.filter(c=>c.category==='RESOLVED').map(c=>labels[c.key]||c.key);const remaining=changes.filter(c=>c.current_conflicted_with_promise).map(c=>labels[c.key]||c.key);const additional=changes.filter(c=>c.category==='NEW_ADDITIONAL_TERM').map(c=>labels[c.key]||c.key.replace(/_/g,' '));const parts=[];if(resolved.length)parts.push(`${resolved.join(' and ')} ${resolved.length===1?'discrepancy has':'discrepancies have'} been resolved.`);if(remaining.length)parts.push(`${remaining.join(' and ')} ${remaining.length===1?'still differs':'still differ'} from what you reported.`);if(additional.length)parts.push(`A new term appears: ${additional.join(', ')}.`);return parts.join(' ')||'The compared written terms are unchanged.';}
  function capability(key:string):{label:string;available:boolean|null;detail:string}{const item=capabilityReport?.capabilities?.[key];if(typeof item==='boolean')return {label:item?'Available':'Unavailable',available:item,detail:''};if(item)return {label:item.available?'Available':'Unavailable',available:item.available,detail:item.detail||''};return {label:capabilityState==='checking'?'Checking':'Status unknown',available:null,detail:''};}
  function capabilityDisplay(key:string,available:boolean|null):string{if(key==='local_asr')return available===true?'Ready':available===false?'Unavailable':capabilityState==='checking'?'Checking':'Status unknown';if(key==='browser_tts')return available?'Selected device voice · test playback':'No local voice for selected language';if(key==='local_llm')return available===true?'Available':available===false?'Not configured':'Status unknown';if(key==='cloud_provider')return available===true?'Configured':available===false?'Off':'Status unknown';return available===true?'Available':available===false?'Unavailable':capabilityState==='checking'?'Checking':'Status unknown';}
  function jumpToEvidence(page:number){
    setSelectedEvidencePage(page);
    window.requestAnimationFrame(()=>{
      const evidence=document.getElementById(`document-page-${page}`);
      const disclosure=evidence?.closest('details');
      if(disclosure)disclosure.open=true;
      evidence?.focus({preventScroll:true});
      evidence?.scrollIntoView({behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'center'});
    });
  }
  function originalDocumentUrl(page:number){return caseAgreementUrl(doc?.id,page)??'#';}
  function caseAgreementUrl(documentId?:string|null,page?:number){
    if(!documentId||!detailScopeReady)return undefined;
    const url=`${API}/api/documents/${encodeURIComponent(documentId)}/file?case_id=${encodeURIComponent(caseId)}`;
    return page?`${url}#page=${page}`:url;
  }
  function supportingDocumentUrl(documentId:string,page?:number){
    const url=`${API}/api/cases/${encodeURIComponent(caseId)}/supporting-documents/${encodeURIComponent(documentId)}/file`;
    return page?`${url}#page=${page}`:url;
  }
  function clarificationExportUrl(id:string){
    return `${API}/api/cases/${encodeURIComponent(caseId)}/clarifications/${encodeURIComponent(id)}/export`;
  }
  async function startClarification(issueId:string){
    if(lifecycle.data?.clarifications?.some(record=>record.issue_id===issueId)||await changeClarification(caseId,{issue_id:issueId}))
      showCaseRecord('clarification-requests','documents-timeline-title');
  }
  function showCaseRecord(id:string,fallbackId=id){
    const caseEpoch=caseSwitchEpoch.current;
    const session=guideRun.current;
    requestAnimationFrame(()=>{
      if(caseIdRef.current!==caseId||caseSwitchEpoch.current!==caseEpoch||guideRun.current!==session)return;
      const target=document.getElementById(id)||document.getElementById(fallbackId);
      for(let parent=target?.parentElement?.closest('details');parent;parent=parent.parentElement?.closest('details')){
        parent.open=true;
      }
      if(target instanceof HTMLDetailsElement){
        target.open=true;
        target.querySelector('summary')?.focus();
      }else{
        target?.focus();
      }
    });
  }
  function downloadReceipt(){const blob=new Blob([receiptText()],{type:'text/plain;charset=utf-8'});const url=URL.createObjectURL(blob);const anchor=document.createElement('a');anchor.href=url;anchor.download=`vaadacheck-receipt-${caseId.slice(0,8)||'case'}.txt`;anchor.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);setReceiptMessage('Text receipt downloaded.');}
  function receiptText(){const lines:string[]=[];if(claims.length)lines.push(`What you reported: ${claims.map(c=>`${labels[c.category]||c.category}, ${c.value??'value needs review'} ${c.unit==='INR'?'rupees':c.unit==='percent'?'percent':''}`.trim()).join('; ')}.`);if(doc)lines.push(`Document reviewed: ${doc.name}.`);if(findings.length){lines.push('Comparison results:');for(const f of findings){lines.push(`${labels[f.category]||f.category}: ${statusText[f.status]||f.status}. ${f.explanation}${f.evidence?` Page ${f.evidence.page} says: ${f.evidence.text}`:''}`);}}else if(doc&&claims.length)lines.push('The comparison has not been run for the current document.');if(revisionChanges.length)lines.push(`Agreement revision: ${revisionSummary}`);if(understandingStatus)lines.push(`Understanding check: ${understandingStatus}. ${understanding}`);const questions=findings.filter(f=>['CONTRADICTED','AMBIGUOUS','CONDITIONAL','NOT_FOUND'].includes(f.status)).map(f=>labels[f.category]||f.category);const newTerms=revisionChanges.filter(c=>c.category==='NEW_ADDITIONAL_TERM').map(c=>labels[c.key]||c.key.replace(/_/g,' '));if(questions.length)lines.push(`Before agreeing, ask for written clarification about ${questions.join(', ')}.`);if(newTerms.length)lines.push(`Ask the lender whether the new ${newTerms.join(', ')} term is mandatory and how it changes the amount paid to you.`);return lines.join('\n');}
  async function copyReceipt(){try{await navigator.clipboard.writeText(receiptText());setReceiptMessage('Summary copied.');}catch{setReceiptMessage('Copy is unavailable here. Use Download .txt or read the summary aloud.');}}
  function cancelSpeech(){speechController.current?.cancel();}
  function say(text:string,messageId=`message-${guideMessageId.current}`,language=speechLanguage){
    if(diagnosticActive||audioAcquisition.current||!text.trim())return;
    const controller=speechController.current;
    const voices=window.speechSynthesis?.getVoices()||[];
    const voice=chooseLocalVoice(voices.length?voices:deviceVoices,language);
    if(!controller||!voice){
      cancelSpeech();
      setPlaybackState('PLAYBACK_FAILED');
      setSpeechDetail(!controller?'Speech playback is unavailable in this browser.':`No device-local ${language==='hi'?'Hindi':'English'} voice found.`);
      return;
    }
    setReceiptMessage('');
    controller.speak(formatFinancialSpeech(text,language),voice,{
      caseId:caseIdRef.current,epoch:caseSwitchEpoch.current,conversationRevision:guideMessageId.current,
      messageId,language,playbackId:String(++playbackSequence.current),
    });
  }
  function addGuideMessage(role:'assistant'|'citizen',text:string,speak=false,language=speechLanguage){
    if(role==='citizen')followGuide.current=true;
    const id=++guideMessageId.current;
    setGuideMessages(old=>[...old,{id,role,text}].slice(-30));
    const messageId=`guide-${id}`;
    if(role==='assistant'){
      const voiceLanguage=replyVoiceLanguage(text,language);
      setLatestReply({text,id:messageId,language:voiceLanguage});
      if(speak&&speechEnabled&&!guideSpeechPaused.current)say(text,messageId,voiceLanguage);
      else setSpeechDetail('');
    }
    return messageId;
  }
  function reviewPrompt(items:Claim[]){
    const included=items.filter(c=>c.selected!==false&&c.category!=='reported_promise'&&c.value!==null);
    if(!included.length){setConfirmation(null);return 'Select at least one clear reported term to review.';}
    setConfirmation(items);
    if(speechLanguage==='hi')return `मैंने सुना कि ${included.map(c=>naturalClaimPhrase(c,'hi')).join(' और ')}। क्या यह सही है?`;
    const joined=included.length===1?naturalClaimPhrase(included[0],'en'):`${included.slice(0,-1).map(c=>naturalClaimPhrase(c,'en')).join(', ')} and ${naturalClaimPhrase(included[included.length-1],'en')}`;
    return `I heard that ${joined}. ${included.length===1?'Is that correct?':'Are these correct?'}`;
  }
  function stopGuidance(){
    ++guideRun.current;guideSpeechPaused.current=true;
    cancelSpeech();cancelRecording();setCameraOpen(false);setGuidedSession(false);setGuidePaused(true);
    setConfirmation(null);promptCategory.current=undefined;correctionCategory.current=undefined;
  }
  async function handleGuideTurn(raw:string, source:'typed'|'asr'='typed'){
    const text=raw.trim();if(!text||!caseId||caseIdRef.current!==caseId)return;
    const epoch=caseSwitchEpoch.current, session=guideRun.current;
    const current=()=>caseIdRef.current===caseId&&epoch===caseSwitchEpoch.current&&session===guideRun.current;
    addGuideMessage('citizen',text);setGuideInput('');
    const context:VoiceGuideContext={claims,promisesConfirmed,document:doc,findings,question,revision:revisionChanges,busy,listening,selectedFinding,promptedCategory:promptCategory.current,pendingConfirmation:pendingConfirmation.current!==null,recentTurns:guideMessages.slice(-6)};
    const result=guideVoice(text,context);
    const action=result.action;
    const changesReplyLanguage=['explain','costs','scenario','cost_calculation','repayment_evidence','unresolved_promises','lifecycle','supporting_document'].includes(result.intent);
    const replyLanguage=changesReplyLanguage?requestedReplyLanguage(text)||speechLanguage:speechLanguage;
    if(replyLanguage!==speechLanguage)setSpeechLanguage(replyLanguage);
    let response=result.response;
    promptCategory.current=result.promptedCategory;
    if(result.intent==='stop'||result.intent==='pause'){
      stopGuidance();addGuideMessage('assistant','Okay. Voice guidance is paused. Tap Resume when you are ready.');return;
    }
    guideSpeechPaused.current=false;setGuidePaused(false);
    if(result.intent==='repeat')response=latestReply?.text||'Tell me what you were promised to begin.';
    else if(action.type==='start_promise_capture'){
      const target=correctionCategory.current;
      setTranscript(text);
      const parsed=await parse(action.transcript,source,target,text);
      if(!current())return;
      if(!parsed&&source==='asr')setGuideInput(text);
      if(parsed?.some(c=>c.category!=='reported_promise')){
        correctionCategory.current=undefined;
        const combined=mergeClaims(claims,parsed);
        const parsedCharges=parsed.filter(c=>chargeFindingCategories.has(c.category));
        const hasUnclearFeeMention=/\b(?:fee|fees|charge|charges|cost|process(?:ing)?|transaction)\b|शुल्क|फीस/i.test(text)&&parsedCharges.length===0;
        const next=[['processing_fee','the processing fee'],['insurance','insurance'],['interest_rate','the interest rate']].find(([key])=>!combined.some(c=>c.category===key));
        const coreTermsCollected=['principal','processing_fee','insurance'].every(category=>combined.some(claim=>claim.category===category));
        const heard=parsed.filter(c=>c.category!=='reported_promise').map(c=>`${labels[c.category]||c.category.replace(/_/g,' ')}${c.value===null?' needs review':`: ${c.value}${c.unit==='INR'?' rupees':c.unit==='percent'?' percent':''}`}`).join('; ');
        if(hasUnclearFeeMention){
          promptCategory.current='processing_fee';
          response=speechLanguage==='hi'
            ?`मैंने ${parsed.filter(c=>c.category!=='reported_promise').map(c=>`${termLabel(c.category,'hi')} ${displayVoiceValue(c.value,c.category,c.unit,'hi')}`).join('। ')} नोट किया। आपने किसी शुल्क का भी ज़िक्र किया—क्या वह प्रोसेसिंग शुल्क था या कोई अलग ट्रांजैक्शन शुल्क?`
            :`I noted ${heard}. You also mentioned a fee that wasn’t clear—did you mean the processing fee or a separate transaction fee?`;
        }else if(action.finishAfter||target||!next||coreTermsCollected)response=reviewPrompt(combined);
        else {
          promptCategory.current=next[0];
          response=speechLanguage==='hi'?`मैंने समझा: ${parsed.filter(c=>c.category!=='reported_promise').map(c=>`${termLabel(c.category,'hi')} ${displayVoiceValue(c.value,c.category,c.unit,'hi')}`).join('। ')}। क्या एजेंट ने ${termLabel(next[0],'hi')} के बारे में कुछ कहा? सब बताने के बाद कहें, ‘बस इतना ही’।`:`I noted ${heard}. Did the agent say anything about ${next[1]}? You can say “that’s all” to review.`;
        }
      }else{
        const hasAmount=/\d|\b(?:lakh|lac|crore|thousand|hazaar|hazar|rupees?|rupaye?|inr|rs|percent)\b|₹|लाख|करोड़|हजार|हज़ार|रुपये/i.test(text);
        const hasFeeCue=/\b(?:fee|fees|charge|charges|cost|process(?:ing)?|transaction)\b|शुल्क|फीस/i.test(text);
        const missingPrincipal=!claims.some(c=>c.category==='principal');
        if(hasAmount&&hasFeeCue&&missingPrincipal){
          response=speechLanguage==='hi'
            ?'मैंने एक राशि और शुल्क का ज़िक्र सुना, लेकिन शर्तें साफ़ नहीं हुईं। क्या आप लोन की राशि और उस शुल्क का नाम (जैसे प्रोसेसिंग शुल्क या ट्रांजैक्शन शुल्क) बता सकते हैं?'
            :'I heard an amount and a fee reference, but it wasn’t clear which terms they belong to. Could you confirm the loan amount and which fee you meant (for example, processing fee or transaction fee)?';
        }else if(hasAmount&&missingPrincipal){
          response=speechLanguage==='hi'
            ?'मैंने एक राशि सुनी—क्या वह लोन की राशि है जिसका एजेंट ने वादा किया था?'
            :'I heard an amount—was that the loan amount your agent promised?';
        }else if(hasAmount){
          response=speechLanguage==='hi'
            ?'मैंने एक राशि सुनी, लेकिन यह साफ़ नहीं है कि वह किस शर्त की है। कृपया शर्त का नाम बताएं।'
            :'I heard an amount, but it’s not clear which loan term it belongs to. Could you name the term?';
        }else{
          response='I could not identify a financial value. Tell me the term and value the lender or agent reported.';
        }
      }
    }
    else if(action.type==='review_promises'){
      const included=claims.filter(c=>c.selected!==false&&c.category!=='reported_promise');
      if(!included.length){
        response=replyLanguage==='hi'?'आपने अभी तक कोई मौखिक वादा नहीं बताया है। बताइए कि एजेंट ने लोन की राशि, प्रोसेसिंग शुल्क या बीमा के बारे में क्या कहा था।':'You haven’t reported any verbal promises yet. Tell me what your lender or agent promised, such as the loan amount, processing fee, or insurance.';
      }else if(action.category){
        const matched=included.find(c=>c.category===action.category);
        if(!matched){
          response=replyLanguage==='hi'?`आपने अभी तक ${termLabel(action.category,'hi')} के बारे में कोई वादा नहीं बताया है।`:`You haven’t reported a promise for ${termLabel(action.category,'en').toLowerCase()} yet. Tell me what your agent said about it if you’d like to add it.`;
        }else{
          const isConfirmed=promisesConfirmed||matched.confirmed;
          if(!isConfirmed)setConfirmation(claims);
          response=replyLanguage==='hi'
            ?`आपने बताया कि ${naturalClaimPhrase(matched,'hi')} (${isConfirmed?'पुष्टि हो चुकी है':'पुष्टि बाकी है'})।`
            :`You reported that ${naturalClaimPhrase(matched,'en')} (${isConfirmed?'confirmed':'pending your confirmation'}).`;
        }
      }else{
        const phrases=included.map(c=>naturalClaimPhrase(c,replyLanguage));
        const joined=replyLanguage==='hi'?phrases.join(' और '):(phrases.length===1?phrases[0]:`${phrases.slice(0,-1).join(', ')} and ${phrases[phrases.length-1]}`);
        if(promisesConfirmed){
          response=replyLanguage==='hi'
            ?`आपने बताया कि ${joined}। इन वादों की पुष्टि हो चुकी है।`
            :`You reported that ${joined}. These reported promises are confirmed.${findings.length?' Ask me to compare them with the agreement or explain any term.':doc?' Your agreement is already uploaded — ask me to compare them whenever you’re ready.':' Add your written agreement to compare them.'}`;
        }else{
          setConfirmation(claims);
          response=replyLanguage==='hi'
            ?`आपने बताया कि ${joined}। इनकी पुष्टि अभी बाकी है। क्या यह सही है?`
            :`You reported that ${joined}. These reported promises are still pending your confirmation. ${included.length===1?'Is that correct?':'Are these correct?'}`;
        }
      }
    }
    else if(action.type==='compare_promises'){
      if(findings.length){
        if(action.category){
          const scoped=findings.filter(f=>f.category===action.category);
          if(scoped.length===1&&scoped[0].evidence)jumpToEvidence(scoped[0].evidence.page);
          response=scoped.length?scoped.map(f=>describeFinding(f,replyLanguage)).join(' '):`I don’t have a comparison finding for ${termLabel(action.category,replyLanguage)} yet.`;
        }else{
          response=buildSpokenVerificationSummary(findings,replyLanguage);
        }
      }else if(doc&&claims.length&&promisesConfirmed){
        await verifyDocument(doc.id,caseId);
        return;
      }else if(doc&&claims.length&&!promisesConfirmed){
        const included=claims.filter(c=>c.selected!==false&&c.category!=='reported_promise'&&c.value!==null);
        setConfirmation(claims);
        const list=included.map(c=>naturalClaimPhrase(c,replyLanguage));
        const joined=replyLanguage==='hi'?list.join(' और '):(list.length===1?list[0]:`${list.slice(0,-1).join(', ')} and ${list[list.length-1]}`);
        response=replyLanguage==='hi'
          ?`आपका समझौता तैयार है, लेकिन तुलना से पहले आपके बताए वादों (${joined}) की पुष्टि बाकी है। हाँ कहें या नीचे “Confirm promises & compare” दबाएँ।`
          :`Your agreement is read, and I have your reported promises (${joined}), which still need your confirmation before I compare them. Say yes or tap “Confirm promises & compare” below to see the results right away.`;
      }else if(doc&&!claims.length){
        const data=costs.data&&!costs.error?costs.data:await loadCosts(caseId);
        if(!current())return;
        response=data
          ?`${describeCosts(data,undefined,replyLanguage)} ${replyLanguage==='hi'?'यदि एजेंट ने कोई मौखिक वादा किया था, तो वह भी बताइए ताकि मैं समझौते से तुलना कर सकूँ।':'If your agent made any verbal promises, tell me so I can compare them against this agreement.'}`
          :(replyLanguage==='hi'?'आपका समझौता पढ़ लिया गया है। यदि एजेंट ने कोई मौखिक वादा किया था, तो बताइए ताकि मैं तुलना कर सकूँ।':'Your agreement has been read. Tell me any verbal promises your agent made so I can check for contradictions, or ask about a written term.');
      }
    }
    else if(result.intent==='finish_report')response=claims.length?(promisesConfirmed?result.response:reviewPrompt(claims)):'Tell me what the lender or agent promised first.';
    else if(result.intent==='affirm'){
      if(pendingConfirmation.current===confirmationSnapshot(claims)&&!promisesConfirmed){
        const confirmedClaims=await confirmPromises(false);if(!current())return;
        const paperFollowup=action.type==='request_confirmation'&&action.paperFollowup;
        if(confirmedClaims&&doc?.id){
          addGuideMessage('assistant',speechLanguage==='hi'?'आपके बताए वादों की पुष्टि हो गई। अब अपलोड किए गए समझौते से तुलना की जा रही है।':'Your reported promises are confirmed. Comparing them with your uploaded agreement now.',false,replyLanguage);
          await verifyDocument(doc.id,caseId,confirmedClaims);
          return;
        }
        response=confirmedClaims?(paperFollowup
          ? speechLanguage==='hi'?'वादों की पुष्टि हो गई। कागज़ की तस्वीर लेने के लिए “कैमरा खोलो” कहें या Take agreement photos दबाएँ।':'Your reported promises are confirmed. Say “open camera” or choose Take agreement photos to capture the paper agreement.'
          : speechLanguage==='hi'?'आपने चुने हुए वादों की पुष्टि कर दी है। अब तुलना के लिए लिखित समझौता जोड़ें।':'Your selected reported promises are now confirmed. Add the written agreement to compare them.')
          :'Review the values and use the confirmation control to try again.';
      }else response='Please ask to review your promises before you confirm them.';
    }
    else if(result.intent==='deny'||action.type==='edit_claim'){
      setConfirmation(null);
      response='Tell me which reported value is wrong and what it should be.';
      if(action.type==='edit_claim'){
        setCameraOpen(false);
        correctionCategory.current=action.category;
        if(action.category){
          response=`What is the correct ${labels[action.category]||action.category.replace(/_/g,' ')}? Please say the term and its new value.`;
          if(action.transcript){
            setTranscript(text);
            const updated=await parse(action.transcript,source,action.category,text);if(!current())return;
            if(updated){correctionCategory.current=undefined;response=reviewPrompt(mergeClaims(claims,updated));}
            else if(source==='asr')setGuideInput(text);
          }
        }
      }
    }
    else if(action.type==='review_costs'){
      const data=doc?(costs.data&&!costs.error?costs.data:await loadCosts(caseId)):null;
      if(!current())return;
      const target=action.topic?`cost-${action.topic}`:'costs-title';
      showCaseRecord(target,'costs-title');
      response=data?describeCosts(data,action.topic,replyLanguage)
        :doc?(replyLanguage==='hi'?'लागत का प्रमाण अभी नहीं खुल सका। फिर से कोशिश करें।':'The cost evidence could not be loaded. Try again in Costs and consequences.')
        :(replyLanguage==='hi'?'लागत देखने के लिए पहले लिखित समझौता जोड़ें।':'Add the written agreement to check its costs.');
    }
    else if(action.type==='open_cost_scenario'){
      showCaseRecord('cost-scenario','costs-title');
      response=doc?(replyLanguage==='hi'?'जिस दर, अवधि या अन्य शर्त को जाँचना है, उसे दर्ज करें। फिर परिदृश्य की गणना करें।':'Enter the rate, tenure or other terms you want to test, then select Calculate scenario.')
        :(replyLanguage==='hi'?'परिदृश्य जाँचने के लिए पहले समझौता जोड़ें।':'Add an agreement before testing a scenario.');
    }
    else if(action.type==='review_cost_calculation'){
      const data=doc?(scenario.data??(costs.data&&!costs.error?costs.data:await loadCosts(caseId))):null;
      if(!current())return;
      showCaseRecord(scenario.data?'cost-calculation-repayment-scenario':'cost-calculation-repayment','costs-title');
      response=data?describeCostCalculation(data.repayment,replyLanguage)
        :(replyLanguage==='hi'?'गणना देखने के लिए लागत और परिणाम खोलें।':'Open Costs and consequences to view the repayment calculation once the agreement is available.');
    }
    else if(action.type==='review_unresolved_promises'){
      const unresolved=findings.filter(finding=>finding.promised_value!=null&&unresolvedPromiseStatuses.has(finding.status));
      showCaseRecord(findings.length?'comparison-results-title':'claim-review','written-title');
      response=unresolved.length?unresolved.map(finding=>describeFinding(finding,replyLanguage)).join(' ')
        :findings.length?(replyLanguage==='hi'?'तुलना में कोई खुला वादा नहीं मिला।':'The current comparison has no unresolved reported promises.')
          :(replyLanguage==='hi'?'खुले सवाल देखने के लिए वादों की समझौते से तुलना करें।':'Compare your confirmed promises with the agreement to see the open questions.');
    }
    else if(action.type==='review_repayment_evidence'){
      const data=doc?(lifecycle.data&&!lifecycle.error?lifecycle.data:await loadLifecycle(caseId)):null;
      if(!current())return;
      if(data&&doc){
        const {text:summary,target}=describeRepaymentEvidence(data,doc.id,action.topic,replyLanguage);
        if(action.topic==='clarification'&&!summary){
          const draft=data.clarifications?.find(record=>record.original_issue.related_document_id===doc.id);
          const issue=findings.find(finding=>unresolvedPromiseStatuses.has(finding.status));
          const question=draft?[...draft.events].reverse().find(event=>event.kind==='edited'||event.kind==='generated')?.text:undefined;
          if(question){
            showCaseRecord('clarification-requests','documents-timeline-title');
            response=question;
          }else if(issue){
            showCaseRecord(`finding-${issue.finding_id}`,'comparison-results-title');
            const term=termLabel(issue.category,replyLanguage);
            response=replyLanguage==='hi'?`कृपया ${term} की शर्त लिखित में समझाएं। मसौदा बनाने के लिए इस नतीजे के पास दिया बटन चुनें।`
              :`Please clarify the ${term} term in writing. Select Draft a clarification question next to the finding to save a case draft.`;
          }else{
            showCaseRecord(target,'documents-timeline-title');
            response=replyLanguage==='hi'?'सवाल का मसौदा बनाने के लिए पहले भुगतान का प्रमाण या समझौते की तुलना जोड़ें।'
              :'Add repayment evidence or compare your promises with the agreement to identify a question for a case draft.';
          }
        }else{
          showCaseRecord(target,'documents-timeline-title');
          response=summary;
          const missing=costs.data?.repayment.missing;
          if(action.topic==='needed'&&missing?.length)response+=` ${missing.slice(0,3).join(' ')}`;
        }
      }else{
        showCaseRecord('documents-timeline-title');
        response=doc?(replyLanguage==='hi'?'भुगतान का प्रमाण अभी नहीं खुल सका।':'The repayment evidence could not be loaded. Try again in Documents and timeline.')
          :(replyLanguage==='hi'?'भुगतान का प्रमाण देखने के लिए पहले समझौता जोड़ें।':'Add an agreement to review its repayment evidence.');
      }
    }
    else if(action.type==='review_document_lifecycle'){
      const data=lifecycle.data&&!lifecycle.error?lifecycle.data:await loadLifecycle(caseId);
      if(!current())return;
      showCaseRecord('documents-timeline-title');
      response=data?describeLifecycle(data,replyLanguage)
        :(replyLanguage==='hi'?'समयरेखा अभी नहीं खुल सकी। फिर से कोशिश करें।':'The document timeline could not be loaded. Try again in Documents and timeline.');
    }
    else if(action.type==='offer_supporting_document'){
      showCaseRecord('add-supporting-document','documents-timeline-title');
      response=doc?(replyLanguage==='hi'?'दस्तावेज़ का प्रकार और समझौते से उसका संबंध चुनें। फिर फ़ाइल चुनकर पुष्टि करें।':'Choose the document type and its relationship to the agreement. Then choose the file and confirm.')
        :(replyLanguage==='hi'?'सहायक दस्तावेज़ जोड़ने के लिए पहले समझौता जोड़ें।':'Add an agreement to attach a supporting document.');
    }
    else if(result.intent==='choose_upload')response='Tap “Choose agreement file” to upload it to this case.';
    else if(result.intent==='choose_camera'){
      response=speechLanguage==='hi'?'“Start camera” दबाएँ। ब्राउज़र में कैमरे की अनुमति दें या पेज की तस्वीरें अपलोड करें।':'Tap “Start camera” to request access, or upload page images.';
      setCameraOpen(true);
    }
    else if(result.intent==='navigate_term'||result.intent==='navigate_selected'){
      const finding=findings.find(item=>action.type==='navigate_term'?item.category===action.category:item.finding_id===selectedFinding);
      if(finding){
        setSelectedFinding(finding.finding_id);
        if(finding.evidence)jumpToEvidence(finding.evidence.page);
        if(result.intent==='navigate_selected')response=`${labels[finding.category]||finding.category}: ${finding.explanation}${finding.evidence?` See page ${finding.evidence.page}.`:''}`;
      }
    }
    else if(result.intent==='teach_back'){
      if(question)response=`Please answer in your own words. ${question}`;
      else{const started=await ask();if(started||!current())return;response='Select an unresolved finding to start an understanding check.';}
    }
    else if(result.intent==='teach_back_answer'){await assess(text);return;}
    else if(action.type==='explain_current_case'){
      const selected=findings.find(f=>action.category?f.category===action.category:action.useSelected&&f.finding_id===selectedFinding);
      const relevant=selected?[selected]:action.category?[]:findings.filter(f=>f.status!=='MATCHED').slice(0,2);
      if(selected?.evidence)jumpToEvidence(selected.evidence.page);
      if(action.category==='net_disbursement'&&(!selected?.evidence||selected.document_value==null||['NOT_FOUND','AMBIGUOUS','CONDITIONAL'].includes(selected.status))){
        response=replyLanguage==='hi'?'हाथ में मिलने वाली रकम स्पष्ट नहीं है। एजेंट से कटौतियाँ और खाते में मिलने वाली कुल रकम लिखित में पूछें।':'I cannot verify the amount you would receive. Ask for the written net disbursement and an itemized list of deductions.';
      }else if(!findings.length){
        if(doc&&claims.length&&promisesConfirmed){
          await verifyDocument(doc.id,caseId);
          return;
        }
        response=doc
          ?(claims.length
            ?(replyLanguage==='hi'?'आपका समझौता अपलोड हो चुका है। लिखित शर्तों से तुलना करने के लिए पहले अपने बताए वादों की पुष्टि करें।':'Your agreement is uploaded. Confirm your reported promises first so I can compare them and show the written evidence.')
            :(replyLanguage==='hi'?'आपका समझौता अपलोड हो चुका है। तुलना करने के लिए बताइए कि एजेंट ने क्या वादा किया था, या नीचे निकाले गए पाठ को देखें।':'Your agreement is uploaded. Tell me what your lender promised so I can compare it with the written terms, or inspect the extracted text below.'))
          :(replyLanguage==='hi'?'पहले लिखित समझौते से तुलना करें।':'Upload the written agreement and compare it first.');
      }else response=relevant.length?relevant.map(f=>describeFinding(f,replyLanguage)).join(' '):replyLanguage==='hi'?'जाँची गई शर्तों में कोई खुला सवाल नहीं मिला। प्रमाण देखने के लिए शर्त का नाम बताइए।':'I found no open issues in the compared terms. You can name a term to review its evidence.';
    }
    else if(result.intent==='clarify'){
      const asksAgent=/(ask|pooch|puch|bolna|सवाल|पूछ)/i.test(text);
      if(asksAgent){
        const unresolved=findings.filter(f=>['CONTRADICTED','AMBIGUOUS','CONDITIONAL','ADDITIONAL_TERM','NOT_FOUND'].includes(f.status));
        const additions=revisionChanges.filter(c=>c.category==='NEW_ADDITIONAL_TERM'&&!unresolved.some(f=>f.category===c.key));
        response=unresolved.length||additions.length?[...unresolved.map(f=>`Please clarify the ${labels[f.category]||f.category.replace(/_/g,' ')} term in writing before I agree.`),...additions.map(c=>`Please explain whether the new ${labels[c.key]||c.key.replace(/_/g,' ')} term is mandatory and how it changes the amount paid to me.`)].join(' '):findings.length?'I do not see an unresolved term in the current comparison.':'Compare your confirmed promises with the agreement first. Then I can help you ask about the written terms.';
      }else{
        const choices=findings.map(f=>labels[f.category]||f.category.replace(/_/g,' '));
        response=choices.length?`Which term should I explain or show? You can name ${[...new Set(choices)].join(', ')}.`:'Which part is unclear? You can name the loan amount, fee, insurance, or interest.';
      }
    }
    else if(action.type==='review_revision'&&action.previousOnly){
      const previous=revisionChanges.find(change=>change.key===action.category)?.previous;
      if(!action.category){
        response=replyLanguage==='hi'?'आप किस शर्त की पिछली राशि पूछ रहे हैं?':'Which term’s previous amount do you want to check?';
      }else if(previous?.value==null){
        response=replyLanguage==='hi'?'उस शर्त की पिछली राशि साफ़ नहीं मिली।':'I could not verify the previous value of that term.';
      }else{
        const term=termLabel(action.category,replyLanguage);
        const amount=displayVoiceValue(previous.value,action.category,previous.unit??'',replyLanguage);
        response=replyLanguage==='hi'?`पिछले समझौते में ${term}: ${amount}।`:`Previous agreement · ${term}: ${amount}.`;
      }
    }
    else if(result.intent==='revision')response=revisionSummary||'Add the revised agreement using “Upload a revised agreement”. I will compare it with the current agreement.';
    if(current())addGuideMessage('assistant',response,true,replyLanguage);
  }

  useEffect(()=>{if(caseId&&caseIdRef.current===caseId&&!guideMessages.length)addGuideMessage('assistant','Choose “Start voice conversation” to hear a welcome, or type a message below.',false);},[caseId]);
  useEffect(()=>{
    const log=guideLog.current;
    if(log&&followGuide.current)log.scrollTop=log.scrollHeight;
  },[guideMessages]);
  const recordingStatus=autoStopReady?'Listening · pause to finish, or tap the microphone to stop':'Listening · you can tap the microphone to stop';
  const statusText:Record<string,string>={MATCHED:'Matches',CONTRADICTED:'Differs',NOT_FOUND:'Not found',AMBIGUOUS:'Needs review',CONDITIONAL:'Conditional',ADDITIONAL_TERM:'Additional term'};
  const revisionText:Record<string,string>={RESOLVED:'Resolved',UNCHANGED:'Unchanged',MODIFIED:'Changed',NEW_CONTRADICTION:'New discrepancy',NEW_ADDITIONAL_TERM:'New financial term',REMOVED_TERM:'Missing from revised evidence',NEEDS_RECHECK:'Needs evidence review'};
  const voiceStage=deriveVoiceStage({claims,promisesConfirmed,document:doc,findings,question,revision:revisionChanges,busy,listening,selectedFinding,pendingConfirmation:pendingGuideConfirmation});
  const selectedSpeechVoice=chooseLocalVoice(deviceVoices,speechLanguage);
  const capabilityRows=[
    {key:'local_asr',label:'Local speech'},
    {key:'pdf_text',label:'PDF text'},
    {key:'local_ocr',label:'Scanned-page text'},
    {key:'local_tts',label:'Local voice playback'},
    {key:'browser_tts',label:'Device voice'}
  ].map(row=>({...row,...capability(row.key),available:row.key==='browser_tts'?!!selectedSpeechVoice:capability(row.key).available}));
  const step=findings.length?'understanding':promisesConfirmed||doc?'written':'promised';
  const isSpeaking=playbackState==='PLAYBACK_STARTED';
  const playbackFailed=playbackState==='PLAYBACK_FAILED'||playbackState==='PLAYBACK_TIMEOUT';
  const guideRecording=listening&&voicePurpose.current==='guide';
  const phase=listening?{key:'listening',title:'Listening',detail:recordingStatus}
    :busy==='Transcribing audio'?{key:'transcribing',title:'Transcribing',detail:'Turning your recording into text on this device.'}
    :busy?{key:'processing',title:'Processing',detail:busy}
    :isSpeaking?{key:'speaking',title:'Speaking',detail:'Tap Stop voice playback to interrupt.'}
    :playbackState==='PLAYBACK_REQUESTED'?{key:'processing',title:'Starting playback',detail:'Waiting for the device voice.'}
    :transcriptReview?{key:'review',title:'Review required',detail:'Check the editable transcript before using it.'}
    :error?{key:'error',title:'Needs attention',detail:'Read the message below to continue.'}
    :playbackFailed?{key:'error',title:'Playback unavailable',detail:'Read the reply or use Replay last reply.'}
    :voiceStage==='promise_review'||voiceStage==='promise_confirmation'?{key:'review',title:'Needs review',detail:'Check the proposed values and confirm the ones you reported.'}
    :voiceStage==='document_upload'?{key:'idle',title:'Ready for your agreement',detail:'Add the agreement file or take photos of the pages.'}
    :voiceStage==='ready_to_compare'?{key:'idle',title:'Ready to compare',detail:'Compare the written terms with what you confirmed.'}
    :voiceStage==='teach_back'?{key:'review',title:'Question ready',detail:'Answer in your own words, by voice or by typing.'}
    :findings.length?{key:'completed',title:'Comparison complete',detail:'Review the written terms and their evidence.'}
    :playbackState==='PLAYBACK_COMPLETED'?{key:'completed',title:'Playback finished',detail:'Confirm you heard it, or continue with text.'}
    :{key:'idle',title:'Ready when you are',detail:'Tap the microphone, then say what you were promised.'};
  const workflowGuidance=deriveWorkflowGuidance({claims,promisesConfirmed,document:doc,findings,question,understandingStatus,revisionChanges,busy});
  const findingsBreakdown=summarizeFindingsBreakdown(findings);
  async function runRecommendedAction(){
    if(workflowGuidance.actionType==='confirm_and_compare'||workflowGuidance.actionType==='confirm_promises'){await confirmPromises(true);return;}
    if(workflowGuidance.actionType==='upload_agreement'){inputRef.current?.click();return;}
    if(workflowGuidance.actionType==='run_comparison'){await verify();return;}
    if(workflowGuidance.actionType==='start_understanding'){if(await ask())requestAnimationFrame(()=>document.getElementById('understanding-answer')?.focus());return;}
    if(workflowGuidance.actionType==='answer_understanding'){document.getElementById('understanding-answer')?.focus();return;}
    if(workflowGuidance.actionType==='prepare_clarification'){document.getElementById('comparison-results-title')?.focus();return;}
    if(workflowGuidance.actionType==='start_or_report'){document.querySelector<HTMLInputElement>('.guide-composer input')?.focus();}
  }
  function startConversation(){
    setGuidedSession(true);guideSpeechPaused.current=false;setGuidePaused(false);
    const greeting=speechLanguage==='hi'?'नमस्ते। मैं वादाचेक हूँ। लोन एजेंट ने आपको क्या बताया था?':'Hello. I can help check your loan agreement. Tell me what you were promised, or add the agreement.';
    say(greeting,addGuideMessage('assistant',greeting,false));
  }
  return <main className="shell" id="main-content">
    <a className="skip-link" href="#voiceguide-title">Skip to conversation</a>
    <a className="skip-link" href="#workflow">Skip to verification workflow</a>
    <header className="topbar">
      <a className="brand" href="#" aria-label="VaadaCheck X home">
        <span className="brand-mark"><AudioLines size={24} aria-hidden="true"/></span>
        <span>VaadaCheck <span className="brand-x">X</span></span>
      </a>
      <div className="case-tools">
        <span className="case-mode"><ShieldCheck size={16} aria-hidden="true"/>{caseSaved?'Saved on this device':'Temporary case'}</span>
        <details className="case-menu">
          <summary>Manage case <ChevronDown size={16} aria-hidden="true"/></summary>
          <div className="case-menu-content">
            <p>{caseSaved?'This case is saved on this device.':'This case clears after 4 hours of inactivity.'}</p>
            <select aria-label="Open saved case" value={caseSaved?caseId:''} onChange={e=>{if(e.target.value){e.target.closest('details')?.removeAttribute('open');void openSavedCase(e.target.value);}}}>
              <option value="">{savedCases.length?'Open saved case':'No saved cases'}</option>
              {savedCases.map(c=><option key={c.case_id} value={c.case_id}>{new Date(c.created_at).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})}</option>)}
            </select>
            {!caseSaved&&<button className="quiet-button" onClick={()=>void saveCurrentCase()}>Save case</button>}
            <button className="quiet-button danger-button" onClick={()=>void deleteCase()}>{caseSaved?'Delete case':'Clear temporary case'}</button>
          </div>
        </details>
      </div>
    </header>
    <section className="intro" aria-labelledby="welcome-title">
      <div className="intro-copy">
        <h1 id="welcome-title">Before you say yes,<br/>know what’s written.</h1>
        <p className="lede">Tell VaadaCheck what you were promised. It compares your words with the agreement and shows you the page behind each finding.</p>
      </div>
      <div className="intro-aside">
        <ShieldCheck size={21} aria-hidden="true"/>
        <p><strong>Private on this device</strong><span>Agreement text and speech are processed locally. The microphone starts only when you tap it.</span></p>
      </div>
    </section>
    <section className="voiceguide" aria-labelledby="voiceguide-title">
      <div className="voice-console">
        <div className="voice-console-title"><AudioLines size={18} aria-hidden="true"/> Vaada VoiceGuide</div>
        <div className="voice-interaction">
          <div className="voice-dial">
            <button className="voice-mic" type="button" aria-label={guideRecording?'Stop recording':'Speak to Vaada VoiceGuide'}
              aria-pressed={guideRecording} disabled={diagnosticActive||!!busy||isSpeaking||playbackState==='PLAYBACK_REQUESTED'||listening&&!guideRecording}
              onClick={()=>guideRecording?recorderRef.current?.stop():void capture('guide')}>
              {guideRecording?<Square size={27} fill="currentColor" aria-hidden="true"/>:<Mic size={34} strokeWidth={1.8} aria-hidden="true"/>}
            </button>
          </div>
          <div className="voiceguide-audio-status" data-phase={phase.key} role="status" aria-live="polite" aria-atomic="true">
            <strong><i aria-hidden="true"/>{phase.title}</strong>
            <p>{phase.detail}</p>
            {speechDetail&&<p>{speechDetail}</p>}
          </div>
        </div>
        <details className="capability-panel">
          <summary><span className="device-dot" data-ready={voiceStatus==='ready'} aria-hidden="true"/><span>{voiceStatus==='ready'?'Voice ready on this device':voiceStatus==='checking'?'Checking local voice':'Local voice unavailable'}</span><ChevronDown size={16} aria-hidden="true"/></summary>
          <div className="capability-grid">
            {capabilityRows.map(row=><div className="capability-item" key={row.key}>
              <span>{row.label}</span><strong className={row.available===true?'cap-available':'cap-unknown'}>{capabilityDisplay(row.key,row.available)}</strong>
              {row.detail&&<small>{row.detail}</small>}
            </div>)}
            <div className="capability-item"><span>Saved case storage</span><strong>{capabilityReport?.storage?.ready?'Ready':capabilityReport?.storage?.ready===false?'Unavailable':capabilityState==='checking'?'Checking':'Status unknown'}</strong></div>
          </div>
          {!chooseLocalVoice(deviceVoices,'hi')&&deviceVoices.length>0&&<p className="capability-note">Hindi playback needs an installed Hindi voice. You can read replies on screen.</p>}
          <p className="capability-note">Microphone recording {typeof navigator.mediaDevices?.getUserMedia==='function'&&typeof window.MediaRecorder==='function'?'is supported by this browser':'is unavailable in this browser'}. VaadaCheck requests permission when you use the microphone or camera.</p>
          {capabilityReport?.app_version&&<p className="engine-version">VaadaCheck {capabilityReport.app_version}</p>}
        </details>
      </div>
      <div className="conversation">
        <div className="voiceguide-heading">
          <div>
            <h2 id="voiceguide-title" tabIndex={-1}>Let’s check this together</h2>
            <p>Speak naturally or type your message.</p>
          </div>
          <div className="voice-languages">
            <label className="language-select">
              Speech recognition language
              <select value={recognitionLanguage} onChange={e=>setRecognitionLanguage(e.target.value as typeof recognitionLanguage)} disabled={!!busy||listening}>
                <option value="auto">Automatic</option><option value="en">English</option><option value="hi" lang="hi">हिन्दी</option>
              </select>
            </label>
            <label className="language-select">
              Spoken reply language
              <select aria-label="Spoken reply language" value={speechLanguage} onChange={e=>setSpeechLanguage(e.target.value as 'hi'|'en')}>
                <option value="hi" lang="hi">हिन्दी</option><option value="en" lang="en">English</option>
              </select>
            </label>
          </div>
        </div>
        <div className="voiceguide-log" ref={guideLog} role="log" tabIndex={0}
          aria-live="polite" aria-relevant="additions" aria-label="Conversation"
          onScroll={event=>{
            const log=event.currentTarget;
            followGuide.current=log.scrollHeight-log.scrollTop-log.clientHeight<48;
          }}>
          {guideMessages.map(message=><div key={message.id} className={`guide-message ${message.role}`}>
            {message.role==='assistant'&&<span className="message-avatar" aria-hidden="true"><AudioLines size={17}/></span>}
            <div>
              <span className="message-name">{message.role==='assistant'?'VaadaCheck':'You'}</span>
              <p dir="auto" lang={/[ऀ-ॿ]/.test(message.text)?'hi':'en'}>{message.text}</p>
            </div>
          </div>)}
        </div>
        {pendingGuideConfirmation&&<button className="inline-action" type="button" onClick={()=>document.getElementById('claim-review')?.focus()}>
          <Check size={16} aria-hidden="true"/> Review proposed promises <ArrowDown size={16} aria-hidden="true"/>
        </button>}
        <form className="guide-composer" onSubmit={e=>{
          e.preventDefault();
          if(!guideInput.trim())return;
          if(transcriptReview?.purpose==='navigation'){
            setTranscriptReview(null);setGuideInput('');navigateToFinding(guideInput);
          }else{
            if(transcriptReview?.purpose==='guide')setTranscriptReview(null);
            void handleGuideTurn(guideInput);
          }
        }}>
          <input value={guideInput} onChange={e=>setGuideInput(e.target.value)} aria-label="Say or type a message to Vaada VoiceGuide"
            placeholder={transcriptReview?.purpose==='guide'||transcriptReview?.purpose==='navigation'?'Edit your transcript…':'Type a message…'} dir="auto" disabled={!!busy||listening}/>
          <button className="primary" type="submit" aria-label="Send" disabled={!guideInput.trim()||!!busy||listening}><Send size={16} aria-hidden="true"/><span>Send</span></button>
        </form>
        {transcriptReview&&<div className="alert" role="alert"><CircleAlert size={19} aria-hidden="true"/><span>{transcriptReview.warning}</span>{transcriptReview.suggested&&<button className="quiet-button" type="button" onClick={()=>{if(transcriptReview.purpose==='guide'||transcriptReview.purpose==='navigation')setGuideInput(transcriptReview.suggested!);else if(transcriptReview.purpose==='answer')setAnswer(transcriptReview.suggested!);else setTranscript(transcriptReview.suggested!);setTranscriptReview(null);}}>Use suggested wording</button>}</div>}
        {error&&<div className="alert" role="alert"><CircleAlert size={19} aria-hidden="true"/><span>{error}</span><button onClick={()=>setError('')} aria-label="Dismiss error">×</button></div>}
        <div className="guide-actions">
          {!guidedSession&&<button className="quiet-button conversation-start" type="button" disabled={diagnosticActive||!!busy||listening} onClick={startConversation}><Volume2 size={16} aria-hidden="true"/> Start voice conversation</button>}
          {guidedSession&&<button className="quiet-button" type="button" onClick={stopGuidance}>Stop conversation</button>}
          {guidedSession&&!diagnosticActive&&!listening&&!busy&&playbackState!=='PLAYBACK_STARTED'&&playbackState!=='PLAYBACK_REQUESTED'&&<button className="quiet-button" type="button" onClick={()=>void capture('guide')}>Tap to respond</button>}
          {guidePaused&&<button className="quiet-button" type="button" onClick={()=>{guideSpeechPaused.current=false;setGuidePaused(false);addGuideMessage('assistant','Voice guidance resumed. Tell me what you would like to do next.',true);}}>Resume guidance</button>}
          <button className="quiet-button" type="button" disabled={diagnosticActive||!latestReply||listening||!!busy} onClick={()=>{if(latestReply)say(latestReply.text,latestReply.id,latestReply.language);}}>Replay last reply</button>
          <details className="voice-settings">
            <summary>Voice options <ChevronDown size={16} aria-hidden="true"/></summary>
            <div className="voice-settings-content">
              <button className="quiet-button" type="button" onClick={()=>{cancelSpeech();guideSpeechPaused.current=true;setGuidePaused(true);}}>Stop voice playback</button>
              {playbackState==='PLAYBACK_COMPLETED'&&<button className="quiet-button" type="button" onClick={()=>setSpeechDetail('You confirmed you can hear the selected voice.')}>I can hear it</button>}
              <button className="quiet-button" type="button" onClick={()=>{if(speechEnabled)cancelSpeech();setSpeechEnabled(v=>!v);}}>{speechEnabled?'Continue with text':'Enable spoken replies'}</button>
              <button className="quiet-button" type="button" disabled={diagnosticActive||listening||!!busy} onClick={()=>say(speechLanguage==='hi'?'नमस्ते। क्या आप मेरी आवाज़ सुन पा रहे हैं?':'Hello. Can you hear my voice?','speaker-test')}>Test speaker</button>
              <label className="language-select"><input type="checkbox" checked={handsFreeMode} onChange={e=>setHandsFreeMode(e.target.checked)} /> Hands-free follow-up (starts listening only after playback finishes)</label>
              <p className="helper">{voiceStatus==='ready'?'Microphone: offline transcription ready.':'Microphone: offline transcription unavailable or checking.'} Reply voice: {selectedSpeechVoice?`${selectedSpeechVoice.name} (${selectedSpeechVoice.lang}, device-local)`:'none found'}</p>
            </div>
            <MicrophoneDiagnostics disabled={!!busy||listening||isSpeaking||playbackState==='PLAYBACK_REQUESTED'} active={diagnosticActive} onActiveChange={setDiagnosticActive} recognitionLanguage={recognitionLanguage} />
          </details>
        </div>
      </div>
      <div className="acquisition-bar">
        <p><strong>Add your agreement</strong><span>Take photos of every page or use a file you already have.</span></p>
        <div className="acquisition-actions">
          <button className="quiet-button" type="button" disabled={!!busy||listening} onClick={()=>setCameraOpen(true)}><Camera size={18} aria-hidden="true"/> Take agreement photos</button>
          <button className="quiet-button" type="button" disabled={!!busy||listening} onClick={()=>inputRef.current?.click()}><Upload size={18} aria-hidden="true"/> Choose agreement file</button>
        </div>
      </div>
    </section>
    {cameraOpen&&<DocumentCapture onCancel={()=>setCameraOpen(false)} onComplete={file=>{setCameraOpen(false);void upload(file);}} onSpeak={text=>addGuideMessage('assistant',text,true)}/>}
    {workflowGuidance.stage!=='new_conversation'&&<section className="guided-next" aria-label="Recommended next step">
      <div className="guided-next-copy">
        <span className="guided-stage">{workflowGuidance.stageLabel}</span>
        <strong>{workflowGuidance.headline}</strong>
        <p>{workflowGuidance.detail}</p>
      </div>
      {workflowGuidance.actionLabel&&<button className="primary" type="button" disabled={!!busy||listening} onClick={()=>void runRecommendedAction()}>{workflowGuidance.actionLabel} <ChevronRight size={16} aria-hidden="true"/></button>}
    </section>}
    {findings.length>0&&<section className="results-spotlight" aria-labelledby="spotlight-results-title">
      <div className="results-heading">
        <div><p className="kicker">Verification results</p><h2 id="spotlight-results-title" tabIndex={-1}>{findingsBreakdown.contradicted.length>0?`${findingsBreakdown.contradicted.length} ${findingsBreakdown.contradicted.length===1?'difference needs':'differences need'} your attention`:'Comparison results ready'}</h2></div>
        <div className="voice-actions">
          <button className="quiet-button" type="button" onClick={()=>say(buildSpokenVerificationSummary(findings,speechLanguage))} disabled={!selectedSpeechVoice||listening}><Volume2 size={16} aria-hidden="true"/> Read summary</button>
          {(findingsBreakdown.contradicted.length+findingsBreakdown.additional.length+findingsBreakdown.uncertainOrMissing.length)>0&&<button className="primary" type="button" disabled={!!busy||listening} onClick={async()=>{if(await ask())requestAnimationFrame(()=>document.getElementById('understanding-answer')?.focus());}}>Check my understanding</button>}
        </div>
      </div>
      <div className="summary-pills">
        <span className="summary-pill">{findingsBreakdown.matched.length} {findingsBreakdown.matched.length===1?'Match':'Matches'}</span>
        {findingsBreakdown.contradicted.length>0&&<span className="summary-pill contradicted">{findingsBreakdown.contradicted.length} {findingsBreakdown.contradicted.length===1?'Contradiction':'Contradictions'}</span>}
        {findingsBreakdown.additional.length>0&&<span className="summary-pill warning">{findingsBreakdown.additional.length} Additional {findingsBreakdown.additional.length===1?'term':'terms'}</span>}
        {findingsBreakdown.uncertainOrMissing.length>0&&<span className="summary-pill warning">{findingsBreakdown.uncertainOrMissing.length} Missing or needs review</span>}
      </div>
      <div className="finding-list">{findings.map(f=>{
        const label=labels[f.category]||f.category.replace(/_/g,' ');
        const canCheck=f.status!=='MATCHED';
        return <article className={`finding ${f.status.toLowerCase()}`} key={`spot-${f.finding_id}`}>
          <div className="finding-icon" aria-hidden="true">{f.status==='CONTRADICTED'?<CircleAlert size={18}/>:f.status==='MATCHED'?<Check size={18}/>:<Info size={18}/>}</div>
          <div className="finding-main">
            <div className="finding-top"><h3>{label}</h3><span className="status">{statusText[f.status]||f.status}</span></div>
            <p>{f.explanation}</p>
            <div className="values">
              <span><small>You reported</small><b>{displayTerm(f.promised_value,f.unit,'Not reported')}</b></span>
              <ChevronRight size={16} aria-hidden="true"/>
              <span><small>Agreement says</small><b>{displayTerm(f.document_value,f.document_unit??f.unit,f.status==='NOT_FOUND'?'Not specified':'Not clearly stated')}</b></span>
            </div>
            {f.evidence&&<blockquote><div><FileText size={14} aria-hidden="true"/> Page {f.evidence.page}</div><p>“{f.evidence.text}”</p></blockquote>}
            <div className="finding-actions">
              <button className="text-button" type="button" onClick={()=>say(describeFinding(f,speechLanguage))} disabled={!selectedSpeechVoice||listening}>Explain aloud</button>
              {f.evidence&&<button className="text-button" type="button" onClick={()=>jumpToEvidence(f.evidence!.page)}>Show page {f.evidence.page}</button>}
              {canCheck&&<button className="text-button" type="button" disabled={!!busy||listening} onClick={()=>void startClarification(f.finding_id)}>Prepare clarification</button>}
            </div>
          </div>
        </article>;
      })}</div>
    </section>}
    <nav className="path" aria-label="Case sections">
      <a className="path-step" href="#promised" aria-current={step==='promised'?'step':undefined}><span className="path-icon"><AudioLines size={17} aria-hidden="true"/></span><span>What was promised</span><ArrowUpRight size={15} aria-hidden="true"/></a>
      <a className="path-step" href="#written" aria-current={step==='written'?'step':undefined}><span className="path-icon"><FileText size={17} aria-hidden="true"/></span><span>What is written</span><ArrowUpRight size={15} aria-hidden="true"/></a>
      <a className="path-step" href="#understanding" aria-current={step==='understanding'?'step':undefined}><span className="path-icon"><Check size={17} aria-hidden="true"/></span><span>What is understood</span><ArrowUpRight size={15} aria-hidden="true"/></a>
      <a className="path-step path-record" href="#costs"><span className="path-icon"><Calculator size={17} aria-hidden="true"/></span><span>Costs and consequences</span><ArrowUpRight size={15} aria-hidden="true"/></a>
      <a className="path-step path-record" href="#documents-timeline"><span className="path-icon"><History size={17} aria-hidden="true"/></span><span>Documents and timeline</span><ArrowUpRight size={15} aria-hidden="true"/></a>
    </nav>
    <section className="workspace" id="workflow" tabIndex={-1} aria-label="Verification workflow">
      <div className="column">
        <article className="panel promise-panel" id="promised"><div className="panel-head"><div className="icon-box green"><AudioLines size={20}/></div><div><h2>What was promised</h2><p>Enter what the agent told you. Review voice transcripts before confirming.</p></div></div>
          <button className={`record ${listening?'recording':''}`} onClick={()=>listening?recorderRef.current?.stop():void capture('promise')} disabled={!!busy} aria-pressed={listening}><span className="record-icon" aria-hidden="true"><Mic size={21}/></span><span>{listening?'Tap to finish':'Tap to tell us'}</span><span className="record-hint">{busy==='Transcribing audio'?'Offline transcription…':listening?(autoStopReady?'Pause to finish automatically':'Tap to finish'):voiceStatus==='ready'?'Offline voice ready':'Type or save a recording to try again'}</span></button>
          <p className="voice-state" role="status">{voiceStatus==='ready'?'Local Whisper model ready · audio is processed in this app':voiceStatus==='checking'?'Checking local speech model…':'Offline speech unavailable · typed input still works'}</p>
          <div className="or"><span>or type it here</span></div><textarea aria-label="Your spoken promise" placeholder="For example: Agent ne bola ek lakh ka loan milega, processing fee zero hai…" value={transcript} onChange={e=>setTranscript(e.target.value)} dir="auto" />
          <div className="panel-footer"><span className="subtle"><ShieldCheck size={15}/> Your words are your report of what was said</span><button className="primary" disabled={!transcript.trim()||!!busy||listening} onClick={()=>{if(transcriptReview?.purpose==='promise')setTranscriptReview(null);void parse();}}>{claims.length?'Update promises':'Find my promises'}<ChevronRight size={16}/></button></div>
        </article>
          {claims.length>0&&<article className="panel claims-panel"><div className="section-title"><h2 id="claim-review" tabIndex={-1}>Your promises</h2><span className="count">{claims.length}</span></div><p className="helper">Review each proposed value. Edit any that need a correction, then confirm the terms you want to compare.</p><div className="claim-list">{claims.map(c=><div className="claim" key={c.id}><label className="claim-select"><input type="checkbox" aria-label={`Include ${labels[c.category]||c.category} in confirmation`} checked={c.selected!==false} disabled={!!busy||listening} onChange={e=>toggleClaim(c.id,e.target.checked)}/></label><div className="claim-description"><span className="claim-label">{labels[c.category]||c.category}</span><small>{c.segment}{(c.revision||1)>1?` · corrected ${c.revision} times`:''}</small>{c.ambiguity_indicators?.length? <div className="claim-ambiguity" role="status"><strong>Needs your review.</strong> The audio may be unclear. Heard: “{c.source_reference?.raw_transcript||transcript}”{c.candidate_interpretation?.text?` · Possible meaning: ${c.candidate_interpretation.text}`:''}. Enter the value you meant before confirming.</div>:null}</div><input id={`claim-value-${c.id}`} aria-label={`Correct ${labels[c.category]||c.category}`} value={c.value??''} placeholder="Review value" disabled={!!busy||listening} onChange={e=>updateClaim(c.id,e.target.value)}/></div>)}</div><button className={`confirm-claims ${promisesConfirmed?'confirmed':''}`} onClick={()=>void confirmPromises()} disabled={!!busy||listening}><Check size={15}/>{promisesConfirmed?'Promises confirmed':'I confirm these reported promises'}</button></article>}
      </div>
      <div className="column">
        <article className="panel document-panel" id="written"><div className="panel-head"><div className="icon-box blue"><FileText size={20}/></div><div><h2 id="written-title" tabIndex={-1}>What is written</h2><p>Check the agreement you received.</p></div></div>
          {!doc?<button className="dropzone" onClick={()=>inputRef.current?.click()} onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();void upload(e.dataTransfer.files[0]);}}><span className="upload-icon"><Upload size={20}/></span><strong>Choose a document</strong><span>Drop a PDF, JPG or PNG here. Up to 12 MB.</span></button>:<><div className="file-row"><span className="file-icon"><FileText size={20}/></span><div className="file-meta"><strong>{doc.name}</strong><span>{doc.pages.length} pages · SHA-256 recorded</span></div><button className="icon-button" disabled={!!busy||listening} onClick={()=>void remove()} aria-label="Delete uploaded document"><Trash2 size={17}/></button></div><button className="quiet-button upload-revision" onClick={()=>inputRef.current?.click()} disabled={!!busy}><Upload size={16}/> Upload a revised agreement</button></>}
          <input ref={inputRef} className="hidden" type="file" accept="application/pdf,image/jpeg,image/png,.pdf,.jpg,.jpeg,.png" onChange={e=>void upload(e.target.files?.[0])}/>
          <div className="doc-note"><Info size={16}/><p>Text is read on this device. For a scan, check unclear lines against the original page.</p></div>
          <button className="compare" disabled={!doc||!claims.length||!promisesConfirmed||!!busy||listening} onClick={()=>void verify()}><ShieldCheck size={18}/>{busy||'Compare promises with agreement'}</button>
        </article>
        {doc&&<details className="panel preview-panel preview-disclosure"><summary><span>Document text ({doc.pages.length} {doc.pages.length===1?'page':'pages'})</span><ChevronDown size={16} aria-hidden="true"/></summary><div className="document-text">{doc.pages.map(page=><div className={`doc-page ${selectedEvidencePage===page.page?'selected-evidence-page':''}`} id={`document-page-${page.page}`} tabIndex={-1} key={page.page}><span>Page {page.page} · {page.method==='ocr'?`local OCR · ${Math.round((page.quality||0)*100)}% confidence`:page.method==='unreadable'?'unreadable':'PDF text'}</span><p>{page.text||'No readable text. Retake this page in a clearer copy of the agreement.'}</p></div>)}</div></details>}
      </div>
    </section>
    <CostPanel key={`costs-${resetVersion}`} agreement={detailScopeReady?doc:null} costs={costs} scenario={scenario} disabled={!!busy||listening||!detailScopeReady}
      agreementLink={caseAgreementUrl} reload={()=>void loadCosts(caseId)} runScenario={input=>void runScenario(caseId,input)} clearScenario={clearScenario}/>
    <LifecyclePanel key={`lifecycle-${resetVersion}`} agreement={detailScopeReady?doc:null} lifecycle={lifecycle}
      supporting={supporting} clarification={clarification} disabled={!!busy||listening||!detailScopeReady}
      agreementLink={caseAgreementUrl} supportingLink={supportingDocumentUrl} reload={()=>void loadLifecycle(caseId)}
      attach={input=>doc&&detailScopeReady?attachSupporting(caseId,doc.id,input):Promise.resolve(false)}
      seedClarification={issueId=>void startClarification(issueId)}
      changeClarification={(id,event)=>changeClarification(caseId,event,id)} clarificationExport={clarificationExportUrl}>
      {detailScopeReady&&<EvidencePackage caseId={caseId} isCurrent={()=>caseIdRef.current===caseId&&caseSwitchEpoch.current===detailCaseEpoch}/>}
    </LifecyclePanel>
    {revisionChanges.length>0&&<section className="revision-panel panel" aria-labelledby="revision-title">
      <div className="section-title"><div><p className="kicker">Agreement history</p><h2 id="revision-title">Changes in this version</h2></div><button className="quiet-button" onClick={()=>say(revisionSummary)}><Volume2 size={16}/> Listen to summary</button></div>
      <p className="helper">{revisionSummary}</p>
      <div className="revision-list">{revisionChanges.map(change=>{
        const stillDiffers=change.current_conflicted_with_promise===true;
        const uncertain=change.category==='REMOVED_TERM'||change.category==='NEEDS_RECHECK';
        return <article className="revision-item" key={change.key} data-revision={stillDiffers?'conflict':uncertain?'uncertain':change.category.toLowerCase()}>
          <div className="finding-top"><h3>{labels[change.key]||change.key.replace(/_/g,' ')}</h3><span className="status">{stillDiffers&&change.category==='UNCHANGED'?'Still differs':revisionText[change.category]||change.category}</span></div>
          <p>{change.explanation}</p>
          <div className="revision-values">
            <span><small>Previous version</small><b>{displayTerm(change.previous?.value,change.previous?.unit)}</b>{change.previous?.evidence&&<blockquote>Page {change.previous.evidence.page} · “{change.previous.evidence.text}”</blockquote>}</span>
            <ChevronRight size={16} aria-hidden="true"/>
            <span><small>Current version</small><b>{displayTerm(change.current?.value,change.current?.unit)}</b>{change.current?.evidence&&<blockquote>Page {change.current.evidence.page} · “{change.current.evidence.text}”</blockquote>}</span>
          </div>
        </article>;
      })}</div>
    </section>}
    {(claims.length>0||findings.length>0||revisionChanges.length>0)&&<section className="receipt panel" aria-labelledby="receipt-title"><div className="section-title"><div><p className="kicker">Your case record</p><h2 id="receipt-title">A clear summary to keep</h2></div><div className="receipt-actions"><button className="quiet-button" onClick={()=>say(receiptText())} disabled={!selectedSpeechVoice} aria-label="Read the case summary aloud"><Volume2 size={16}/> Read aloud</button><button className="quiet-button" onClick={()=>void copyReceipt()}><Clipboard size={16}/> Copy</button><button className="quiet-button" onClick={downloadReceipt}><Download size={16}/> Download .txt</button></div></div><p className="helper">This summary reflects the current case data and cited document text. It is not a legal decision.</p>{claims.length>0&&<div className="receipt-block"><h3>What you reported</h3><ul>{claims.map(c=><li key={c.id}><strong>{labels[c.category]||c.category}:</strong> {c.value??'Value needs review'} {c.unit==='INR'?'INR':c.unit==='percent'?'%':''}{c.confirmed?' · confirmed by you':' · not yet confirmed'}</li>)}</ul></div>}{doc&&<div className="receipt-block"><h3>Document checked</h3><p>{doc.name} · {doc.pages.length} {doc.pages.length===1?'page':'pages'}.</p></div>}{findings.length>0&&<div className="receipt-block"><h3>What the document says</h3><ul className="receipt-findings">{findings.map(f=><li key={f.finding_id}><strong>{labels[f.category]||f.category} · {statusText[f.status]||f.status}</strong><p>{f.explanation}</p>{f.evidence&&<blockquote>Page {f.evidence.page}: “{f.evidence.text}” <button className="text-button" onClick={()=>jumpToEvidence(f.evidence!.page)}>Show evidence page</button></blockquote>}</li>)}</ul></div>}{revisionChanges.length>0&&<div className="receipt-block"><h3>Agreement changes</h3><p>{revisionSummary}</p>{revisionChanges.filter(c=>c.category==='NEW_ADDITIONAL_TERM').map(c=><p key={c.key}><strong>New term: {labels[c.key]||c.key.replace(/_/g,' ')}.</strong> {c.explanation} {c.current?.evidence&&`Page ${c.current.evidence.page}: “${c.current.evidence.text}”`}</p>)}</div>}{understandingStatus&&<div className="receipt-block"><h3>Understanding check</h3><p>{understandingStatus}: {understanding}</p><p>The finding remains open until the written terms are clarified.</p></div>}{(findings.some(f=>['CONTRADICTED','AMBIGUOUS','CONDITIONAL','NOT_FOUND'].includes(f.status))||revisionChanges.some(c=>c.category==='NEW_ADDITIONAL_TERM'))&&<div className="receipt-block receipt-questions"><h3>Questions to ask</h3><ul>{findings.filter(f=>['CONTRADICTED','AMBIGUOUS','CONDITIONAL','NOT_FOUND'].includes(f.status)).map(f=><li key={f.finding_id}>Please clarify the {labels[f.category]||f.category} term in writing before I agree.</li>)}{revisionChanges.filter(c=>c.category==='NEW_ADDITIONAL_TERM').map(c=><li key={c.key}>Is the new {labels[c.key]||c.key.replace(/_/g,' ')} mandatory, and how does it change the amount paid to me?</li>)}</ul></div>}{receiptMessage&&<p className="receipt-message" role="status">{receiptMessage}</p>}</section>}
    {findings.length>0&&<section className="results"><div className="results-heading"><div><p className="kicker">Your comparison</p><h2 id="comparison-results-title" tabIndex={-1}>Here’s what we found.</h2></div><div className="voice-actions"><button className="quiet-button" onClick={()=>void capture('navigation')} disabled={!!busy||voiceStatus!=='ready'}><Mic size={16}/> {listening&&voicePurpose.current==='navigation'?'Listening…':'Say a term to find its evidence'}</button><button className="quiet-button" onClick={()=>{const issue=findings.filter(x=>x.status!=='MATCHED').length; say(issue?`${issue} ${issue===1?'term needs':'terms need'} review. See the individual findings and their evidence.`:'Review each finding for matching terms and any terms that still need evidence.');}}><Volume2 size={16}/> Listen</button></div></div>
      <div className="finding-list">{findings.map(f=>{
        const label=labels[f.category]||f.category.replace(/_/g,' ');
        const claim=claims.find(item=>item.category===f.category);
        const canCheck=f.status!=='MATCHED';
        return <article className={`finding ${f.status.toLowerCase()}`} id={`finding-${f.finding_id}`} tabIndex={-1} data-finding-id={f.finding_id} key={f.finding_id}>
          <div className="finding-icon" aria-hidden="true">{f.status==='CONTRADICTED'?<CircleAlert size={18}/>:f.status==='MATCHED'?<Check size={18}/>:<Info size={18}/>}</div>
          <div className="finding-main">
            <div className="finding-top"><h3>{label}</h3><span className="status">{statusText[f.status]||f.status}</span></div>
            <p>{f.explanation}</p>
            <div className="values">
              <span><small>You were told</small><b>{displayTerm(f.promised_value,f.unit,'Not captured')}</b></span>
              <ChevronRight size={16} aria-hidden="true"/>
              <span><small>Agreement says</small><b>{displayTerm(f.document_value,f.document_unit??f.unit,f.status==='NOT_FOUND'?'Not specified':'Could not read a value')}</b></span>
            </div>
            {f.evidence&&<blockquote>
              <div><FileText size={14} aria-hidden="true"/> Page {f.evidence.page} · {f.evidence.method==='ocr'?'local OCR':'PDF text'} evidence</div><p>“{f.evidence.text}”</p>
              <div className="evidence-actions"><button className="text-button" onClick={()=>jumpToEvidence(f.evidence!.page)}>Show extracted page {f.evidence.page}</button><a className="text-button" href={originalDocumentUrl(f.evidence.page)} target="_blank" rel="noopener noreferrer">Open original document page</a></div>
            </blockquote>}
            <div className="finding-actions">
              <button className="text-button" type="button" onClick={()=>say(describeFinding(f,speechLanguage))} disabled={!selectedSpeechVoice||listening}>Listen to explanation</button>
              <button className="text-button" type="button" aria-pressed={selectedFinding===f.finding_id} onClick={()=>setSelectedFinding(f.finding_id)}>{selectedFinding===f.finding_id?'Selected for follow-up':'Select this finding for follow-up'}</button>
              {canCheck&&<button className="text-button" type="button" disabled={!!busy||listening} onClick={async()=>{if(await ask(f.finding_id))requestAnimationFrame(()=>document.getElementById('understanding-answer')?.focus());}}>Check my understanding</button>}
              {chargeFindingCategories.has(f.category)&&deductionCheckStatuses.has(f.status)&&<button className="text-button" type="button" disabled={!!busy||listening} onClick={async()=>{
                if(await ask(f.finding_id,'deduction'))requestAnimationFrame(()=>document.getElementById('understanding-answer')?.focus());
              }}>Check how this fee is collected</button>}
              {canCheck&&claim&&<button className="text-button" type="button" onClick={()=>document.getElementById(`claim-value-${claim.id}`)?.focus()}>Correct reported value</button>}
            </div>
            {canCheck&&<details className="finding-clarification"><summary>Question for the lender <ChevronDown size={15} aria-hidden="true"/></summary>
              <p>Please clarify the {label.toLowerCase()} term in writing before I agree.</p>
              <button className="text-button" type="button" disabled={!!busy||listening||clarification.pending} onClick={()=>void startClarification(f.finding_id)}>
                {lifecycle.data?.clarifications?.some(record=>record.issue_id===f.finding_id)?'View clarification request':'Draft a clarification question'}
              </button>
            </details>}
          </div>
        </article>;
      })}</div>
      <div className="consent panel" id="understanding"><div className="consent-mark"><Volume2 size={20}/></div><div className="consent-body"><h3>What is understood</h3><p className="helper">Explain an important term in your own words.</p>{!question?<button className="text-button" onClick={()=>void ask()} disabled={!!busy||listening}>Start a quick understanding check <ChevronRight size={16}/></button>:<><p className="question" dir="auto" lang={/[\u0900-\u097f]/.test(question)?'hi':'en'}>{question}</p><div className="answer-row"><input id="understanding-answer" value={answer} onChange={e=>setAnswer(e.target.value)} placeholder="Tell us what you understand…" aria-label="Explain your understanding"/><button className="primary" onClick={()=>{if(transcriptReview?.purpose==='answer')setTranscriptReview(null);void assess();}} disabled={!answer.trim()||!!busy||listening}>Check my answer</button><button className="mic-small" aria-label="Speak answer" onClick={()=>void capture('answer')} disabled={!!busy}><Mic size={17}/></button></div>{understanding&&<div className="understanding" role="status">{understanding} <button onClick={()=>say(understanding)}>Listen</button></div>}</>}</div></div>
    </section>}
    {!findings.length&&<section className="consent panel" id="understanding">
      <div className="consent-mark"><Check size={22} aria-hidden="true"/></div>
      <div className="consent-body"><h2>What is understood</h2><p className="helper">After comparing the agreement, select a finding and explain it in your own words.</p></div>
    </section>}
    <footer><span>VaadaCheck X</span><span>Local-first prototype · Not legal or financial advice</span></footer>
  </main>;
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
