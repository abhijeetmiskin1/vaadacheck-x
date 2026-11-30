/**
 * Bounded hybrid conversational intelligence layer.
 * - Tracks lightweight recent multi-turn context without mutating financial state.
 * - Defines an optional, replaceable offline LocalConversationAdapter contract
 *   (e.g., loopback LM Studio) with strict financial safety validation.
 * - Default mode is 100% deterministic, key-free, and offline with zero external calls.
 */

import type { VoiceAction, VoiceGuideContext, VoiceIntent } from './voiceguide';

export type ConversationTurn = {
  role: 'assistant' | 'citizen';
  text: string;
};

export type LocalConversationProposal = {
  intent: VoiceIntent;
  action: VoiceAction;
  response: string;
  confidence?: number;
};

/** Optional, replaceable local-only instruction model adapter (e.g., local LM Studio). */
export interface LocalConversationAdapter {
  readonly name: string;
  readonly offlineOnly: true;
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
 * Rejects invalid action types, confirmation bypasses, or fabricated certainty.
 */
export function validateAdapterProposal(
  proposal: LocalConversationProposal | null | undefined,
): LocalConversationProposal | null {
  if (!proposal || typeof proposal !== 'object') return null;
  if ('caseId' in proposal || 'case_id' in proposal || 'targetCaseId' in proposal) return null;
  if (!proposal.action || typeof proposal.action.type !== 'string') return null;
  if ('caseId' in proposal.action || 'case_id' in proposal.action || 'targetCaseId' in proposal.action) return null;
  if (FORBIDDEN_DIRECT_MODEL_ACTIONS.has(proposal.action.type)) return null;
  if (!ALLOWED_ADAPTER_ACTIONS.has(proposal.action.type)) return null;
  if (typeof proposal.response !== 'string' || !proposal.response.trim()) return null;
  if (INVENTED_FINANCIAL_CLAIM.test(proposal.response)) return null;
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
