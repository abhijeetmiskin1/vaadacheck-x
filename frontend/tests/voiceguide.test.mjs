import test from 'node:test';
import assert from 'node:assert/strict';
import { deriveVoiceStage, guideVoice, requestedReplyLanguage } from '../src/voiceguide.ts';
import { RecordingSession } from '../src/recordingSession.ts';
import { describeRepaymentEvidence } from '../src/caseDetails.ts';

const principal = { id: 'p', category: 'principal', value: '100000' };
const processing = { id: 'f', category: 'processing_fee', value: '0' };
const processingFinding = { finding_id: 'f1', category: 'processing_fee', status: 'CONTRADICTED', promised_value: '0', document_value: '3000', evidence: { page: 1, text: 'Processing fee INR 3000.' }, explanation: 'The agreement lists INR 3000.' };
const adminFinding = { ...processingFinding, finding_id: 'f2', category: 'administration_fee', document_value: '500', evidence: { page: 2, text: 'Administration fee INR 500.' }, explanation: 'The agreement lists INR 500.' };
const empty = { claims: [], promisesConfirmed: false, document: null, findings: [], question: '', revision: [], busy: '', listening: false };
const intake = { ...empty, claims: [principal, processing] };
const compared = { ...intake, promisesConfirmed: true, findings: [processingFinding, adminFinding], document: { id: 'd1', name: 'fictional agreement', pages: [] } };

test('reported financial negation takes precedence over a decline', () => {
  assert.equal(guideVoice('Processing fee nahi lagegi', intake).intent, 'promise');
  assert.equal(guideVoice('Haan, insurance optional hai', intake).intent, 'promise');
  assert.equal(guideVoice('प्रोसेसिंग फीस नहीं लगेगी।', intake).intent, 'promise');
});

test('native-script fees and Romanized administrative charges can be reviewed', () => {
  for (const phrase of ['पाँच सौ प्रशासन शुल्क', 'Paanch sau administration charge',
    'प्रोसेसिंग फी शून्य है', 'साढ़े तेरह प्रतिशत ब्याज']) {
    assert.equal(guideVoice(phrase, empty).intent, 'promise', phrase);
  }
  assert.notEqual(guideVoice('Show the loan amount document', empty).intent, 'promise');
});

test('finishing a report preserves the final financial term and constrained insurance context', () => {
  const result = guideVoice('Optional hai, aur bas itna hi.', { ...intake, promptedCategory: 'insurance' });
  assert.deepEqual(result.action, { type: 'start_promise_capture', transcript: 'Insurance Optional hai', finishAfter: true });
  assert.notEqual(guideVoice('Optional hai', intake).intent, 'promise');
  assert.equal(guideVoice('Bas itna hi', intake).intent, 'finish_report');
  assert.equal(guideVoice('Bas itna hi, ab summary batao.', intake).intent, 'finish_report');
});

test('spoken percentage and deduction wording reach term review', () => {
  assert.equal(guideVoice('Interest rate saade baarah percent hai.', empty).intent, 'promise');
  assert.equal(guideVoice('प्रोसेसिंग शुल्क लोन की राशि से कटेगा।', empty).intent, 'promise');
  assert.equal(guideVoice('Processing charge loan amount se deduct hoga.', empty).intent, 'promise');
});

test('only a complete affirmation is eligible for a displayed confirmation snapshot', () => {
  for (const utterance of ['Haan, insurance optional hai', 'Yes, but do not confirm', 'Confirm nahi karna', 'Theek hai but processing fee changed']) {
    assert.notEqual(guideVoice(utterance, { ...intake, pendingConfirmation: true }).intent, 'affirm', utterance);
  }
  assert.equal(guideVoice('Haan, bilkul sahi hai.', { ...intake, pendingConfirmation: true }).intent, 'affirm');
  assert.equal(guideVoice('जी हाँ, बिल्कुल सही है।', { ...intake, pendingConfirmation: true }).intent, 'affirm');
  assert.equal(deriveVoiceStage({ ...intake, pendingConfirmation: true }), 'promise_confirmation');
});

test('correction needs a known target and an explicit replacement before offering mutation', () => {
  assert.deepEqual(guideVoice('Ek minute, loan amount galat bataya tha.', intake).action, { type: 'edit_claim', category: 'principal', transcript: undefined });
  const corrected = 'Nahi, loan amount ek lakh nahi, dedh lakh hai.';
  assert.deepEqual(guideVoice(corrected, intake).action, { type: 'edit_claim', category: 'principal', transcript: corrected });
  assert.equal(guideVoice('Loan amount aur processing fee galat hai', intake).action.category, undefined);
  assert.equal(guideVoice('Processing fee zero nahi, paanch sau hai.', intake).action.category, 'processing_fee');
  assert.equal(guideVoice('Processing fee 3000 not including 500.', intake).intent, 'promise');
});

test('an explicit affirmation with a paper follow-up only confirms a review', () => {
  const paper = 'Haan. Mere paas agreement paper mein hai.';
  assert.deepEqual(guideVoice(paper, { ...intake, pendingConfirmation: true }).action, {
    type: 'request_confirmation', paperFollowup: true,
  });
  assert.notEqual(guideVoice(paper, intake).intent, 'affirm');
  assert.notEqual(guideVoice('Haan, insurance optional hai', {...intake,pendingConfirmation:true}).intent,'affirm');
});

test('follow-up questions select a fee, request net evidence or summarize changes', () => {
  assert.equal(guideVoice('Ye fee kya hai?',compared).intent,'clarify');
  assert.equal(guideVoice('Ye fee kya hai?', {...compared,selectedFinding:'f2'}).action.category,'administration_fee');
  assert.deepEqual(guideVoice('Mujhe actual kitna milega?',compared).action,{type:'review_costs',topic:'net_disbursement'});
  assert.equal(guideVoice('Ab kya badla?', compared).intent, 'revision');
  assert.deepEqual(guideVoice('Pehle kitna tha?', {...compared,selectedFinding:'f1'}).action,{
    type:'review_revision',previousOnly:true,category:'processing_fee',
  });
});

test('evidence lookup resolves a named or selected finding and clarifies ambiguous fees', () => {
  assert.deepEqual(guideVoice('Jo tumne processing charge batayi thi uska proof dikhao.', compared).action, { type: 'navigate_term', category: 'processing_fee' });
  assert.equal(guideVoice('Show the evidence for the fee.', compared).intent, 'clarify');
  assert.equal(guideVoice('Iska clause dikhao.', { ...compared, selectedFinding: 'f2' }).intent, 'navigate_selected');
  assert.equal(guideVoice('Iska clause dikhao.', compared).intent, 'clarify');
});

test('active teach-back consumes the answer while explicit help and evidence stay available', () => {
  const context = { ...compared, question: 'What fee is written?' };
  assert.equal(guideVoice('Zero rupaye', context).intent, 'teach_back_answer');
  assert.equal(guideVoice('Document mein processing fee teen hazaar rupaye likha hai.', context).intent, 'teach_back_answer');
  assert.equal(guideVoice('The agreement shows a processing fee of 3000, not 500.', context).intent, 'teach_back_answer');
  assert.equal(guideVoice('What does it say?', context).intent, 'explain');
  assert.equal(guideVoice('The clause says INR 3000.', context).intent, 'teach_back_answer');
  assert.equal(guideVoice('Show processing fee evidence', context).intent, 'navigate_term');
});

test('document and language commands are specific and never grant media permission', () => {
  assert.equal(guideVoice('Mere paas PDF nahi hai, paper hai', intake).action.type, 'offer_camera_choice');
  assert.equal(guideVoice('Main document ki photo bhej deta hoon.', intake).action.type, 'offer_camera_choice');
  assert.equal(guideVoice('Camera mat kholo.', intake).action.type, 'ask_clarification');
  assert.equal(guideVoice('I won’t use the camera.', intake).action.type, 'ask_clarification');
  assert.equal(guideVoice('Agent ne naya agreement diya hai.', compared).intent, 'revision');
  assert.equal(guideVoice('What was added when my agreement was updated?', compared).intent, 'revision');
  assert.equal(guideVoice('Simple Hindi mein batao', compared).intent, 'explain');
  assert.equal(requestedReplyLanguage('अंग्रेज़ी में समझाओ।'), 'en');
});

test('canceling a microphone attempt aborts it and a late finish cannot release the next attempt', () => {
  const session = new RecordingSession();
  const first = session.begin();
  assert.ok(first);
  assert.equal(session.begin(), null);
  assert.equal(session.cancel(), true);
  assert.equal(first.signal.aborted, true);
  const next = session.begin();
  assert.ok(next);
  assert.equal(session.finish(first), false);
  assert.equal(session.begin(), null);
  assert.equal(session.finish(next), true);
  assert.equal(session.cancel(), false);
});


test('cost questions choose typed read actions without treating amounts as reported promises', () => {
  assert.deepEqual(guideVoice('Explain the APR in English', compared).action, { type: 'review_costs', topic: 'apr' });
  assert.deepEqual(guideVoice('कुल कितना चुकाना होगा?', compared).action, { type: 'review_costs', topic: 'repayment' });
  assert.deepEqual(guideVoice('Show the fee breakdown', compared).action, { type: 'review_costs', topic: 'charges' });
  assert.deepEqual(guideVoice('Show costs and consequences', compared).action, { type: 'review_costs' });
  assert.equal(guideVoice('Agent ne 3000 processing fee bataya tha.', empty).intent, 'promise');
  assert.equal(guideVoice('The EMI is 9000.', { ...compared, question: 'How much is the EMI?' }).intent, 'teach_back_answer');
});

test('lifecycle and what-if requests only open review or confirmation controls', () => {
  assert.deepEqual(guideVoice('Show my document timeline', compared).action, { type: 'review_document_lifecycle' });
  assert.deepEqual(guideVoice('Upload my sanction letter', compared).action, { type: 'offer_supporting_document' });
  assert.notEqual(guideVoice('Do not upload the sanction letter', compared).action.type, 'offer_supporting_document');
  assert.deepEqual(guideVoice('What if the processing fee were 2000?', compared).action, { type: 'open_cost_scenario' });
  assert.equal(guideVoice('Pause before you show the timeline', compared).intent, 'pause');
  assert.equal(guideVoice('I confirm', { ...intake, pendingConfirmation: true }).action.type, 'request_confirmation');
});

test('repayment requests in the conversation choose read-only actions or open the scenario form', () => {
  const requests = [
    ['How much money should I receive?', { type: 'review_costs', topic: 'net_disbursement' }],
    ['How much will I repay?', { type: 'review_costs', topic: 'repayment' }],
    ['What happens if the interest rate changes?', { type: 'open_cost_scenario' }],
    ['What if I repay over two years?', { type: 'open_cost_scenario' }],
    ['What if the EMI was lower?', { type: 'open_cost_scenario' }],
    ["Why was this month's payment different?", { type: 'review_repayment_evidence', topic: 'difference' }],
    ['Show my payment history', { type: 'review_repayment_evidence', topic: 'history' }],
    ['Which promise is still unresolved?', { type: 'review_unresolved_promises' }],
    ['What evidence do you need?', { type: 'review_repayment_evidence', topic: 'needed' }],
    ['Show me the calculation.', { type: 'review_cost_calculation' }],
    ['Prepare my clarification.', { type: 'review_repayment_evidence', topic: 'clarification' }],
    ['Upload a payment receipt', { type: 'offer_supporting_document' }],
    ['Pause before you show my payment history', { type: 'pause_guidance' }],
  ];
  for (const [phrase, action] of requests) {
    assert.deepEqual(guideVoice(phrase, compared).action, action, phrase);
  }
});

test('repayment replies use current agreement receipt evidence and leave unobserved payment status unknown', () => {
  const partial = { related_document_id: 'd1', installment_number: 2, status: 'PARTIAL', amount: '8500.00', expected_amount: '8884.88', issue_id: 'receipt-issue' };
  const data = { repayments: {
    records: [partial, { ...partial, related_document_id: 'older', amount: '500.00' }],
    missing_evidence: [{ related_document_id: 'd1', installment_number: 3, status: 'MISSING_EVIDENCE', issue_id: 'receipt-gap' }],
  } };
  const difference = describeRepaymentEvidence(data, 'd1', 'difference', 'en');
  assert.equal(difference.target, 'repayment-issue-receipt-issue');
  assert.match(difference.text, /instalment 2 records 8500\.00 INR and the schedule expects 8884\.88 INR/);
  assert.doesNotMatch(difference.text, /records 500\.00/);

  const missing = describeRepaymentEvidence(data, 'd1', 'needed', 'en');
  assert.equal(missing.target, 'missing-repayment-evidence');
  assert.match(missing.text, /1 instalment needs a comparable receipt\. Payment status is unknown\./);

  const clarification = describeRepaymentEvidence(data, 'd1', 'clarification', 'en');
  assert.equal(clarification.target, 'repayment-issue-receipt-issue');
  assert.match(clarification.text, /Draft a clarification question/);
});

test('plain loan agreement help offers safe next steps', () => {
  const phrase = 'Hello, I need help with my loan agreement.';
  for (const text of [phrase, 'Can you help me to check my loan agreement?']) {
    const result = guideVoice(text, empty);
    assert.equal(result.intent, 'agreement_help');
    assert.equal(result.action.type, 'no_action');
    assert.match(result.response, /Choose agreement file.*Take agreement photos/);
  }
  assert.match(guideVoice(phrase, compared).response, /Which term/);
  assert.equal(guideVoice('Can you approve my loan agreement?', empty).intent, 'unsupported');
});

test('ordinary turns return useful responses without changing the case', () => {
  for (const [phrase, intent, expected] of [
    ['Hello.', 'greeting', /Tell me what your lender promised/],
    ['I need help with my loan agreement.', 'agreement_help', /Choose agreement file/],
    ['Can you help me?', 'agreement_help', /Choose agreement file/],
    ['What can you do?', 'capabilities', /compare what your lender promised/],
    ['Thank you.', 'thanks', /You’re welcome/],
    ['I have a loan document.', 'agreement_help', /Choose agreement file/],
    ['What should I do next?', 'next_step', /get started/],
    ["I don't understand.", 'unclear_request', /Which part/],
  ]) {
    const result = guideVoice(phrase, empty);
    assert.equal(result.intent, intent, phrase);
    assert.equal(result.action.type, 'no_action', phrase);
    assert.match(result.response, expected, phrase);
  }
  assert.equal(guideVoice('Please explain again.', empty).action.type, 'repeat_last_response');
  assert.deepEqual(guideVoice('How much money will I receive?', empty).action, { type: 'review_costs', topic: 'net_disbursement' });
});

test('follow-ups preserve report context and delegate exact financial terms for review', () => {
  const prompt = guideVoice('What should I tell you?', empty);
  assert.equal(prompt.promptedCategory, 'principal');
  assert.match(prompt.response, /loan amount.*interest rate.*processing fee.*insurance/);
  const waiting = { ...empty, promptedCategory: prompt.promptedCategory };
  assert.equal(guideVoice('Thank you', waiting).promptedCategory, 'principal');
  assert.deepEqual(guideVoice('He promised one lakh rupees.', waiting).action, {
    type: 'start_promise_capture', transcript: 'Loan amount is one lakh rupees', finishAfter: false,
  });
  for (const phrase of ['He did not promise one lakh rupees.', 'He promised to charge one lakh rupees.', 'He promised one lakh rupees if I buy insurance.']) {
    const result = guideVoice(phrase, waiting);
    assert.notEqual(result.action.transcript, 'Loan amount is one lakh rupees', phrase);
  }
  assert.notEqual(guideVoice('He promised one lakh rupees.', empty).action.transcript, 'Loan amount is one lakh rupees');
  assert.equal(guideVoice('Processing is free.', empty).action.type, 'ask_clarification');
  const waitingForFee = { ...empty, claims: [principal], promptedCategory: 'processing_fee' };
  assert.deepEqual(guideVoice('Processing is free.', waitingForFee).action, {
    type: 'start_promise_capture', transcript: 'No processing fee', finishAfter: false,
  });
  for (const phrase of ['Processing is not free.', 'Processing is free if I pay upfront.', 'Processing is free?'])
    assert.notEqual(guideVoice(phrase, waitingForFee).action.transcript, 'No processing fee', phrase);
  assert.match(guideVoice('I have a loan document.', compared).response, /Which term/);
  assert.match(guideVoice('What should I do next?', compared).response, /comparison is ready/);
  const teachBack = { ...compared, question: 'What is the processing fee?' };
  assert.equal(guideVoice("I don't understand.", teachBack).action.type, 'no_action');
  assert.match(guideVoice("I don't understand.", teachBack).response, /What is the processing fee\?/);
});

test('Directive 24B natural paraphrases, out-of-scope handling, and hybrid safety boundary', async () => {
  const { validateAdapterProposal } = await import('../src/conversationIntelligence.ts');

  for (const [phrase, expectedIntent] of [
    ['What should I do now?', 'next_step'],
    ['What should I do?', 'next_step'],
    ['Where do I start?', 'next_step'],
    ['Hi there, I need help with my loan paper.', 'agreement_help'],
    ['My agent promised me one lakh rupees.', 'promise'],
    ['The processing fee is zero.', 'promise'],
    ['He said there is no processing fee.', 'promise'],
    ['Thanks so much.', 'thanks'],
    ['What is the weather today?', 'unsupported'],
  ]) {
    const result = guideVoice(phrase, empty);
    assert.equal(result.intent, expectedIntent, phrase);
  }

  const thanksAfterClaims = guideVoice('Thank you.', intake);
  assert.equal(thanksAfterClaims.intent, 'thanks');
  assert.match(thanksAfterClaims.response, /written agreement whenever you’re ready/);

  const confused = guideVoice("I don't understand.", {
    ...empty,
    recentTurns: [{ role: 'assistant', text: 'Tell me the loan amount and processing fee.' }],
  });
  assert.equal(confused.intent, 'unclear_request');
  assert.match(confused.response, /To put that simply/);

  assert.equal(validateAdapterProposal({
    intent: 'affirm',
    action: { type: 'request_confirmation' },
    response: 'Confirmed!',
  }), null);
  assert.equal(validateAdapterProposal({
    intent: 'explain',
    action: { type: 'no_action' },
    response: 'I verified that the discrepancy is resolved.',
  }), null);
  assert.equal(validateAdapterProposal({
    intent: 'explain',
    action: { type: 'delete_case' },
    response: 'Deleting case.',
  }), null);
  assert.equal(validateAdapterProposal({
    intent: 'explain',
    action: { type: 'no_action', case_id: 'other-case' },
    response: 'Looking up another case.',
  }), null);
  assert.ok(validateAdapterProposal({
    intent: 'agreement_help',
    action: { type: 'no_action' },
    response: 'Tell me what your lender promised or upload your agreement.',
  }));
});
