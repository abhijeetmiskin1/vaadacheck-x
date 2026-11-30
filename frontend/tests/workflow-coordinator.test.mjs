import test from 'node:test';
import assert from 'node:assert/strict';
import { guideVoice } from '../src/voiceguide.ts';
import {
  buildPostUploadGuidance,
  buildSpokenVerificationSummary,
  deriveWorkflowGuidance,
  summarizeFindingsBreakdown,
} from '../src/workflowCoordinator.ts';

const doc = { id: 'doc-a', name: 'personal-loan.pdf', pages: [{ page: 1, text: 'Loan INR 250000' }, { page: 2, text: 'Insurance mandatory' }] };
const claims = [
  { id: 'c1', category: 'principal', value: '250000', unit: 'INR', confirmed: false },
  { id: 'c2', category: 'processing_fee', value: '0', unit: 'INR', confirmed: false },
  { id: 'c3', category: 'insurance', value: 'optional', unit: 'condition', confirmed: false },
];
const confirmedClaims = claims.map(c => ({ ...c, confirmed: true }));
const mixedFindings = [
  { finding_id: 'f1', category: 'principal', status: 'MATCHED', promised_value: '250000', document_value: '250000', unit: 'INR', evidence: { page: 1, text: 'Loan INR 250000.' }, explanation: 'Matches.' },
  { finding_id: 'f2', category: 'processing_fee', status: 'CONTRADICTED', promised_value: '0', document_value: '4500', unit: 'INR', evidence: { page: 1, text: 'Processing fee INR 4500.' }, explanation: 'Differs.' },
  { finding_id: 'f3', category: 'insurance', status: 'CONTRADICTED', promised_value: 'optional', document_value: 'required', unit: 'condition', evidence: { page: 2, text: 'Insurance mandatory.' }, explanation: 'Differs.' },
  { finding_id: 'f4', category: 'interest_rate', status: 'NOT_FOUND', promised_value: '12', document_value: null, unit: 'percent', evidence: null, explanation: 'Not found.' },
];

test('workflow coordinator derives single contextual next action across lifecycle stages', () => {
  const base = { claims: [], promisesConfirmed: false, document: null, findings: [], question: '', understandingStatus: '', revisionChanges: [], busy: '' };

  assert.equal(deriveWorkflowGuidance(base).stage, 'new_conversation');
  assert.equal(deriveWorkflowGuidance({ ...base, claims }).actionType, 'confirm_promises');
  assert.equal(deriveWorkflowGuidance({ ...base, claims: confirmedClaims, promisesConfirmed: true }).actionType, 'upload_agreement');
  assert.equal(deriveWorkflowGuidance({ ...base, document: doc }).stage, 'document_ready');

  // Scenario C: Document uploaded while promises remain unconfirmed
  const pendingDoc = deriveWorkflowGuidance({ ...base, claims, document: doc });
  assert.equal(pendingDoc.stage, 'awaiting_confirmation');
  assert.equal(pendingDoc.actionType, 'confirm_and_compare');

  // Scenario D: Confirmed promises + document -> ready to compare
  assert.equal(deriveWorkflowGuidance({ ...base, claims: confirmedClaims, promisesConfirmed: true, document: doc }).actionType, 'run_comparison');

  // Findings available -> offers understanding check
  const withFindings = deriveWorkflowGuidance({ ...base, claims: confirmedClaims, promisesConfirmed: true, document: doc, findings: mixedFindings });
  assert.equal(withFindings.stage, 'findings_available');
  assert.equal(withFindings.actionType, 'start_understanding');
  assert.match(withFindings.headline, /2 contradictions/);

  // Understanding completed -> offers clarification
  const afterCheck = deriveWorkflowGuidance({ ...base, claims: confirmedClaims, promisesConfirmed: true, document: doc, findings: mixedFindings, understandingStatus: 'Understanding checked' });
  assert.equal(afterCheck.stage, 'clarification_available');
  assert.equal(afterCheck.actionType, 'prepare_clarification');
});

test('post-upload guidance proactively guides unconfirmed, confirmed, and document-only cases', () => {
  const unconfirmed = buildPostUploadGuidance(doc, claims, false, '', 'en');
  assert.equal(unconfirmed.promptConfirmation, true);
  assert.match(unconfirmed.message, /2,50,000.*zero rupees.*optional/i);
  assert.match(unconfirmed.message, /Confirm promises & compare/i);

  const confirmed = buildPostUploadGuidance(doc, confirmedClaims, true, '', 'en');
  assert.equal(confirmed.promptConfirmation, false);
  assert.match(confirmed.message, /Comparing it with your confirmed promises now/i);

  const docOnly = buildPostUploadGuidance(doc, [], false, '', 'en');
  assert.equal(docOnly.promptConfirmation, false);
  assert.match(docOnly.message, /verbal promises/i);
});

test('dynamic spoken verification summary accurately reflects matches, contradictions, and missing terms', () => {
  const breakdown = summarizeFindingsBreakdown(mixedFindings);
  assert.equal(breakdown.matched.length, 1);
  assert.equal(breakdown.contradicted.length, 2);
  assert.equal(breakdown.uncertainOrMissing.length, 1);

  const summary = buildSpokenVerificationSummary(mixedFindings, 'en');
  assert.match(summary, /2 contradictions, 1 term not specified and 1 term matches/i);
  assert.match(summary, /₹4,500 on page 1/);
  assert.match(summary, /insurance.*mandatory on page 2/i);
  assert.match(summary, /Not specified in the agreement: interest rate/i);
  assert.match(summary, /Matching terms: loan amount/i);
  assert.match(summary, /explain the first issue.*evidence page.*understanding.*clarification/i);
  assert.doesNotMatch(summary, /\b(MATCHED|CONTRADICTED|AMBIGUOUS|NOT_FOUND|ADDITIONAL_TERM|CONDITIONAL)\b/);

  // Scenario I: Document with no contradictions
  const cleanSummary = buildSpokenVerificationSummary([mixedFindings[0]], 'en');
  assert.match(cleanSummary, /1 term matches/i);
  assert.doesNotMatch(cleanSummary, /contradiction/i);
});

test('generalized issue/risk queries and natural check-agreement turns route accurately', () => {
  const empty = { claims: [], promisesConfirmed: false, document: null, findings: [], question: '', revision: [], busy: '', listening: false };
  const docWithPending = { ...empty, claims, document: doc };

  assert.equal(guideVoice('I want to check my loan agreement.', empty).intent, 'agreement_help');
  assert.equal(guideVoice('I would like to verify my loan contract.', empty).intent, 'agreement_help');

  for (const phrase of [
    'Is any issue?',
    'Does anything look wrong?',
    'What should I be careful about?',
    'Is this what my agent promised?',
    'Are there any hidden problems?',
    'कोई समस्या है क्या?',
  ]) {
    const res = guideVoice(phrase, docWithPending);
    assert.equal(res.intent, 'compare', `Phrase "${phrase}" got ${res.intent}`);
    assert.equal(res.action.type, 'compare_promises', phrase);
    assert.doesNotMatch(res.response, /Your agreement is already here/i, phrase);
  }
});
