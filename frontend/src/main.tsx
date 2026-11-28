import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { AudioLines, Check, ChevronRight, CircleAlert, FileText, Info, Mic, ShieldCheck, Trash2, Upload, Volume2 } from 'lucide-react';
import './style.css';

type Claim={id:string;category:string;segment:string;value:string|null;unit:string;confirmed:boolean};
type Evidence={page:number;text:string;document_hash:string};
type Finding={category:string;status:string;promised_value:string|null;document_value:string|null;evidence:Evidence|null;explanation:string};
const API='';
const labels:Record<string,string>={principal:'Loan amount',processing_fee:'Processing fee',insurance:'Insurance',interest_rate:'Interest rate',reported_promise:'Reported promise'};

function App(){
  const [transcript,setTranscript]=useState(''); const [claims,setClaims]=useState<Claim[]>([]);
  const [doc,setDoc]=useState<{id:string;name:string;pages:{page:number;text:string}[]}|null>(null);
  const [findings,setFindings]=useState<Finding[]>([]); const [busy,setBusy]=useState(''); const [error,setError]=useState('');
  const [listening,setListening]=useState(false); const [question,setQuestion]=useState(''); const [answer,setAnswer]=useState(''); const [understanding,setUnderstanding]=useState('');
  const inputRef=useRef<HTMLInputElement>(null);
  useEffect(()=>{if(!('SpeechRecognition'in window)&&!('webkitSpeechRecognition'in window))setError('Voice recognition is unavailable in this browser. You can type the same words below.');},[]);
  async function parse(text=transcript){setBusy('Listening to your promise');setError('');try{const r=await fetch(`${API}/api/promises`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({transcript:text})});if(!r.ok)throw new Error('Could not read that promise. Try saying it another way.');const d=await r.json();setClaims(d.claims);setFindings([]);}catch(e){setError(String(e));}finally{setBusy('');}}
  function speak(){
    const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
    if(!Speech){setError('Your browser does not provide speech recognition. Type your promise instead.');return;}
    const rec=new Speech();rec.lang='hi-IN';rec.interimResults=false;setListening(true);setError('');
    rec.onresult=(ev:SpeechRecognitionEvent)=>{const spoken=ev.results[0][0].transcript;setTranscript(spoken);setListening(false);void parse(spoken);};
    rec.onerror=()=>{setListening(false);setError('We could not hear that clearly. Try again or type the promise.');};rec.onend=()=>setListening(false);rec.start();
  }
  async function upload(file?:File){if(!file)return;setBusy('Reading your agreement');setError('');setFindings([]);try{const form=new FormData();form.append('file',file);const r=await fetch(`${API}/api/documents`,{method:'POST',body:form});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Document could not be read.');setDoc(d);}catch(e){setError(String(e));}finally{setBusy('');if(inputRef.current)inputRef.current.value='';}}
  async function verify(){if(!doc||!claims.length)return;setBusy('Comparing promises with evidence');setError('');try{const r=await fetch(`${API}/api/verify`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({document_id:doc.id,promises:claims})});const d=await r.json();if(!r.ok)throw new Error(d.detail||'Could not compare these terms.');setFindings(d.findings);}catch(e){setError(String(e));}finally{setBusy('');}}
  function updateClaim(id:string,value:string){setClaims(old=>old.map(c=>c.id===id?{...c,value,confirmed:true}:c));setFindings([]);}
  async function remove(){if(doc)await fetch(`${API}/api/documents/${doc.id}`,{method:'DELETE'});setDoc(null);setFindings([]);}
  function ask(){const item=findings.find(f=>f.status==='CONTRADICTED'||f.status==='AMBIGUOUS');setQuestion(item?`अगर ${item.category==='processing_fee'?'processing fee':item.category==='insurance'?'insurance':'इस term'} की बात करें, तो agreement में क्या लिखा है?`:'कुल मिलाकर, sign करने से पहले आप किस term की written confirmation मांगेंगे?');setUnderstanding('');setAnswer('');}
  function assess(text=answer){setAnswer(text);const normalized=text.toLowerCase();const relevant=findings.find(f=>f.status==='CONTRADICTED');const feeAmount=relevant?.document_value;const mentionsFee=/(fee|charge|processing|₹|rupee|शुल्क|फीस)/.test(normalized);const includesAmount=feeAmount?new RegExp(`\\b${feeAmount.replace(/[.*+?^${}()|[\\]\\]/g,'\\$&')}\\b`).test(normalized):false;const correct=relevant&&((relevant.category==='processing_fee'&&mentionsFee&&(includesAmount||(!feeAmount&&/(deduct|charged|payable|कट|लगेगा)/.test(normalized))))||(relevant.category==='insurance'&&(/mandatory|required|ज़रूरी|अनिवार्य|compulsory/.test(normalized))));setUnderstanding(correct?'You identified the written condition. Ask for written clarification before agreeing.':'This answer may miss a condition shown in the agreement. Review the highlighted evidence and try explaining it again.');}
  function say(text:string){if('speechSynthesis'in window){const u=new SpeechSynthesisUtterance(text);u.lang='hi-IN';speechSynthesis.speak(u);}}
  const statusText:Record<string,string>={MATCHED:'Matches',CONTRADICTED:'Differs',NOT_FOUND:'Not found',AMBIGUOUS:'Needs review',CONDITIONAL:'Conditional'};
  return <main className="shell">
    <header className="topbar"><a className="brand" href="#"><span className="brand-mark"><AudioLines size={21}/></span><span>VaadaCheck<span className="brand-x"> X</span></span></a><div className="local"><span></span> Documents processed locally</div></header>
    <section className="intro"><div className="intro-copy"><p className="kicker">A clearer way to agree</p><h1>Before you say yes,<br/>know what’s written.</h1><p className="lede">Tell us what you were promised. We’ll compare it with the agreement and help you check what you understood.</p></div><div className="path" aria-label="Verification steps"><div className="path-step active"><span><Mic size={16}/></span><label>Your words</label></div><i></i><div className={`path-step ${doc?'active':''}`}><span><FileText size={16}/></span><label>Written terms</label></div><i></i><div className={`path-step ${findings.length?'active':''}`}><span><Check size={16}/></span><label>Your understanding</label></div></div></section>
    {error&&<div className="alert" role="alert"><CircleAlert size={17}/>{error}<button onClick={()=>setError('')} aria-label="Dismiss error">×</button></div>}
    <section className="workspace">
      <div className="column">
        <article className="panel promise-panel"><div className="panel-head"><div className="icon-box green"><AudioLines size={20}/></div><div><h2>What were you told?</h2><p>Say it in Hindi, Hinglish, or English.</p></div></div>
          <button className={`record ${listening?'recording':''}`} onClick={speak}><span className="record-icon"><Mic size={21}/></span><span>{listening?'Listening…':'Tap to tell us'}</span><span className="record-hint">{listening?'Tap to finish':'Browser speech service'}</span></button>
          <div className="or"><span>or type it here</span></div><textarea aria-label="Your spoken promise" placeholder="For example: Agent ne bola ek lakh ka loan milega, processing fee zero hai…" value={transcript} onChange={e=>setTranscript(e.target.value)} />
          <div className="panel-footer"><span className="subtle"><ShieldCheck size={15}/> Your words are treated as your account</span><button className="primary" disabled={!transcript.trim()||!!busy} onClick={()=>void parse()}>{claims.length?'Update promises':'Find my promises'}<ChevronRight size={16}/></button></div>
        </article>
        {claims.length>0&&<article className="panel claims-panel"><div className="section-title"><h2>Your promises</h2><span className="count">{claims.length}</span></div><p className="helper">Check the details. You can correct an amount before comparing.</p><div className="claim-list">{claims.map(c=><div className="claim" key={c.id}><div><span className="claim-label">{labels[c.category]||c.category}</span><small>{c.segment}</small></div><input aria-label={`Correct ${labels[c.category]||c.category}`} value={c.value??''} placeholder="Review value" onChange={e=>updateClaim(c.id,e.target.value)}/></div>)}</div></article>}
      </div>
      <div className="column">
        <article className="panel document-panel"><div className="panel-head"><div className="icon-box blue"><FileText size={20}/></div><div><h2>Your written agreement</h2><p>Upload the PDF you received.</p></div></div>
          {!doc?<button className="dropzone" onClick={()=>inputRef.current?.click()} onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();void upload(e.dataTransfer.files[0]);}}><span className="upload-icon"><Upload size={20}/></span><strong>Choose a document</strong><span>PDF up to 12 MB · Drop it here</span></button>:<div className="file-row"><span className="file-icon"><FileText size={20}/></span><div className="file-meta"><strong>{doc.name}</strong><span>{doc.pages.length} pages · SHA-256 recorded</span></div><button className="icon-button" onClick={()=>void remove()} aria-label="Delete uploaded document"><Trash2 size={17}/></button></div>}
          <input ref={inputRef} className="hidden" type="file" accept="application/pdf,.pdf" onChange={e=>void upload(e.target.files?.[0])}/>
          <div className="doc-note"><Info size={16}/><p>Evidence comes from text we can read in your PDF. Scanned pages and image uploads aren’t supported yet.</p></div>
          <button className="compare" disabled={!doc||!claims.length||!!busy} onClick={()=>void verify()}><ShieldCheck size={18}/>{busy||'Compare promises with agreement'}</button>
        </article>
        {doc&&<article className="panel preview-panel"><div className="section-title"><div><h2>Document text</h2><p className="helper">Extracted directly from your PDF</p></div><span className="page-tag">{doc.pages.length} {doc.pages.length===1?'page':'pages'}</span></div><div className="document-text">{doc.pages.map(page=><div className="doc-page" key={page.page}><span>Page {page.page}</span><p>{page.text||'No readable text on this page.'}</p></div>)}</div></article>}
      </div>
    </section>
    {findings.length>0&&<section className="results"><div className="results-heading"><div><p className="kicker">Your comparison</p><h2>Here’s what we found.</h2></div><button className="quiet-button" onClick={()=>{const issue=findings.filter(x=>x.status==='CONTRADICTED').length; say(issue?`We found ${issue} term that differs from what you reported.`:'The checked terms match the written agreement.');}}><Volume2 size={16}/> Listen</button></div>
      <div className="finding-list">{findings.map((f,i)=><article className={`finding ${f.status.toLowerCase()}`} key={`${f.category}-${i}`}><div className="finding-icon">{f.status==='CONTRADICTED'?<CircleAlert size={18}/>:f.status==='MATCHED'?<Check size={18}/>:<Info size={18}/>}</div><div className="finding-main"><div className="finding-top"><h3>{labels[f.category]||f.category}</h3><span className="status">{statusText[f.status]||f.status}</span></div><p>{f.explanation}</p><div className="values"><span><small>You were told</small><b>{f.promised_value??'Not captured'} {f.category==='interest_rate'?'%':f.category==='principal'||f.category==='processing_fee'?'INR':''}</b></span><ChevronRight size={16}/><span><small>Agreement says</small><b>{f.document_value??'Could not read a value'}</b></span></div>{f.evidence&&<blockquote><div><FileText size={14}/> Page {f.evidence.page} · evidence from your document</div><p>“{f.evidence.text}”</p></blockquote>}</div></article>)}</div>
      <div className="consent panel"><div className="consent-mark"><Volume2 size={20}/></div><div className="consent-body"><p className="kicker">Check what you understood</p><h3>Can you explain the important term in your own words?</h3>{!question?<button className="text-button" onClick={ask}>Start a quick understanding check <ChevronRight size={16}/></button>:<><p className="question" lang="hi">{question}</p><div className="answer-row"><input value={answer} onChange={e=>setAnswer(e.target.value)} placeholder="Tell us what you understand…" aria-label="Explain your understanding"/><button className="primary" onClick={()=>assess()} disabled={!answer.trim()}>Check my answer</button><button className="mic-small" aria-label="Speak answer" onClick={()=>{const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;if(!Speech){setError('Speech recognition is unavailable. Type your answer instead.');return;}const rec=new Speech();rec.lang='hi-IN';rec.onresult=(ev:SpeechRecognitionEvent)=>assess(ev.results[0][0].transcript);rec.start();}}><Mic size={17}/></button></div>{understanding&&<div className="understanding" role="status">{understanding} <button onClick={()=>say(understanding)}>Listen</button></div>}</>}</div></div>
    </section>}
    <footer><span>VaadaCheck X</span><span>Local-first prototype · Not legal or financial advice</span></footer>
  </main>;
}

declare global{interface Window{SpeechRecognition?:new()=>SpeechRecognition;webkitSpeechRecognition?:new()=>SpeechRecognition}interface SpeechRecognition extends EventTarget{lang:string;interimResults:boolean;onresult:((event:SpeechRecognitionEvent)=>void)|null;onerror:(()=>void)|null;onend:(()=>void)|null;start():void}interface SpeechRecognitionEvent extends Event{results:SpeechRecognitionResultList}}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
