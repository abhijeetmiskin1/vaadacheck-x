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

test('contextual intent routing distinguishes verbal promises, written terms, and comparisons even with an uploaded document', () => {
  const uploadedOnly = { ...empty, document: { id: 'd2', name: 'fresh-agreement.pdf', pages: [{ page: 1, text: 'Loan INR 250000' }] } };
  const docWithPendingPromises = {
    ...uploadedOnly,
    claims: [
      { id: 'c1', category: 'principal', value: '250000', unit: 'INR', confirmed: false },
      { id: 'c2', category: 'processing_fee', value: '0', unit: 'INR', confirmed: false },
      { id: 'c3', category: 'insurance', value: 'optional', unit: 'policy', confirmed: false },
    ],
    promisesConfirmed: false,
  };
  const docWithConfirmedPromises = {
    ...docWithPendingPromises,
    claims: docWithPendingPromises.claims.map(c => ({ ...c, confirmed: true })),
    promisesConfirmed: true,
  };

  // Promise-summary / recall queries MUST NOT be overridden by the presence of an uploaded document
  for (const phrase of [
    'Tell me what my agent promised.',
    'What did my lender promise me?',
    'List the promises I reported.',
    'Remind me what I told you about the loan.',
    'Are my reported promises confirmed?',
    'एजेंट ने क्या वादा किया था?',
    'मैंने जो वादे बताए हैं वो दिखाओ',
  ]) {
    const pendingRes = guideVoice(phrase, docWithPendingPromises);
    assert.equal(pendingRes.intent, 'promise_summary', `Pending: "${phrase}" got ${pendingRes.intent}`);
    assert.equal(pendingRes.action.type, 'review_promises', phrase);
    assert.match(pendingRes.response, /2,50,000|zero rupees|optional/i, phrase);
    assert.match(pendingRes.response, /pending your confirmation/i, phrase);
    assert.doesNotMatch(pendingRes.response, /Your agreement is already here/i, phrase);

    const confirmedRes = guideVoice(phrase, docWithConfirmedPromises);
    assert.equal(confirmedRes.intent, 'promise_summary', `Confirmed: "${phrase}" got ${confirmedRes.intent}`);
    assert.match(confirmedRes.response, /confirmed/i, phrase);
    assert.doesNotMatch(confirmedRes.response, /pending your confirmation/i, phrase);
  }

  // Term-specific promise recall
  const specificPromise = guideVoice('What did my agent say about insurance?', docWithConfirmedPromises);
  assert.equal(specificPromise.intent, 'promise_summary');
  assert.deepEqual(specificPromise.action, { type: 'review_promises', category: 'insurance' });
  assert.match(specificPromise.response, /insurance is optional \(confirmed\)/i);

  // Written-term questions route to document evidence / explain
  for (const phrase of [
    'What does the written agreement say about insurance?',
    'What is written in the document for processing fee?',
    'Check the written terms in the PDF.',
    'दस्तावेज़ में क्या लिखा है?',
  ]) {
    const res = guideVoice(phrase, compared);
    assert.equal(res.intent, 'explain', `Written: "${phrase}" got ${res.intent}`);
    assert.equal(res.action.type, 'explain_current_case', phrase);
  }

  // Comparison / contradiction questions route to compare
  for (const phrase of [
    'Compare my promises with the agreement.',
    'Do my reported promises match the written document?',
    'Where does the agreement contradict what my agent said?',
    'Are there any differences between the promises and the contract?',
    'वादे और समझौते में क्या अंतर है?',
  ]) {
    const res = guideVoice(phrase, docWithConfirmedPromises);
    assert.equal(res.intent, 'compare', `Compare: "${phrase}" got ${res.intent}`);
    assert.equal(res.action.type, 'compare_promises', phrase);
  }

  // Genuinely ambiguous utterance with both document and promises asks a targeted clarification
  const ambiguous = guideVoice('Hmm check that one', docWithPendingPromises);
  assert.equal(ambiguous.intent, 'unknown');
  assert.match(ambiguous.response, /promises you reported.*written term.*comparison/i);
  assert.doesNotMatch(ambiguous.response, /Your agreement is already here/i);

  // Reporting new promises still routes to promise capture even when a document is uploaded
  for (const phrase of [
    'My agent promised me 250000 rupees.',
    'There is no processing fee.',
    'Insurance is optional.',
  ]) {
    const res = guideVoice(phrase, uploadedOnly);
    assert.equal(res.intent, 'promise', `New promise: "${phrase}" got ${res.intent}`);
  }
});
