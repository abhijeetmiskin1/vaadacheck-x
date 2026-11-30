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

import { classifySemanticFallback, simplifyContextResponse, type ConversationTurn } from './conversationIntelligence.ts';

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
  promptedCategory?: string;
  pendingConfirmation?: boolean;
  recentTurns?: readonly ConversationTurn[];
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
  | 'promise_summary'
  | 'compare'
  | 'finish_report'
  | 'affirm'
  | 'deny'
  | 'correction'
  | 'agreement_help'
  | 'greeting'
  | 'thanks'
  | 'capabilities'
  | 'next_step'
  | 'what_to_report'
  | 'unclear_request'
  | 'choose_camera'
  | 'choose_upload'
  | 'explain'
  | 'navigate_selected'
  | 'navigate_term'
  | 'teach_back'
  | 'teach_back_answer'
  | 'revision'
  | 'costs'
  | 'scenario'
  | 'cost_calculation'
  | 'repayment_evidence'
  | 'unresolved_promises'
  | 'lifecycle'
  | 'supporting_document'
  | 'clarify'
  | 'repeat'
  | 'stop'
  | 'pause'
  | 'unsupported'
  | 'unknown';

export type CostTopic = 'net_disbursement' | 'repayment' | 'apr' | 'charges';
export type RepaymentEvidenceTopic = 'history' | 'difference' | 'needed' | 'clarification';

export type VoiceAction =
  | { type: 'start_promise_capture'; transcript: string; finishAfter?: boolean }
  | { type: 'review_promises'; category?: string }
  | { type: 'compare_promises'; category?: string }
  | { type: 'request_confirmation'; paperFollowup?: true }
  | { type: 'decline_confirmation' }
  | { type: 'edit_claim'; category?: string; transcript?: string }
  | { type: 'offer_camera_choice' }
  | { type: 'offer_upload_choice' }
  | { type: 'explain_current_case'; category?: string; useSelected?: boolean }
  | { type: 'navigate_selected_finding' }
  | { type: 'navigate_term'; category?: string }
  | { type: 'start_teach_back' }
  | { type: 'answer_teach_back' }
  | { type: 'review_revision'; previousOnly?: true; category?: string }
  | { type: 'review_costs'; topic?: CostTopic }
  | { type: 'open_cost_scenario' }
  | { type: 'review_cost_calculation' }
  | { type: 'review_repayment_evidence'; topic: RepaymentEvidenceTopic }
  | { type: 'review_unresolved_promises' }
  | { type: 'review_document_lifecycle' }
  | { type: 'offer_supporting_document' }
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
  promptedCategory?: string;
};

const LABELS: Record<string, string> = {
  principal: 'loan amount',
  processing_fee: 'processing fee',
  insurance: 'insurance',
  interest_rate: 'interest rate',
  reported_promise: 'reported promise',
};
const INTAKE_TERMS = ['principal', 'interest_rate', 'processing_fee', 'insurance'];

/** Infer the next useful stage from the case snapshot, without issuing any command. */
export function deriveVoiceStage(context: VoiceGuideContext): VoiceStage {
  if (context.busy) return 'busy';
  if (context.revision.length && context.document) return 'revision_review';
  if (context.question) return 'teach_back';
  if (context.findings.length) return 'comparison_results';
  if (!context.claims.length) return 'idle';
  if (!context.promisesConfirmed) return context.pendingConfirmation ? 'promise_confirmation' : 'promise_review';
  if (!context.document) return 'document_upload';
  return 'ready_to_compare';
}

function normalize(text: string): string {
  return text.toLocaleLowerCase('hi-IN').normalize('NFKC').replace(/[’']/g, '').replace(/[^\p{L}\p{M}\p{N}%]+/gu, ' ').trim();
}

function has(text: string, alternatives: readonly string[]): boolean {
  return alternatives.some((part) => (` ${text} `).includes(` ${normalize(part)} `));
}

const TERM_ALIASES: Record<string, readonly string[]> = {
  principal: ['principal', 'loan amount', 'amount', 'loan ki rakam', 'मूल राशि', 'कर्ज की रकम', 'लोन की रकम', 'ऋण', 'कर्ज़', 'कर्ज'],
  processing_fee: ['processing fee', 'processing charge', 'processing charges', 'प्रोसेसिंग फीस', 'प्रोसेसिंग फी', 'प्रोसेसिंग शुल्क'],
  administration_fee: ['administration fee', 'administration charge', 'administration charges', 'admin fee', 'प्रशासन शुल्क', 'प्रशासनिक शुल्क'],
  insurance: ['insurance', 'बीमा'],
  interest_rate: ['interest rate', 'interest', 'ब्याज दर', 'ब्याज'],
};
const FINISH = /(?:[,;.!?]?[\s]+(?:aur |and |और )?|^)(?:bas itna hi|बस इतना ही|that[’']?s all|that is all|nothing else|aur kuch nahi|और कुछ नहीं|no more|done)(?:[,।.!?\s]+(?:ab summary batao|अब सारांश बताओ|summari[sz]e my promises))?[.!?।\s]*$/iu;
const AFFIRM = /^(?:yes|yeah|yep|haan|han|हाँ|हां|जी हाँ|जी हां|जी)(?: (?:ji|जी|bilkul|बिल्कुल|that is right|thats right|that is correct|thats correct|correct|sahi hai|सही है|theek hai|ठीक है)){0,3}$|^(?:bilkul sahi hai|बिल्कुल सही है|sahi hai|सही है|theek hai|ठीक है|correct|confirm|i confirm|i confirm these promises|these are correct)$/u;
const DENY = /^(?:no|nahi|nahin|नहीं|no thats wrong|nahi galat hai|नहीं गलत है|do not confirm|dont confirm|मत करना|पुष्टि मत करो)$/u;
const NUMERIC_VALUE = /\p{N}|\b(?:zero|ek|dedh|derh|dhai|do|teen|char|chaar|paanch|panch|chhe|saat|aath|nau|das|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|sau|thousand|hazaar|hazar|lakh|lac|crore|saade|sade|sava|sawa|paune|baarah|barah)\b|शून्य|हज़ार|हजार|लाख|करोड़|(?:^|[^\p{L}\p{M}])(?:एक|दो|तीन|चार|पाँच|पांच|छह|सात|आठ|नौ|दस|ग्यारह|बारह|बीस|तीस|चालीस|पचास|साठ|सत्तर|अस्सी|नब्बे|सौ|साढ़े|डेढ़|ढाई|सवा|पौने)(?=$|[^\p{L}\p{M}])/iu;
const TERM_STATUS = /\b(?:free|optional|mandatory|required|compulsory|no|not|nahi|nahin|waive[ds]?|deduct(?:ed)?)\b|नहीं|मुफ्त|वैकल्पिक|अनिवार्य|ज़रूरी|जरूरी|माफ|कटेग[ाी]/iu;

function findCategories(text: string, context: VoiceGuideContext): string[] {
  const known = new Set([...context.claims.map(claim => claim.category), ...context.findings.map(finding => finding.category)]);
  const explicit = [...known].filter(category => has(text, TERM_ALIASES[category] ?? [category.replace(/_/g, ' ')]));
  if (explicit.length) return explicit;
  if (has(text, ['fee', 'fees', 'charge', 'फीस', 'शुल्क'])) return [...known].filter(category => /fee|charge/.test(category));
  if (known.has('principal') && has(text, ['loan', 'लोन', 'राशि'])) return ['principal'];
  return [];
}

function lifecycleOrCostAction(text: string, normalized: string): { intent: VoiceIntent; action: VoiceAction } | undefined {
  const t = normalized;
  const requestsSupportingDocument = has(t, [
    'supporting document', 'supporting file', 'financial disclosure', 'sanction letter',
    'disbursement receipt', 'payment receipt', 'repayment receipt', 'written clarification', 'सहायक दस्तावेज़', 'मंज़ूरी पत्र', 'भुगतान की रसीद',
    'पैसे मिलने की रसीद', 'लिखित स्पष्टीकरण',
  ]) && has(t, ['attach', 'add', 'upload', 'send', 'i have', 'mere paas', 'jodna', 'जोड़ो', 'जोड़ना', 'अपलोड', 'मेरे पास']);
  if (requestsSupportingDocument) {
    if (has(t, ['do not', 'dont', 'wont', 'will not', 'mat karo', 'mat jodo', 'मत', 'नहीं जोड़ना']))
      return { intent: 'clarify', action: { type: 'ask_clarification' } };
    return { intent: 'supporting_document', action: { type: 'offer_supporting_document' } };
  }
  if (has(t, ['what if', 'what happens if', 'hypothetical', 'scenario', 'maan lo', 'मान लो', 'मान लें', 'क्या होगा अगर', 'अगर']) &&
      has(t, ['cost', 'costs', 'loan', 'fee', 'fees', 'charge', 'charges', 'insurance', 'deducted', 'scenario', 'emi', 'repay', 'repayment', 'interest rate', 'tenure', 'term', 'बीमा', 'फीस', 'शुल्क', 'किस्त', 'कटौती', 'अवधि', 'ब्याज']))
    return { intent: 'scenario', action: { type: 'open_cost_scenario' } };

  const repayment = has(t, ['payment', 'payments', 'repayment', 'repayments', 'instalment', 'installment', 'emi', 'किस्त', 'क़िस्त', 'भुगतान', 'ईएमआई']);
  if (has(t, ['which promise is still unresolved', 'which promises are still unresolved', 'unresolved promises', 'which promise is open', 'कौन सा वादा अब भी बाकी है']))
    return { intent: 'unresolved_promises', action: { type: 'review_unresolved_promises' } };
  if (has(t, ['prepare my clarification', 'prepare a clarification', 'draft my clarification', 'स्पष्टीकरण लिखो', 'स्पष्टीकरण तैयार करो']))
    return { intent: 'repayment_evidence', action: { type: 'review_repayment_evidence', topic: 'clarification' } };
  if (has(t, ['what evidence do you need', 'what evidence is missing', 'which receipt is missing', 'क्या प्रमाण चाहिए', 'कौन सा सबूत चाहिए']) ||
      repayment && has(t, ['missing evidence', 'receipts are missing', 'which receipts']))
    return { intent: 'repayment_evidence', action: { type: 'review_repayment_evidence', topic: 'needed' } };
  if (repayment && has(t, ['why', 'was', 'receipt', 'recorded', 'actual', 'observation', 'kyun', 'क्यों']) &&
      has(t, ['different', 'difference', 'higher', 'lower', 'does not match', 'did not match', 'alag', 'अलग', 'अंतर', 'ज़्यादा', 'कम']))
    return { intent: 'repayment_evidence', action: { type: 'review_repayment_evidence', topic: 'difference' } };
  if (has(t, ['repayment history', 'repayment evidence', 'payment history', 'payment evidence', 'repayment records', 'payment records', 'भुगतान का इतिहास', 'किस्तों का रिकॉर्ड']))
    return { intent: 'repayment_evidence', action: { type: 'review_repayment_evidence', topic: 'history' } };
  if (has(t, ['show me the calculation', 'show the calculation', 'calculation details', 'how did you calculate', 'गणना दिखाओ', 'हिसाब दिखाओ']))
    return { intent: 'cost_calculation', action: { type: 'review_cost_calculation' } };
  if (has(t, [
    'documents and timeline', 'timeline', 'document history', 'document versions', 'supporting documents',
    'case history', 'case timeline', 'what happened when', 'kab kya hua', 'document ki history',
    'दस्तावेज़ों का इतिहास', 'समयरेखा', 'कब क्या हुआ',
  ])) return { intent: 'lifecycle', action: { type: 'review_document_lifecycle' } };

  const explicitQuestion = text.includes('?') || has(t, [
    'what', 'how', 'show', 'tell', 'explain', 'calculate', 'check', 'see',
    'batao', 'dikhao', 'samjhao', 'kitna', 'kitni', 'kya', 'दिखाओ', 'बताओ', 'समझाओ', 'क्या', 'कितना', 'कितनी',
  ]);
  if (has(t, [
    'actual kitna milega', 'asli rakam kitni milegi', 'वास्तव में कितना मिलेगा',
    'how much will i actually receive', 'how much money will i actually receive', 'how much will i receive', 'how much money should i receive', 'how much should i receive', 'net amount will i receive',
    'how much money will i receive',
    'haath mein kitna', 'haath me kitna', 'khate mein kitna', 'हाथ में कितना', 'खाते में कितना',
  ]) || (explicitQuestion || t === 'net disbursement') && has(t, ['net disbursement', 'net payout', 'net proceeds', 'कटौती के बाद']))
    return { intent: 'costs', action: { type: 'review_costs', topic: 'net_disbursement' } };
  if ((explicitQuestion || t === 'apr') && has(t, ['apr', 'annual percentage rate', 'वार्षिक प्रतिशत दर', 'एपीआर']))
    return { intent: 'costs', action: { type: 'review_costs', topic: 'apr' } };
  if ((explicitQuestion || t === 'total repayment') && has(t, [
    'total repayment', 'total repay', 'repay in total', 'how much will i repay', 'how much do i repay', 'how much should i repay', 'pay back', 'total interest', 'monthly payment', 'emi',
    'total kitna dena', 'kitna wapas', 'कुल कितना चुकाना', 'कुल भुगतान', 'कितना वापस', 'मासिक किस्त', 'ईएमआई',
  ])) return { intent: 'costs', action: { type: 'review_costs', topic: 'repayment' } };
  if (has(t, [
    'charges breakdown', 'charge breakdown', 'fee breakdown', 'fees and charges', 'itemized charges',
    'which charges', 'which fees', 'what are the charges', 'what are the fees', 'which deductions',
    'charges ka breakdown', 'kaun se charges', 'kaun se deductions', 'कौन से शुल्क', 'कौन सी कटौतियाँ',
  ])) return { intent: 'costs', action: { type: 'review_costs', topic: 'charges' } };
  if (has(t, ['costs and consequences', 'cost breakdown', 'loan costs', 'how much does this loan cost', 'loan ki lagat', 'लोन की लागत', 'कर्ज़ की लागत']))
    return { intent: 'costs', action: { type: 'review_costs' } };
  return undefined;
}

function classify(text: string, context: VoiceGuideContext): { intent: VoiceIntent; action: VoiceAction } {
  const t = normalize(text);
  const categories = findCategories(t, context);
  const category = categories.length === 1 ? categories[0] : undefined;
  const replacement = /^(.*\S) (?:nahi|nahin|not|नहीं) (?!including |counting |only |refundable |upfront |sirf )(\S.*)$/u.exec(t);
  const amountCorrection = !context.question && category && category !== 'insurance' && replacement &&
    NUMERIC_VALUE.test(replacement[1]) && NUMERIC_VALUE.test(replacement[2]);
  const correction = amountCorrection || has(t, ['correction', 'correct the', 'edit', 'i got it wrong', 'गलत', 'galat', 'सुधार', 'बदलना', 'badlo', 'theek karo']) ||
    /^(?:no|nahi|nahin|नहीं) .* (?:nahi|nahin|नहीं|instead|rather|actually)/u.test(t);
  const evidenceNoun=has(t,['proof','evidence','clause','page','panna','पन्ना','सबूत']);
  const asksEvidence=has(t,['find','show','दिखाओ','खोजो','dikhao','dikha do'])||evidenceNoun&&(!context.question||text.includes('?'));
  const revise = has(t, ['revision', 'revised', 'new version', 'new agreement', 'new paper', 'previous agreement', 'previous document', 'pehle wala', 'purana agreement', 'बदला हुआ', 'नया agreement', 'naya agreement', 'naya paper', 'naya kagaz', 'changes', 'ab kya badla', 'क्या बदला'])||has(t,['agreement','document'])&&has(t,['was updated','has been changed','was replaced','being revised']);
  const unsupported = has(t, [
    'which bank', 'कौन सा बैंक', 'approve my loan', 'loan approve', 'loan approval', 'eligibility',
    'fraud', 'फ्रॉड', 'scam', 'धोखा', 'legally valid', 'valid agreement', 'कानूनी रूप से वैध',
  ]);

  if (!t || has(t, ['stop', 'रुकिए', 'band karo', 'बंद करो', 'बस करो', 'bas karo', 'enough']) && !has(t, ['do not stop', 'dont stop', 'stop mat', 'मत रोको']))
    return { intent: 'stop', action: { type: 'stop_listening' } };
  if (unsupported) return { intent: 'unsupported', action: { type: 'no_action' } };
  if (/^(?:please )?(?:explain again|say that again|repeat that|can you repeat(?: that)?)(?: please)?$/u.test(t) ||
      has(t, ['repeat', 'say again', 'फिर से', 'दोबारा', 'phir se', 'dobara']))
    return { intent: 'repeat', action: { type: 'repeat_last_response' } };
  if ((!context.question || context.pendingConfirmation) && DENY.test(t)) return { intent: 'deny', action: { type: 'decline_confirmation' } };
  if (correction && context.claims.length && !asksEvidence) {
    const replacementWords=t.replace(/\b(?:ek|one) (?:minute|second|moment)\b|एक (?:मिनट|सेकंड)/gu,'');
    const correctedValue = NUMERIC_VALUE.test(replacementWords) || has(replacementWords,
      ['free', 'optional', 'mandatory', 'required', 'compulsory', 'वैकल्पिक', 'अनिवार्य']);
    return { intent: 'correction', action: { type: 'edit_claim', category, transcript: category && correctedValue ? text : undefined } };
  }
  if (has(t, ['pause', 'थोड़ा रुको', 'thoda ruko', 'wait', 'hold on', 'ek minute', 'रुको']))
    return { intent: 'pause', action: { type: 'pause_guidance' } };
  const paperTurn=text.match(/^([^.!?।,]+)[.!।,]\s*(.+)$/u);
  if (context.pendingConfirmation && paperTurn && AFFIRM.test(normalize(paperTurn[1])) &&
      /^(?:mere paas (?:agreement paper mein|paper agreement|kagaz par agreement) hai|i have (?:a paper agreement|a paper copy|the agreement on paper)|मेरे पास (?:कागज़ का समझौता|समझौता कागज़ पर) है)$/u.test(normalize(paperTurn[2]))) {
    return { intent: 'affirm', action: { type: 'request_confirmation', paperFollowup: true } };
  }
  if (asksEvidence && evidenceNoun && category && context.findings.some(item => item.category === category && item.evidence))
    return { intent: 'navigate_term', action: { type: 'navigate_term', category } };
  const detailAction = lifecycleOrCostAction(text, t);
  if (detailAction) return detailAction;
  if (/^(?:(?:hello|hi|hey|namaste) (?:there )?)?(?:(?:can|could|would) you (?:please )?help me|i need (?:some )?help|help me)(?: please)?$/u.test(t))
    return { intent: 'agreement_help', action: { type: 'no_action' } };
  if (/^(?:hello(?: there)?|hi(?: there)?|hey(?: there)?|good morning|good afternoon|good evening|namaste|नमस्ते|नमस्कार)$/u.test(t))
    return { intent: 'greeting', action: { type: 'no_action' } };
  if (/^(?:thank you(?: very much| so much| for your help)?|thanks(?: a lot| so much| very much| for your help)?|many thanks|appreciate it|shukriya|dhanyavaad|धन्यवाद|शुक्रिया)$/u.test(t))
    return { intent: 'thanks', action: { type: 'no_action' } };
  if (/^(?:what can you do(?: for me)?|how can you help(?: me)?|what does this app do|how does this work)$/u.test(t))
    return { intent: 'capabilities', action: { type: 'no_action' } };
  if (/^(?:what should i do(?: now| next)?|what do i do(?: now| next)?|where (?:do|should) i start|how (?:do|should) i start|what next|now what|ab kya karu|ab kya karna hai|अब क्या करूँ)$/u.test(t))
    return { intent: 'next_step', action: { type: 'no_action' } };
  if (/^(?:what (?:should|do) i (?:tell|share with) you|what information (?:do you need|should i (?:tell|give) you)|what do you need(?: from me)?|what should i say|kya batana hai|क्या बताना है)$/u.test(t))
    return { intent: 'what_to_report', action: { type: 'no_action' } };
  if (/^(?:i (?:dont|do not) understand(?: this| that)?|i (?:didnt|did not) understand(?: this| that)?|im confused|i am confused|can you simplify(?: that)?|samajh nahi aaya|समझ नहीं आया)$/u.test(t))
    return { intent: 'unclear_request', action: { type: 'no_action' } };
  if (has(t, ['clarify', 'कृपया समझाएं', 'समझ नहीं आया', 'samajh nahi', 'what do you mean', 'मतलब', 'what should i ask', 'what to ask', 'ask the agent', 'agent se kya poochu', 'agent se kya puchu', 'agent se kya pooch', 'agent se kya poochna chahiye', 'एजेंट से क्या पूछना चाहिए', 'kya sawal poochu', 'kya sawal puchu', 'kya bolna chahiye']))
    return { intent: 'clarify', action: { type: 'ask_clarification' } };
  if (!context.question && has(t, ['pehle kitna tha', 'पहले कितना था', 'what was it before', 'previous amount'])) {
    const selected=context.findings.find(finding=>finding.finding_id===context.selectedFinding);
    const exactSelection=selected&&(!categories.length||categories.includes(selected.category))?selected.category:undefined;
    return { intent: 'revision', action: { type: 'review_revision', previousOnly: true, category: category||exactSelection } };
  }
  if (revise) return { intent: 'revision', action: { type: 'review_revision' } };
  if (has(t, ['teach back', 'my understanding', 'समझाकर बताऊं', 'apne shabdon', 'अपने शब्दों', 'explain in my words']))
    return { intent: 'teach_back', action: { type: 'start_teach_back' } };
  const declinesMedia=has(t, ['do not open','dont open','do not upload','dont upload','do not use','dont use','wont use','will not use','mat kholo','mat kholna','upload mat','मत खोलो','मत खोलना','नहीं खोलना']);
  if (!declinesMedia&&(has(t, ['camera', 'कैमरा', 'फोटो लेना', 'photo lena', 'take a photo', 'physical agreement', 'paper copy', 'paper hai', 'कागज', 'काग़ज़']) ||
      has(t, ['photo', 'फोटो', 'picture']) && has(t, ['bhej', 'send', 'le leta', 'लेता', 'भेज', 'agreement', 'document'])))
    return { intent: 'choose_camera', action: { type: 'offer_camera_choice' } };
  if (!declinesMedia&&(has(t, ['upload', 'choose file', 'select file', 'अपलोड', 'फ़ाइल चुन', 'file chuno']) ||
      has(t, ['pdf']) && has(t, ['add', 'send', 'bhej', 'mere paas', 'i have'])))
    return { intent: 'choose_upload', action: { type: 'offer_upload_choice' } };
  const comparisonCue = has(t, [
    'compare', 'comparison', 'mismatch', 'mismatches', 'contradict', 'contradicts', 'contradiction', 'contradictions',
    'discrepancy', 'discrepancies', 'conflict', 'conflicts', 'differ', 'differs', 'difference', 'differences',
    'match', 'matches', 'matching', 'versus', 'vs', 'against', 'tulna', 'fark', 'antar', 'alag',
    'तुलना', 'अंतर', 'फर्क', 'विरोध', 'अलग',
  ]);
  const issueRiskCue = has(t, [
    'issue', 'issues', 'problem', 'problems', 'wrong', 'risk', 'risks', 'concern', 'concerns',
    'careful', 'watch out', 'hidden', 'red flag', 'red flags', 'catch', 'surprise', 'surprises',
    'result', 'results', 'finding', 'findings', 'anything bad', 'anything off', 'look okay', 'looks okay',
    'dikkat', 'samasya', 'gadbad', 'khatra', 'समस्या', 'दिक्कत', 'गड़बड़', 'खतरा', 'ध्यान',
  ]) || (has(t, ['is this', 'does this', 'does it']) && has(t, ['what my agent promised', 'what the agent promised', 'what was promised', 'what i was promised']));
  const writtenSourceCue = has(t, [
    'agreement', 'document', 'written', 'paper', 'papers', 'contract', 'pdf', 'clause', 'page', 'file',
    'दस्तावेज़', 'समझौता', 'लिखित', 'कागज', 'काग़ज़', 'पन्ना',
  ]);
  const promiseSourceCue = has(t, [
    'promise', 'promises', 'promised', 'reported', 'commitment', 'commitments', 'committed', 'verbal', 'spoken',
    'agent', 'lender', 'told', 'said', 'vaada', 'vaade', 'wada', 'wade',
    'वादा', 'वादे', 'एजेंट', 'बताया', 'बोला', 'कहा',
  ]);
  const recallQueryCue = text.includes('?') || has(t, [
    'what', 'which', 'tell', 'show', 'list', 'remind', 'recap', 'summary', 'summarize', 'summarise', 'review',
    'read back', 'are my', 'check', 'kya', 'kaun', 'batao', 'bataiye', 'dikhao', 'sunao', 'yaad',
    'क्या', 'कौन', 'बताओ', 'बताइए', 'दिखाओ', 'सारांश', 'याद',
  ]);
  const declarativeNewValue = !text.includes('?') && (NUMERIC_VALUE.test(t) || TERM_STATUS.test(t)) && !has(t, [
    'remind', 'recap', 'summary', 'summarize', 'summarise', 'list', 'review', 'show', 'tell me what', 'what did', 'are my', 'which',
  ]);
  const explicitCategory = Object.keys(TERM_ALIASES).find(key => has(t, TERM_ALIASES[key]));

  if (!context.question && (comparisonCue || issueRiskCue) && (promiseSourceCue || writtenSourceCue || category || explicitCategory || context.claims.length || context.document)) {
    return { intent: 'compare', action: { type: 'compare_promises', category: category ?? explicitCategory } };
  }
  if (requestedReplyLanguage(text)||has(t, ['explain', 'समझाओ', 'समझाइए', 'samjhao', 'samjhaiye', 'what did you find', 'what does it say', 'why does it matter', 'important kyun', 'short mein batao', 'seedha batao'])) {
    if (categories.length>1) return { intent:'clarify',action:{type:'ask_clarification'} };
    return { intent: 'explain', action: { type: 'explain_current_case', category, useSelected: has(t, ['this', 'it', 'ye', 'yeh', 'iska', 'इसका', 'इसे']) } };
  }
  if (asksEvidence && context.findings.length) {
    if (category) return { intent: 'navigate_term', action: { type: 'navigate_term', category } };
    if (!categories.length && context.selectedFinding && has(t, ['this', 'its', 'this finding', 'iska', 'is ka', 'ye', 'yeh', 'इसका', 'इसकी']))
      return { intent: 'navigate_selected', action: { type: 'navigate_selected_finding' } };
    return { intent: 'clarify', action: { type: 'ask_clarification' } };
  }
  if (!context.question && has(t, ['ye fee kya hai', 'yeh fee kya hai', 'what is this fee', 'यह शुल्क क्या है'])) {
    const selectedFee=context.findings.find(finding=>finding.finding_id===context.selectedFinding&&/fee|charge/.test(finding.category));
    if (selectedFee || category) return { intent: 'explain', action: { type: 'explain_current_case', category: selectedFee?.category||category, useSelected: false } };
    return { intent: 'clarify', action: { type: 'ask_clarification' } };
  }
  if (has(t, ['selected', 'this finding', 'चुना हुआ', 'यह वाला', 'ye wala', 'selected term']))
    return { intent: 'navigate_selected', action: { type: 'navigate_selected_finding' } };
  const agreementHelp = /^(?:(?:hello|hi|hey|namaste)(?: there)? )?(?:(?:i (?:need|want|would like) (?:(?:some |a )?help (?:with|checking|reviewing|understanding)|to (?:check|review|verify|understand))|(?:can|could|would) you (?:please )?help me (?:with|(?:to )?(?:check|review|understand))|(?:please )?(?:help me )?(?:check|review|understand)) (?:my |this |the |a )?(?:loan )?(?:agreement|document|contract|paper|papers|loan))(?: please)?$/u;
  if (agreementHelp.test(t) || /^(?:i have|ive got|i got|mere paas) (?:a |the |my |this )?(?:loan document|loan agreement|loan contract|loan paper)(?: to check| hai)?$/u.test(t))
    return { intent: 'agreement_help', action: { type: 'no_action' } };
  if (context.question && !context.pendingConfirmation)
    return { intent: 'teach_back_answer', action: { type: 'answer_teach_back' } };
  if (has(t, ['review my promises', 'review the promises', 'review promises', 'summarize my promises', 'show what i reported', 'promises dikhao']))
    return { intent: 'promise_summary', action: { type: 'review_promises' } };
  if (!writtenSourceCue && recallQueryCue && promiseSourceCue && !declarativeNewValue)
    return { intent: 'promise_summary', action: { type: 'review_promises', category: category ?? explicitCategory } };
  if (writtenSourceCue && recallQueryCue && !promiseSourceCue && !declarativeNewValue && !has(t, ['help', 'assist', 'walk', 'guide', 'madad', 'मदद']))
    return { intent: 'explain', action: { type: 'explain_current_case', category: category ?? explicitCategory, useSelected: false } };
  if (AFFIRM.test(t)) return { intent: 'affirm', action: { type: 'request_confirmation' } };

  const finishAfter = FINISH.test(text.trim());
  const report = finishAfter ? text.trim().replace(FINISH, '').trim() : text.trim();
  const reportWords = normalize(report);
  // Only add the missing term when the previous question established which field is being reported.
  if (context.promptedCategory === 'principal' && !context.claims.some(claim => claim.category === 'principal')) {
    const promisedPrincipal = /^(?:(?:he|she|they)|(?:the |my )?(?:agent|lender|bank)) (?:promised|told me) (?:me )?([\p{L}\p{N}₹][\p{L}\p{N}₹., ]*?)\s*[.!]?$/iu.exec(report);
    if (promisedPrincipal && /^(?:₹ ?[\d,.]+(?: (?:lakh|crore))?|(?:[\d,.]+|zero|one|two|three|four|five|six|seven|eight|nine|ten)(?: (?:hundred|thousand|lakh|crore))? rupees)$/iu.test(promisedPrincipal[1]))
      return { intent: 'promise', action: { type: 'start_promise_capture', transcript: `Loan amount is ${promisedPrincipal[1]}`, finishAfter } };
  }
  if (!context.claims.some(claim => claim.category === 'processing_fee') &&
      (context.promptedCategory === 'processing_fee' || context.claims.some(claim => claim.category === 'principal')) &&
      !report.includes('?') && /^(?:the )?processing(?: fee)? (?:is|was) free$/u.test(reportWords))
    return { intent: 'promise', action: { type: 'start_promise_capture', transcript: 'No processing fee', finishAfter } };
  const financialTerm = has(reportWords, [
    ...Object.values(TERM_ALIASES).flat(), 'loan', 'लोन', 'कर्ज', 'राशि', 'rupees', 'रुपये', 'lakh', 'लाख', 'crore', 'करोड़',
    'fee', 'fees', 'फीस', 'शुल्क', 'emi', 'किस्त',
  ]);
  const reporting = has(reportWords, ['promised', 'offered', 'sanctioned', 'approved', 'told me', 'agent ne', 'bank wale', 'mujhe kaha', 'mujhe bataya', 'bola', 'bataya tha', 'बताया', 'कहा था', 'वादा']);
  const hasValue = NUMERIC_VALUE.test(reportWords) || TERM_STATUS.test(reportWords);
  if (!report.includes('?') && (financialTerm && (hasValue || reporting) || reporting && hasValue))
    return { intent: 'promise', action: { type: 'start_promise_capture', transcript: report, finishAfter } };

  // An elliptical insurance answer is safe only immediately after a direct insurance question.
  if (context.promptedCategory === 'insurance' && /^(?:(?:haan|हाँ|yes) )?(?:optional|mandatory|required|compulsory|वैकल्पिक|ज़रूरी|जरूरी|अनिवार्य)(?: (?:hai|hoga|है|होगा|nahi|नहीं)){0,3}$/u.test(reportWords))
    return { intent: 'promise', action: { type: 'start_promise_capture', transcript: `Insurance ${report}`, finishAfter } };
  if (finishAfter && !reportWords) return { intent: 'finish_report', action: { type: 'request_confirmation' } };
  if (category && context.findings.length)
    return { intent: 'navigate_term', action: { type: 'navigate_term', category } };
  const semantic = classifySemanticFallback(t, context);
  if (semantic) return semantic;
  return { intent: 'unknown', action: { type: 'ask_clarification' } };
}

function termName(category: string): string {
  return LABELS[category] ?? category.replace(/_/g, ' ');
}

function describeClaimValue(claim: VoiceClaim): string {
  if (claim.value === null) return `${termName(claim.category)} needs review`;
  if (claim.category === 'insurance') {
    const map: Record<string, string> = {
      optional: 'insurance is optional',
      required: 'insurance is compulsory',
      not_required: 'insurance is not required',
      absent: 'insurance is not included',
    };
    return map[claim.value] ?? `insurance is ${claim.value}`;
  }
  if (claim.value === '0' && (!claim.unit || claim.unit === 'INR')) return `the ${termName(claim.category)} is zero rupees`;
  if (claim.unit === 'percent') return `the ${termName(claim.category)} is ${claim.value}%`;
  if (claim.unit === 'INR' || /^\d+(?:\.\d+)?$/.test(claim.value)) {
    const formatted = /^\d+$/.test(claim.value) ? `₹${new Intl.NumberFormat('en-IN').format(BigInt(claim.value))}` : claim.value;
    return `the ${termName(claim.category)} is ${formatted}`;
  }
  return `the ${termName(claim.category)} is ${claim.value}`;
}

function summarizeReportedPromises(context: VoiceGuideContext, requestedCategory?: string): string {
  const reported = context.claims.filter(c => c.selected !== false && c.category !== 'reported_promise');
  if (!reported.length) {
    return 'You haven’t reported any verbal promises yet. Tell me what your lender or agent promised, such as the loan amount, processing fee, or insurance.';
  }
  if (requestedCategory) {
    const matched = reported.find(c => c.category === requestedCategory);
    if (!matched) {
      return `You haven’t reported a promise for ${termName(requestedCategory)} yet. Tell me what your agent said about it if you’d like to add it.`;
    }
    const status = (context.promisesConfirmed || matched.confirmed) ? 'confirmed' : 'pending your confirmation';
    return `You reported that ${describeClaimValue(matched)} (${status}).`;
  }
  const items = reported.map(describeClaimValue);
  const joined = items.length === 1 ? items[0] : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
  if (context.promisesConfirmed) {
    const next = context.findings.length
      ? 'Ask me to compare them with the agreement or explain any term.'
      : context.document
        ? 'Your agreement is already uploaded — ask me to compare them whenever you’re ready.'
        : 'Add your written agreement to compare them.';
    return `You reported that ${joined}. These reported promises are confirmed. ${next}`;
  }
  return `You reported that ${joined}. These reported promises are still pending your confirmation — review them and say yes or tap confirm if they are right.`;
}

function groundedResponse(intent: VoiceIntent, action: VoiceAction, stage: VoiceStage, context: VoiceGuideContext): string {
  const nextStep = () => {
    if (stage === 'teach_back') return context.question;
    if (context.findings.length) return 'The comparison is ready. Ask me about a term, or choose a finding to see the agreement evidence.';
    if (context.claims.length && !context.promisesConfirmed) return 'Review the amounts and terms you reported, then confirm them when they’re right.';
    if (context.document && context.promisesConfirmed) return 'Tap “Compare promises with agreement” to check your reported terms against the document.';
    if (context.document) return 'Your agreement is ready. Tell me what your lender promised, starting with the loan amount.';
    if (context.promisesConfirmed) return 'Add your agreement with “Choose agreement file” or “Take agreement photos”.';
    return 'Tell me what your lender promised, or add your agreement to get started.';
  };
  switch (intent) {
    case 'stop': return context.listening ? 'Okay. You can stop here.' : 'Okay. I’ll pause voice guidance.';
    case 'pause': return 'Okay. Take your time; say “continue” when you’re ready.';
    case 'repeat': return 'I can repeat the current case summary. Ask me to explain a term or show its evidence.';
    case 'clarify': return stage === 'promise_review'
      ? 'Please tell me which reported value or term you want clarified.'
      : 'Please name the term or finding you want me to clarify.';
    case 'promise': return 'Tell me what you were told. I’ll show the values I can identify for you to review.';
    case 'promise_summary':
      return summarizeReportedPromises(context, (action as Extract<VoiceAction, { type: 'review_promises' }>).category);
    case 'compare': {
      const cat = (action as Extract<VoiceAction, { type: 'compare_promises' }>).category;
      if (context.findings.length) {
        const scoped = cat ? context.findings.filter(f => f.category === cat) : context.findings;
        if (scoped.length) return scoped.map(f => `${termName(f.category)}: ${f.explanation}`).join(' ');
        return `I don’t have a comparison finding for ${termName(cat!)} yet.`;
      }
      if (context.document && context.claims.length && context.promisesConfirmed)
        return 'I’ll compare your confirmed promises with your uploaded agreement now.';
      if (context.document && context.claims.length && !context.promisesConfirmed)
        return 'I have both your reported promises and the agreement. Confirm your reported promises first so I can compare them.';
      if (context.claims.length && !context.document)
        return 'I have your reported promises. Add the written agreement so I can compare them.';
      if (context.document && !context.claims.length)
        return 'Your agreement is uploaded. Tell me what your lender promised so I can compare it with the written terms.';
      return 'Tell me what your lender promised and add the written agreement so I can compare them.';
    }
    case 'finish_report': return context.claims.length
      ? summarizeReportedPromises(context)
      : 'I do not have a reported promise to confirm yet. Tell me what the lender or agent said.';
    case 'affirm': return context.promisesConfirmed
      ? 'Your reported promises are already marked confirmed.'
      : 'I heard yes. Review the listed values and use the confirmation control when they are correct.';
    case 'deny': return 'I heard no. The case remains unchanged; tell me what is incorrect or needs changing.';
    case 'correction': return (action as Extract<VoiceAction, { type: 'edit_claim' }>).category
      ? `You can correct the ${(action as Extract<VoiceAction, { type: 'edit_claim' }>).category} value. The case will change only after you review and save it.`
      : 'Which reported term should be corrected?';
    case 'greeting': return `Hello. ${nextStep()}`;
    case 'thanks': return context.claims.length && !context.document
      ? 'You’re welcome. We can check those promises against your written agreement whenever you’re ready.'
      : 'You’re welcome. I’m here if you’d like to check another term.';
    case 'capabilities': return 'I can compare what your lender promised with your loan agreement, point to the written evidence, and explain fees, insurance, and how much you may receive.';
    case 'next_step': return nextStep();
    case 'what_to_report': {
      const missing = INTAKE_TERMS
        .filter(category => !context.claims.some(claim => claim.category === category));
      if (!missing.length) return nextStep();
      const names = missing.map(category => category === 'insurance' ? 'whether insurance is compulsory' : `the ${termName(category)}`);
      const terms = names.length === 1 ? names[0] : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
      return `Tell me ${terms} as your lender described them. Start with ${names[0]}.`;
    }
    case 'unclear_request':
      return simplifyContextResponse(context, context.recentTurns);
    case 'agreement_help':
      if (!context.document) return context.claims.length
        ? 'Of course. I can help check your reported terms. Tap “Choose agreement file” for a PDF or “Take agreement photos” for paper.'
        : 'Of course. Tell me what your lender promised, or tap “Choose agreement file” for a PDF or “Take agreement photos” for paper.';
      if (context.findings.length) return 'I’ve compared this agreement with your reported promises. Which term would you like help with, such as the processing fee or insurance?';
      if (!context.claims.length) return 'Your agreement is ready. Tell me what your lender promised so I can compare it with the written terms.';
      return context.promisesConfirmed
        ? 'Your agreement is ready. Tap “Compare promises with agreement” to check the written terms.'
        : 'Your agreement is ready. Review and confirm your reported promises so I can compare them.';
    case 'choose_camera': return 'You chose the camera option. The app can offer its available document capture controls; no camera permission has been granted.';
    case 'choose_upload': return 'Choose the agreement file to upload when you’re ready.';
    case 'explain': {
      if (!context.findings.length) {
        if (context.document && context.claims.length && context.promisesConfirmed)
          return 'Your agreement and confirmed promises are both ready. Compare them to inspect the written term evidence.';
        if (context.document && context.claims.length)
          return 'Your agreement is uploaded. Confirm your reported promises so I can compare them and show the written term evidence.';
        if (context.document)
          return 'Your agreement is uploaded. Tell me what your lender promised so I can check the written terms against your report, or inspect the extracted document text below.';
        return context.claims.length
          ? 'I have your reported promises. Upload the written agreement and compare it to see document findings.'
          : 'Start by telling me what you were promised or upload your agreement.';
      }
      const cat = (action as Extract<VoiceAction, { type: 'explain_current_case' }>).category;
      const scoped = cat ? context.findings.filter(f => f.category === cat) : context.findings;
      const summary = (scoped.length ? scoped : context.findings).map((f) => `${termName(f.category)}: ${f.explanation}`).join(' ');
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
    case 'teach_back_answer': return '';
    case 'teach_back': return context.question
      ? `In your own words, answer this question: ${context.question}`
      : 'The understanding check has not started. Start it from the comparison section when you’re ready.';
    case 'revision': return context.revision.length
      ? context.revision.map((change) => `${termName(change.key)}: ${change.explanation}`).join(' ')
      : 'There are no revision changes in the current case.';
    case 'costs': return 'I’ll check the available cost evidence for this case.';
    case 'scenario': return 'Choose the assumptions you want to test in Costs and consequences.';
    case 'cost_calculation': return 'I’ll show the repayment calculation.';
    case 'repayment_evidence': return 'I’ll check the repayment evidence in this case.';
    case 'unresolved_promises': return 'I’ll check which reported promises still need clarification.';
    case 'lifecycle': return 'I’ll check the documents and timeline for this case.';
    case 'supporting_document': return 'Choose the source, relationship and file in Documents and timeline.';
    case 'unsupported': return 'I can explain the terms found in your document, but I cannot predict loan approval or decide whether someone acted fraudulently or whether an agreement is legally valid. I can show the evidence and help you prepare a clarification question.';
    case 'unknown': return context.findings.length
      ? 'Which term are you asking about? Name one from the comparison so I can show the right evidence.'
      : context.document && context.claims.length
        ? 'Are you asking about the promises you reported, a written term in your uploaded agreement, or a comparison between the two?'
        : context.document
          ? 'Your agreement is uploaded. Would you like to report what your lender promised, or check a written term in the agreement?'
          : 'Are you trying to check a loan agreement or report a promise? You can add the agreement, or tell me the term you want to check.';
  }
}

/** An explicit language request changes presentation only. */
export function requestedReplyLanguage(text:string): 'hi'|'en'|undefined {
  const t=normalize(text);
  if(has(t,['in hindi','hindi mein','hindi me','हिंदी में','हिन्दी में']))return 'hi';
  if(has(t,['in english','english mein','english me','अंग्रेजी में','अंग्रेज़ी में']))return 'en';
  return undefined;
}

/** Classify a supported Hindi, Hinglish, or English request and compose a case-grounded reply. */
export function guideVoice(text: string, context: VoiceGuideContext): VoiceGuideResult {
  const stage = deriveVoiceStage(context);
  const { intent, action } = classify(text, context);
  const firstMissing = INTAKE_TERMS
    .find(category => !context.claims.some(claim => claim.category === category));
  const promptedCategory = intent === 'what_to_report' ? firstMissing
    : ['greeting', 'thanks', 'repeat', 'capabilities', 'unclear_request'].includes(intent) ? context.promptedCategory : undefined;
  return { stage, intent, action, response: groundedResponse(intent, action, stage, context), promptedCategory };
}
