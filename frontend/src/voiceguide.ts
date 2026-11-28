/** Pure, case-grounded voice guidance helpers. This module classifies language and
 * proposes UI actions; callers remain responsible for confirmation and all state changes.
 */

export type VoiceClaim = {
  id: string;
  category: string;
  value: string | null;
  unit?: string;
  confirmed?: boolean;
  selected?: boolean;
  revision?: number;
};

export type VoiceEvidence = {
  page: number;
  text: string;
};

export type VoiceFinding = {
  finding_id: string;
  category: string;
  status: string;
  promised_value: string | null;
  document_value: string | null;
  evidence: VoiceEvidence | null;
  explanation: string;
};

export type VoiceRevision = {
  key: string;
  category: string;
  explanation: string;
  previous?: { value: string | null; evidence?: VoiceEvidence };
  current?: { value: string | null; evidence?: VoiceEvidence };
};

export type VoiceDocument = {
  id: string;
  name: string;
  pages: Array<{ page: number; text: string }>;
};

/** Snapshot of existing UI data only. No browser objects, callbacks, or mutable stores. */
export type VoiceGuideContext = {
  claims: readonly VoiceClaim[];
  promisesConfirmed: boolean;
  document: VoiceDocument | null;
  findings: readonly VoiceFinding[];
  question: string;
  revision: readonly VoiceRevision[];
  busy: string;
  listening: boolean;
  selectedFinding?: string;
};

export type VoiceStage =
  | 'idle'
  | 'promise_review'
  | 'promise_confirmation'
  | 'document_upload'
  | 'ready_to_compare'
  | 'comparison_results'
  | 'teach_back'
  | 'revision_review'
  | 'busy';

export type VoiceIntent =
  | 'promise'
  | 'finish_report'
  | 'affirm'
  | 'deny'
  | 'correction'
  | 'choose_camera'
  | 'choose_upload'
  | 'explain'
  | 'navigate_selected'
  | 'navigate_term'
  | 'teach_back'
  | 'revision'
  | 'clarify'
  | 'repeat'
  | 'stop'
  | 'pause'
  | 'unsupported'
  | 'unknown';

export type VoiceAction =
  | { type: 'start_promise_capture' }
  | { type: 'request_confirmation' }
  | { type: 'decline_confirmation' }
  | { type: 'edit_claim'; category?: string }
  | { type: 'offer_camera_choice' }
  | { type: 'offer_upload_choice' }
  | { type: 'explain_current_case' }
  | { type: 'navigate_selected_finding' }
  | { type: 'navigate_term'; category?: string }
  | { type: 'start_teach_back' }
  | { type: 'review_revision' }
  | { type: 'ask_clarification' }
  | { type: 'repeat_last_response' }
  | { type: 'stop_listening' }
  | { type: 'pause_guidance' }
  | { type: 'no_action' };

export type VoiceGuideResult = {
  stage: VoiceStage;
  intent: VoiceIntent;
  action: VoiceAction;
  response: string;
};

const LABELS: Record<string, string> = {
  principal: 'loan amount',
  processing_fee: 'processing fee',
  insurance: 'insurance',
  interest_rate: 'interest rate',
  reported_promise: 'reported promise',
};

/** Infer the next useful stage from the case snapshot, without issuing any command. */
export function deriveVoiceStage(context: VoiceGuideContext): VoiceStage {
  if (context.busy) return 'busy';
  if (context.revision.length && context.document) return 'revision_review';
  if (context.question) return 'teach_back';
  if (context.findings.length) return 'comparison_results';
  if (!context.claims.length) return 'idle';
  if (!context.promisesConfirmed) return 'promise_review';
  if (!context.document) return 'document_upload';
  return 'ready_to_compare';
}

function normalize(text: string): string {
  return text.toLocaleLowerCase('hi-IN').normalize('NFKC').replace(/[’']/g, '').replace(/[^\p{L}\p{N}%]+/gu, ' ').trim();
}

function has(text: string, alternatives: readonly string[]): boolean {
  return alternatives.some((part) => (` ${text} `).includes(` ${normalize(part)} `));
}

function findCategory(text: string, context: VoiceGuideContext): string | undefined {
  const known = [...context.claims.map((claim) => claim.category), ...context.findings.map((finding) => finding.category)];
  const pairs: Array<[string, readonly string[]]> = [
    ['principal', ['principal', 'loan amount', 'amount', 'मूल राशि', 'कर्ज की रकम', 'loan']],
    ['processing_fee', ['processing fee', 'fee', 'शुल्क', 'फीस']],
    ['insurance', ['insurance', 'बीमा']],
    ['interest_rate', ['interest rate', 'interest', 'ब्याज दर', 'ब्याज']],
    ['reported_promise', ['promise', 'वादा']],
  ];
  for (const category of known) {
    const aliases = pairs.find(([key]) => key === category)?.[1] ?? [category.replace(/_/g, ' ')];
    if (has(text, aliases)) return category;
  }
  for (const [category, aliases] of pairs) if (known.includes(category) && has(text, aliases)) return category;
  return undefined;
}

function classify(text: string, context: VoiceGuideContext): { intent: VoiceIntent; action: VoiceAction } {
  const t = normalize(text);
  const category = findCategory(t, context);

  // On an empty case, a financial narrative may contain negation such as
  // “fees nahi hai”; treat it as a promise report, not a response to a yes/no question.
  if (!context.claims.length && !has(t, ['fraud', 'scam', 'fraudulent', 'फ्रॉड', 'धोखा', 'which bank', 'कौन सा बैंक', 'kaunsa bank', 'approve', 'approval', 'eligibility', 'legally valid', 'valid agreement', 'कानूनी रूप से वैध']) && has(t, ['agent', 'bank wale', 'loan', 'लोन', 'agent ne', 'mujhe kaha', 'mujhe bataya', 'bola', 'bataya tha', 'told me', 'promised']))
    return { intent: 'promise', action: { type: 'start_promise_capture' } };

  if (!t || has(t, ['stop', 'रुको', 'रुकिए', 'band karo', 'बस करो', 'bas karo', 'enough']))
    return { intent: 'stop', action: { type: 'stop_listening' } };
  if (has(t, ['pause', 'थोड़ा रुको', 'thoda ruko', 'wait', 'hold on']))
    return { intent: 'pause', action: { type: 'pause_guidance' } };
  if (has(t, ['repeat', 'again', 'फिर से', 'दोबारा', 'phir se', 'dobara']))
    return { intent: 'repeat', action: { type: 'repeat_last_response' } };
  if (has(t, ['clarify', 'कृपया समझाएं', 'समझ नहीं आया', 'samajh nahi', 'what do you mean', 'मतलब', 'what should i ask', 'what to ask', 'ask the agent', 'agent se kya poochu', 'agent se kya puchu', 'kya sawal poochu', 'kya sawal puchu']))
    return { intent: 'clarify', action: { type: 'ask_clarification' } };
  if (has(t, ['revision', 'revised', 'new version', 'new agreement', 'new paper', 'previous agreement', 'previous document', 'pehle wala', 'purana agreement', 'बदला हुआ', 'नया agreement', 'naya agreement', 'naya paper', 'naya kagaz', 'changes']))
    return { intent: 'revision', action: { type: 'review_revision' } };
  if (has(t, ['bas itna hi', 'बस इतना ही', 'thats all', 'that is all', 'nothing else', 'aur kuch nahi', 'और कुछ नहीं', 'no more', 'done']))
    return { intent: 'finish_report', action: { type: 'request_confirmation' } };
  if (has(t, ['teach back', 'my understanding', 'समझाकर बताऊं', 'apne shabdon', 'अपने शब्दों', 'explain in my words']))
    return { intent: 'teach_back', action: { type: 'start_teach_back' } };
  if (has(t, ['camera', 'कैमरा', 'फोटो लेना', 'photo lena', 'take a photo', 'physical agreement', 'paper copy', 'paper hai', 'कागज', 'काग़ज़']))
    return { intent: 'choose_camera', action: { type: 'offer_camera_choice' } };
  if (has(t, ['upload', 'choose file', 'select file', 'अपलोड', 'फ़ाइल चुन', 'file chuno', 'pdf']))
    return { intent: 'choose_upload', action: { type: 'offer_upload_choice' } };
  if (has(t, ['explain', 'समझाओ', 'समझाइए', 'samjhao', 'samjhaiye', 'what did you find', 'what does it say']))
    return { intent: 'explain', action: { type: 'explain_current_case' } };
  if (has(t, ['selected', 'this finding', 'चुना हुआ', 'यह वाला', 'ye wala', 'selected term']))
    return { intent: 'navigate_selected', action: { type: 'navigate_selected_finding' } };
  if (has(t, ['correct', 'correction', 'change', 'edit', 'सुधार', 'बदलना', 'badlo', 'theek karo', 'गलत']))
    return { intent: 'correction', action: { type: 'edit_claim', category } };
  if (category && has(t, ['find', 'show', 'evidence', 'page', 'दिखाओ', 'खोजो', 'dikhao', 'panna', 'पन्ना']))
    return { intent: 'navigate_term', action: { type: 'navigate_term', category } };
  if (has(t, ['yes', 'yeah', 'haan', 'han', 'जी', 'हाँ', 'ठीक है', 'theek hai', 'confirm', 'सहमत']))
    return { intent: 'affirm', action: { type: 'request_confirmation' } };
  if (has(t, ['no', 'nahi', 'nahin', 'नहीं', 'मत', 'गलत है']))
    return { intent: 'deny', action: { type: 'decline_confirmation' } };
  if (has(t, ['promise', 'promised', 'told me', 'वादा', 'कहा था', 'bola tha', 'bataya tha', 'बताया']))
    return { intent: 'promise', action: { type: 'start_promise_capture' } };

  // A citizen may add one term per turn without repeating “the agent promised”.
  // Keep this within financial language; unsupported questions are handled below.
  const financialTerm = has(t, [
    'loan', 'लोन', 'कर्ज', 'amount', 'राशि', 'rupees', 'रुपये', 'lakh', 'लाख', 'crore', 'करोड़',
    'fee', 'fees', 'फीस', 'शुल्क', 'insurance', 'बीमा', 'interest', 'ब्याज', 'emi', 'किस्त',
    'optional', 'mandatory', 'free', 'zero', 'नहीं देना', 'नहीं लगेगी', 'deni padegi',
  ]);
  if (financialTerm && /\d|zero|free|optional|mandatory|\b(?:ek|do|teen|chaar|char|paanch|saat|aath|das|one|two|three|five|ten)\b|nahi|nahin|\bno\b|नहीं|मुफ्त|शून्य/i.test(t))
    return { intent: 'promise', action: { type: 'start_promise_capture' } };

  if (has(t, ['which bank', 'कौन सा बैंक', 'approve my loan', 'loan approve', 'eligibility', 'fraud', 'फ्रॉड', 'scam', 'धोखा', 'legally valid', 'valid agreement', 'कानूनी रूप से वैध']))
    return { intent: 'unsupported', action: { type: 'no_action' } };

  // A known term alone is a navigation request only when comparison evidence exists.
  if (category && context.findings.length)
    return { intent: 'navigate_term', action: { type: 'navigate_term', category } };
  return { intent: 'unknown', action: { type: 'ask_clarification' } };
}

function termName(category: string): string {
  return LABELS[category] ?? category.replace(/_/g, ' ');
}

function groundedResponse(intent: VoiceIntent, action: VoiceAction, stage: VoiceStage, context: VoiceGuideContext): string {
  switch (intent) {
    case 'stop': return context.listening ? 'Okay. You can stop here.' : 'Okay. I’ll pause voice guidance.';
    case 'pause': return 'Okay. Take your time; say “continue” when you’re ready.';
    case 'repeat': return 'I can repeat the current case summary. Ask me to explain a term or show its evidence.';
    case 'clarify': return stage === 'promise_review'
      ? 'Please tell me which reported value or term you want clarified.'
      : 'Please name the term or finding you want me to clarify.';
    case 'promise': return 'Tell me what you were told. I’ll show the values I can identify for you to review.';
    case 'finish_report': return context.claims.length
      ? 'I’ll summarize the promises currently listed so you can review and confirm them.'
      : 'I do not have a reported promise to confirm yet. Tell me what the lender or agent said.';
    case 'affirm': return context.promisesConfirmed
      ? 'Your reported promises are already marked confirmed.'
      : 'I heard yes. Review the listed values and use the confirmation control when they are correct.';
    case 'deny': return 'I heard no. The case remains unchanged; tell me what is incorrect or needs changing.';
    case 'correction': return (action as Extract<VoiceAction, { type: 'edit_claim' }>).category
      ? `You can correct the ${(action as Extract<VoiceAction, { type: 'edit_claim' }>).category} value. The case will change only after you review and save it.`
      : 'Which reported term should be corrected?';
    case 'choose_camera': return 'You chose the camera option. The app can offer its available document capture controls; no camera permission has been granted.';
    case 'choose_upload': return 'Choose the agreement file to upload when you’re ready.';
    case 'explain': {
      if (!context.findings.length) return context.claims.length
        ? 'I have your reported promises. Upload the written agreement and compare it to see document findings.'
        : 'Start by telling me what you were promised.';
      const summary = context.findings.map((f) => `${termName(f.category)}: ${f.explanation}`).join(' ');
      return summary;
    }
    case 'navigate_selected': return context.selectedFinding
      ? 'I’ll show the currently selected finding and its cited page.'
      : 'There is no selected finding yet. Name a term, such as the loan amount or interest rate.';
    case 'navigate_term': {
      const category = (action as Extract<VoiceAction, { type: 'navigate_term' }>).category;
      const finding = context.findings.find((item) => item.category === category);
      return finding
        ? `${termName(finding.category)}: ${finding.explanation}${finding.evidence ? ` Evidence is on page ${finding.evidence.page}: “${finding.evidence.text}”` : ' No cited page is available for this finding.'}`
        : category ? `I don’t have a comparison finding for ${termName(category)} yet.` : 'Which term should I find?';
    }
    case 'teach_back': return context.question
      ? `In your own words, answer this question: ${context.question}`
      : 'The understanding check has not started. Start it from the comparison section when you’re ready.';
    case 'revision': return context.revision.length
      ? context.revision.map((change) => `${termName(change.key)}: ${change.explanation}`).join(' ')
      : 'There are no revision changes in the current case.';
    case 'unsupported': return 'I can explain the terms found in your document, but I cannot predict loan approval or decide whether someone acted fraudulently or whether an agreement is legally valid. I can show the evidence and help you prepare a clarification question.';
    case 'unknown': return 'I’m not sure what you mean. You can tell me a promise, correct a value, ask about a term, or say stop.';
  }
}

/** Classify a supported Hindi, Hinglish, or English request and compose a case-grounded reply. */
export function guideVoice(text: string, context: VoiceGuideContext): VoiceGuideResult {
  const stage = deriveVoiceStage(context);
  const { intent, action } = classify(text, context);
  return { stage, intent, action, response: groundedResponse(intent, action, stage, context) };
}
