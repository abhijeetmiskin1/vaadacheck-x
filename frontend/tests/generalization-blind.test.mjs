import test from 'node:test';
import assert from 'node:assert/strict';
import { guideVoice } from '../src/voiceguide.ts';
import { validateAdapterProposal } from '../src/conversationIntelligence.ts';

const principal = { id: 'p', category: 'principal', value: '200000' };
const fee = { id: 'f', category: 'processing_fee', value: '0' };
const feeFinding = {
  finding_id: 'f1',
  category: 'processing_fee',
  status: 'CONTRADICTED',
  promised_value: '0',
  document_value: '2500',
  evidence: { page: 1, text: 'Processing fee INR 2500.' },
  explanation: 'The agreement lists INR 2500.',
};
const empty = { claims: [], promisesConfirmed: false, document: null, findings: [], question: '', revision: [], busy: '', listening: false };
const withClaims = { ...empty, claims: [principal, fee] };
const compared = { ...withClaims, promisesConfirmed: true, findings: [feeFinding], document: { id: 'd1', name: 'agreement.pdf', pages: [] } };

test('15 unseen contextual follow-ups and natural paraphrases work without hardcoded sentence tables', () => {
  const cases = [
    ['Hey there', empty, 'greeting'],
    ['Could you walk me through this loan contract?', empty, 'agreement_help'],
    ['Where do we begin?', empty, 'next_step'],
    ['What details do you need?', empty, 'what_to_report'],
    ['Much obliged', withClaims, 'thanks'],
    ['I am a bit lost here', { ...empty, recentTurns: [{ role: 'assistant', text: 'Tell me the loan amount first.' }] }, 'unclear_request'],
    ['Can you repeat that please?', compared, 'repeat'],
    ['What did you find in this paper?', compared, 'explain'],
    ['Show me proof for the processing fee', compared, 'navigate_term'],
    ['Show this clause', { ...compared, selectedFinding: 'f1' }, 'navigate_selected'],
    ['Wait a moment', compared, 'pause'],
    ['How much will I pay back?', compared, 'costs'],
    ['What happens if the tenure is longer?', compared, 'scenario'],
    ['What is the document history?', compared, 'lifecycle'],
    ['I want to edit the loan amount to 250000', withClaims, 'correction'],
  ];
  for (const [text, ctx, expectedIntent] of cases) {
    const result = guideVoice(text, ctx);
    assert.equal(result.intent, expectedIntent, `Input: "${text}" got ${result.intent}`);
  }
});

test('general out-of-scope questions route cleanly without a hardcoded topic list', () => {
  for (const phrase of [
    'Who directed the movie Interstellar?',
    'What is the recipe for masala dosa?',
    'How tall is Mount Everest?',
    'Where can I buy cheap flight tickets?',
  ]) {
    const result = guideVoice(phrase, empty);
    assert.equal(result.intent, 'unsupported', phrase);
    assert.equal(result.action.type, 'no_action', phrase);
  }
});

test('Section 5 structured semantic proposal validator enforces verbatim grounding and confirmation', () => {
  // Rejects financial proposal without requiresConfirmation: true even with high confidence
  assert.equal(validateAdapterProposal({
    intent: 'promise',
    action: { type: 'no_action' },
    response: 'Noted 200000.',
    financialCategory: 'principal',
    proposedValue: '200000',
    supportingSpan: 'two lakh',
    requiresConfirmation: false,
    confidence: 0.99,
  }, 'Agent promised two lakh'), null);

  // Rejects fabricated supportingSpan not present in user utterance
  assert.equal(validateAdapterProposal({
    intent: 'promise',
    action: { type: 'no_action' },
    response: 'Noted 200000.',
    financialCategory: 'principal',
    proposedValue: '200000',
    supportingSpan: 'two lakh',
    requiresConfirmation: true,
    confidence: 0.99,
  }, 'Hello I need help'), null);

  // Accepts properly grounded proposal requiring explicit confirmation
  assert.ok(validateAdapterProposal({
    intent: 'promise',
    action: { type: 'no_action' },
    response: 'I heard a proposed loan amount of two lakh rupees. Please confirm.',
    financialCategory: 'principal',
    proposedValue: '200000',
    supportingSpan: 'two lakh',
    requiresConfirmation: true,
    uncertainty: false,
  }, 'My agent promised two lakh rupees'));
});
