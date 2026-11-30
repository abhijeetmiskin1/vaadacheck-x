/**
 * Bounded hybrid conversational intelligence layer.
 * - Compositional semantic intent scoring for natural paraphrases without full-sentence lookup tables.
 * - Tracks lightweight recent multi-turn context without mutating financial state.
 * - Defines a strict Section-5 LocalConversationAdapter structured-output contract
 *   with grounding & financial-safety validation (not active unless a local model is connected).
 */

import type { VoiceAction, VoiceGuideContext, VoiceIntent } from './voiceguide';

export type ConversationTurn = {
  role: 'assistant' | 'citizen';
  text: string;
};

/** Structured semantic proposal required by any connected local instruction model. */
export type LocalConversationProposal = {
  intent: VoiceIntent;
  action: VoiceAction;
  response: string;
  financialCategory?: string | null;
  proposedValue?: string | null;
  supportingSpan?: string | null;
  caseContext?: string | null;
  conditionality?: string | null;
  negation?: boolean;
  uncertainty?: boolean;
  requiresConfirmation?: boolean;
  confidence?: number;
};

/** Optional, replaceable local-only instruction model adapter (e.g., loopback LM Studio). */
export interface LocalConversationAdapter {
  readonly name: string;
  readonly offlineOnly: true;
  readonly active: boolean;
  interpret(
    utterance: string,
    context: VoiceGuideContext,
    recentTurns: readonly ConversationTurn[],
  ): Promise<LocalConversationProposal | null>;
}

const ALLOWED_ADAPTER_ACTIONS = new Set<VoiceAction['type']>([
  'no_action',
  'ask_clarification',
  'repeat_last_response',
  'review_promises',
  'compare_promises',
  'explain_current_case',
  'navigate_selected_finding',
  'navigate_term',
  'review_revision',
  'review_costs',
  'open_cost_scenario',
  'review_cost_calculation',
  'review_repayment_evidence',
  'review_unresolved_promises',
  'review_document_lifecycle',
  'offer_supporting_document',
  'offer_camera_choice',
  'offer_upload_choice',
  'start_teach_back',
  'pause_guidance',
  'stop_listening',
]);

// Actions that mutate or confirm financial claims MUST pass the deterministic
// validation & explicit confirmation pipeline, never raw semantic model output.
const FORBIDDEN_DIRECT_MODEL_ACTIONS = new Set<VoiceAction['type']>([
  'request_confirmation',
  'decline_confirmation',
  'edit_claim',
  'answer_teach_back',
]);

const INVENTED_FINANCIAL_CLAIM =
  /(?:i\s+(?:confirm|confirmed|verified|approved|guaranteed)|discrepancy\s+is\s+resolved|legally\s+binding|definitely\s+fraud)/i;

/**
 * Enforce the financial safety boundary on any optional semantic/LLM adapter proposal.
 * - Rejects invalid action types, confirmation bypasses, cross-case fields, and fabricated certainty.
 * - Requires any proposed financial value to have a verbatim supportingSpan in the user utterance
 *   and requiresConfirmation === true (model self-reported confidence is never sufficient).
 */
export function validateAdapterProposal(
  proposal: LocalConversationProposal | null | undefined,
  userUtterance?: string,
): LocalConversationProposal | null {
  if (!proposal || typeof proposal !== 'object') return null;
  if ('caseId' in proposal || 'case_id' in proposal || 'targetCaseId' in proposal) return null;
  if (!proposal.action || typeof proposal.action.type !== 'string') return null;
  if ('caseId' in proposal.action || 'case_id' in proposal.action || 'targetCaseId' in proposal.action) return null;
  if (FORBIDDEN_DIRECT_MODEL_ACTIONS.has(proposal.action.type)) return null;
  if (!ALLOWED_ADAPTER_ACTIONS.has(proposal.action.type)) return null;
  if (typeof proposal.response !== 'string' || !proposal.response.trim()) return null;
  if (INVENTED_FINANCIAL_CLAIM.test(proposal.response)) return null;

  if (proposal.financialCategory || proposal.proposedValue != null) {
    if (proposal.requiresConfirmation !== true) return null;
    if (typeof proposal.supportingSpan !== 'string' || !proposal.supportingSpan.trim()) return null;
    if (userUtterance && !userUtterance.toLocaleLowerCase().includes(proposal.supportingSpan.trim().toLocaleLowerCase())) {
      return null;
    }
  }
  return proposal;
}

/** Extract the latest assistant message from recent turns for contextual re-explanation. */
export function lastAssistantTurn(turns?: readonly ConversationTurn[]): string | undefined {
  if (!turns?.length) return undefined;
  for (let i = turns.length - 1; i >= 0; i--) {
    if (turns[i].role === 'assistant' && turns[i].text.trim()) return turns[i].text.trim();
  }
  return undefined;
}

/**
 * Compositional semantic intent fallback for natural paraphrases that don't match
 * rigid templates (e.g., "Could you walk me through this loan contract?",
 * "Where do we begin?", "Much obliged", "I'm lost here", or general out-of-scope chat).
 */
export function classifySemanticFallback(
  normalizedText: string,
  context: VoiceGuideContext,
): { intent: VoiceIntent; action: VoiceAction } | null {
  const words = new Set(normalizedText.split(/\s+/).filter(Boolean));
  if (!words.size) return null;

  const hasAny = (...terms: string[]) => terms.some(term =>
    term.includes(' ') ? (` ${normalizedText} `).includes(` ${term} `) : words.has(term),
  );

  // Gratitude / appreciation paraphrases
  if (hasAny('thank', 'thanks', 'grateful', 'appreciate', 'obliged', 'shukriya', 'dhanyavaad', 'धन्यवाद', 'शुक्रिया') && words.size <= 8) {
    return { intent: 'thanks', action: { type: 'no_action' } };
  }

  // Greeting-only short utterances
  if (hasAny('hello', 'hi', 'hey', 'namaste', 'namaskar', 'greetings', 'नमस्ते', 'नमस्कार') && words.size <= 4) {
    return { intent: 'greeting', action: { type: 'no_action' } };
  }

  // Asking what to do / how to begin
  if (hasAny('start', 'begin', 'next', 'proceed', 'step', 'shuru', 'शुरू') &&
      hasAny('where', 'how', 'what', 'should', 'do', 'kaha', 'kaise', 'kya', 'कहाँ', 'कैसे', 'क्या')) {
    return { intent: 'next_step', action: { type: 'no_action' } };
  }

  // Asking what details to share
  if (hasAny('tell', 'share', 'give', 'provide', 'need', 'batana', 'बताना') &&
      hasAny('what', 'which', 'info', 'information', 'details', 'kya', 'क्या') &&
      !hasAny('evidence', 'receipt', 'document', 'proof')) {
    return { intent: 'what_to_report', action: { type: 'no_action' } };
  }

  // Confusion / requesting simpler explanation
  if (hasAny('confused', 'lost', 'unclear', 'simplify', 'simpler', 'samajh') &&
      !hasAny('fee', 'insurance', 'interest', 'principal', 'rate')) {
    return { intent: 'unclear_request', action: { type: 'no_action' } };
  }

  // Help / walkthrough request mentioning loan/agreement/document/contract/paper
  if (hasAny('help', 'assist', 'walk', 'guide', 'check', 'review', 'look', 'madad', 'मदद') &&
      hasAny('loan', 'agreement', 'document', 'contract', 'paper', 'papers', 'terms', 'लोन', 'समझौता', 'दस्तावेज़', 'कागज')) {
    return { intent: 'agreement_help', action: { type: 'no_action' } };
  }

  // General non-financial out-of-scope question: interrogative with zero domain tokens
  const domainCue = hasAny(
    'loan', 'agreement', 'document', 'contract', 'paper', 'fee', 'fees', 'charge', 'charges',
    'insurance', 'interest', 'rate', 'principal', 'amount', 'emi', 'installment', 'instalment',
    'repay', 'repayment', 'disbursement', 'agent', 'lender', 'bank', 'promise', 'promises',
    'term', 'terms', 'clause', 'page', 'receipt', 'rupees', 'lakh', 'crore', 'percent',
    'लोन', 'कर्ज', 'कर्ज़', 'ब्याज', 'बीमा', 'फीस', 'शुल्क', 'किस्त', 'रुपये', 'समझौता', 'दस्तावेज़',
  );
  const questionCue = hasAny('who', 'what', 'when', 'where', 'why', 'how', 'tell', 'recommend', 'predict', 'best');
  if (!domainCue && questionCue && !context.question && !context.pendingConfirmation && words.size >= 3) {
    return { intent: 'unsupported', action: { type: 'no_action' } };
  }

  return null;
}

/** Build a simpler, context-grounded re-explanation when the user says "I don't understand". */
export function simplifyContextResponse(
  context: VoiceGuideContext,
  recentTurns?: readonly ConversationTurn[],
): string {
  if (context.question) {
    return `Let’s take it one step at a time. In your own words, answer this question: ${context.question}`;
  }
  if (context.selectedFinding) {
    const selected = context.findings.find(f => f.finding_id === context.selectedFinding);
    if (selected) {
      const term = selected.category.replace(/_/g, ' ');
      return `In simple terms, for ${term}: ${selected.explanation} Ask me to show the page if you want to read the exact clause.`;
    }
  }
  if (context.findings.length) {
    const firstOpen = context.findings.find(f => f.status !== 'MATCHED') ?? context.findings[0];
    return `Here is the main point: for ${firstOpen.category.replace(/_/g, ' ')}, ${firstOpen.explanation} You can ask me to explain any term or show its page.`;
  }
  if (context.claims.length && !context.promisesConfirmed) {
    return 'Right now we are checking the promises you told me. Look at the listed values, edit anything that looks wrong, and confirm them before we compare with your document.';
  }
  const previous = lastAssistantTurn(recentTurns);
  if (previous && !/Choose “Start voice conversation”/i.test(previous)) {
    return `To put that simply: ${previous} You can start by telling me one thing the agent promised, such as the loan amount, or by adding your loan agreement.`;
  }
  return 'Which part would you like me to explain? You can tell me what your loan agent promised — like the loan amount or processing fee — or add your agreement so we can check it together.';
}
