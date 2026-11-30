import type { CostTopic, RepaymentEvidenceTopic } from './voiceguide';

type Language = 'en' | 'hi';
export type CostClassification = 'DOCUMENT_SUPPORTED' | 'CONDITIONAL' | 'USER_ASSUMPTION' | 'ESTIMATE' | 'INSUFFICIENT_EVIDENCE';

export type SourceEvidence = {
  page: number;
  text: string;
  document_id?: string | null;
  method?: string;
};

export type KnownTerm = {
  key: string;
  value: string | null;
  unit?: string | null;
  condition?: string | null;
  timing?: string | null;
  collection_method?: string | null;
  evidence?: SourceEvidence | null;
};

export type CostMetric = {
  classification: CostClassification;
  value: string | null;
  unit: string;
  method: string | null;
  inputs: unknown;
  missing: string[];
  assumptions: string[];
  rounding: string | null;
  emi?: string | null;
  interest?: string | null;
  schedule?: RepaymentSchedule | null;
};

export type RepaymentSchedule = {
  classification: CostClassification;
  method: string;
  rounding: string;
  inputs?: Record<string, { evidence?: SourceEvidence | null }>;
  total_amount: string;
  total_interest: string;
  installments: Array<{
    number: number;
    amount: string;
    principal: string;
    interest: string;
    outstanding_principal: string;
    due_date: string | null;
  }>;
};

export type Charge = {
  category: string;
  classification: CostClassification;
  value: string | null;
  unit?: string | null;
  timing?: string | null;
  collection?: string | null;
  condition?: string | null;
  evidence?: SourceEvidence | null;
};

export type FeeCollection = 'deducted_from_disbursement' | 'paid_separately' | 'financed_in_loan' | 'deducted_later' | 'not_upfront';

export type ScenarioRequest = {
  principal?: string;
  annual_rate?: string;
  tenure_months?: string;
  processing_fee?: string;
  collection?: FeeCollection;
  administration_fee?: string;
  administration_collection?: FeeCollection;
  insurance_cost?: string;
  insurance_collection?: FeeCollection;
  insurance?: 'optional' | 'required';
};

type CostSnapshot = Record<Exclude<CostTopic, 'charges'>, CostMetric> & { charges: Charge[] };

export type CostScenario = CostSnapshot & {
  classification: CostClassification;
  changes: ScenarioRequest;
  assumptions: string[];
};

export type CaseCosts = CostSnapshot & {
  known_terms: KnownTerm[];
  scenario?: CostScenario | null;
};

export const sourceTypes = {
  financial_disclosure: 'Financial disclosure',
  sanction_letter: 'Sanction letter',
  disbursement_receipt: 'Disbursement receipt',
  payment_receipt: 'Payment receipt',
  written_clarification: 'Written clarification',
};

export const relationships = {
  supplements: 'Adds terms or disclosure',
  records_event: 'Records an event',
  clarifies: 'Clarifies an existing term',
};

export const sourceRelationships: Record<keyof typeof sourceTypes, keyof typeof relationships> = {
  financial_disclosure: 'supplements',
  sanction_letter: 'supplements',
  disbursement_receipt: 'records_event',
  payment_receipt: 'records_event',
  written_clarification: 'clarifies',
};

export type SupportingInput = {
  file: File;
  sourceType: keyof typeof sourceTypes;
  relationship: keyof typeof relationships;
  confirmed: boolean;
};

export type LifecycleDocument = {
  id: string;
  name: string;
  source_type: string;
  relationship?: string | null;
  related_document_id?: string | null;
  created_at: string;
  page_count: number;
  sha256: string;
  confirmation_status?: string;
};

export type LifecycleComparison = {
  category: string;
  status: string;
  issue_id?: string | null;
  comparison_category?: string;
  difference?: string;
  agreement_value: string | null;
  supporting_value: string | null;
  unit: string | null;
  agreement_unit?: string | null;
  supporting_unit?: string | null;
  agreement_condition?: string | null;
  supporting_condition?: string | null;
  evidence?: SourceEvidence | null;
  agreement_evidence?: SourceEvidence | null;
  document_id: string;
  related_document_id: string;
  explanation: string;
};

export type CaseLifecycle = {
  documents: LifecycleDocument[];
  comparisons: LifecycleComparison[];
  timeline: { kind: string; label: string; created_at: string; document_id?: string | null }[];
  warnings?: string[];
  warning_issues?: Array<{ issue_id: string; category: string; explanation: string }>;
  clarifications?: ClarificationRecord[];
  repayments?: {
    records: RepaymentRecord[];
    missing_evidence: RepaymentRecord[];
  };
};

export type RepaymentRecord = {
  status: 'MATCHES' | 'PARTIAL' | 'ADDITIONAL' | 'NEEDS_REVIEW' | 'UNCOMPARABLE' | 'MISSING_EVIDENCE';
  document_id?: string | null;
  related_document_id: string;
  installment_number?: number | null;
  amount?: string | null;
  expected_amount?: string | null;
  difference?: string | null;
  payment_date?: string | null;
  due_date?: string | null;
  evidence?: SourceEvidence | null;
  agreement_evidence?: SourceEvidence | null;
  reason: string;
  issue_id?: string | null;
  provenance?: {
    agreement?: { document_version: number };
    due_date_evidence?: SourceEvidence | null;
    receipt_fields?: Partial<Record<'amount' | 'installment_number' | 'payment_date' | 'status', SourceEvidence>>;
    conflicting_receipt_fields?: Record<string, SourceEvidence[]>;
  };
};

export type ClarificationChange = { kind: 'edited'; text: string } | { kind: 'shared' }
  | { kind: 'responded'; text?: string; document_id?: string };

export type ClarificationRecord = {
  id: string;
  issue_id: string;
  original_issue: {
    category: string;
    status: string;
    explanation: string;
    source: 'verification' | 'supporting_document';
    related_document_id: string;
  };
  state: 'DRAFT' | 'PENDING_RESPONSE' | 'RESPONSE_RECORDED' | 'EVIDENCE_LINKED';
  events: Array<{ id: string; kind: ClarificationChange['kind'] | 'generated'; text: string; created_at: string; document_id?: string | null }>;
};

export type SupportingResult = { document: LifecycleDocument; duplicate: boolean };
export type RequestState<T> = { data: T | null; pending: boolean; error: string };
export const emptyRequest = { data: null, pending: false, error: '' };

export const classificationLabels: Record<CostClassification, Record<Language, string>> = {
  DOCUMENT_SUPPORTED: { en: 'Document supported', hi: 'दस्तावेज़ में प्रमाण है' },
  CONDITIONAL: { en: 'Conditional', hi: 'शर्त लागू है' },
  USER_ASSUMPTION: { en: 'Your assumption', hi: 'आपकी धारणा पर आधारित' },
  ESTIMATE: { en: 'Estimate', hi: 'अनुमान' },
  INSUFFICIENT_EVIDENCE: { en: 'Insufficient evidence', hi: 'पर्याप्त प्रमाण नहीं है' },
};

export const metricTopics = ['net_disbursement', 'repayment', 'apr'] as const;
export const topicLabels: Record<CostTopic, Record<Language, string>> = {
  net_disbursement: { en: 'Net disbursement', hi: 'कटौती के बाद मिलने वाली रकम' },
  repayment: { en: 'Total repayment', hi: 'कुल भुगतान' },
  apr: { en: 'Annual percentage rate (APR)', hi: 'वार्षिक प्रतिशत दर' },
  charges: { en: 'Fees and charges', hi: 'शुल्क और कटौतियाँ' },
};

const financialLabels: Record<string, string> = {
  apr: 'APR',
  principal: 'Loan amount',
  sanctioned_amount: 'Sanctioned amount',
  disbursed_amount: 'Disbursed amount',
  net_disbursement: 'Net disbursement',
  total_repayment: 'Total repayment',
  emi: 'Monthly instalment',
  annual_rate: 'Annual interest rate',
  tenure_months: 'Tenure (months)',
  administration_fee: 'Administration fee',
  insurance_cost: 'Insurance cost',
  fixed_rate_monthly_reducing_balance: 'Fixed-rate monthly reducing balance',
  gst: 'GST',
  gst_processing_fee: 'GST on the processing fee',
  deducted_from_disbursement: 'Deducted before payout',
  paid_separately: 'Paid separately',
  financed_in_loan: 'Added to the loan balance',
  not_upfront: 'Not collected upfront',
  deducted_later: 'Deducted later',
};

export function readableLabel(value: string) {
  return financialLabels[value] ?? value.replace(/_/g, ' ').replace(/^\p{L}/u, first => first.toUpperCase());
}

const amountFormat = new Intl.NumberFormat('en-IN');
export function formatFinancialValue(value: string | null | undefined, unit?: string | null) {
  if (value == null) return 'Unknown';
  const amount = /^(-?)(\d+)(\.\d+)?$/.exec(value);
  if (amount && unit === 'INR') return `${amount[1]}₹${amountFormat.format(BigInt(amount[2]))}${amount[3] ?? ''}`;
  if (amount && unit === 'percent') return `${value}%`;
  if (amount && unit) return `${value} ${unit}`;
  return value.includes('_') ? readableLabel(value) : value;
}

function spokenValue(value: string, unit: string | null | undefined, language: Language) {
  if (unit === 'INR') return `${value} INR`;
  if (unit === 'percent') return `${value}%`;
  return language === 'hi' ? value.replace(/_/g, ' ') : readableLabel(value);
}

export function describeCosts(data: CostSnapshot, topic: CostTopic | undefined, language: Language) {
  if (topic === 'charges') {
    if (!data.charges.length) return language === 'hi' ? 'अभी किसी शुल्क का प्रमाण नहीं मिला।' : 'There are no charges in the available cost evidence.';
    const listed = data.charges.slice(0, 3).map(charge => {
      const description = charge.value == null ? '' : ` ${spokenValue(charge.value, charge.unit, language)}.`;
      return `${readableLabel(charge.category)}.${description} ${(classificationLabels[charge.classification]?.[language] || readableLabel(charge.classification))}.`;
    });
    return listed.join(' ') + (data.charges.length > 3
      ? language === 'hi' ? ' बाकी शुल्क नीचे देख सकते हैं।' : ' More charges are listed in the case.'
      : '');
  }
  return (topic ? [topic] : metricTopics).map(key => {
    const metric = data[key];
    const name = topicLabels[key][language];
    const basis = classificationLabels[metric.classification]?.[language] || readableLabel(metric.classification);
    if (metric.value == null) {
      const nextSteps = metric.missing.slice(0, topic ? 3 : 1).join(' ');
      return (language === 'hi' ? `${name}। ${basis}।` : `${name} is unknown. ${basis}.`)
        + (nextSteps ? ` ${nextSteps}` : '');
    }
    const emi = topic === 'repayment' && metric.emi != null ? spokenValue(metric.emi, metric.unit, language) : null;
    return language === 'hi' ? `${name} ${spokenValue(metric.value, metric.unit, language)}। ${basis}।${emi ? ` मासिक किस्त ${emi}।` : ''}`
      : `${name} is ${spokenValue(metric.value, metric.unit, language)}. ${basis}.${emi ? ` The monthly instalment is ${emi}.` : ''}`;
  }).join(' ');
}

export function describeLifecycle(data: CaseLifecycle, language: Language) {
  const count = data.timeline.length;
  const lastEvent = data.timeline[count - 1];
  if (!lastEvent) return language === 'hi' ? 'इस मामले में अभी समयरेखा की कोई घटना नहीं है।' : 'There are no timeline events in this case yet.';
  return language === 'hi'
    ? `इस मामले की समयरेखा में ${count} घटनाएँ हैं। आखिरी घटना। ${lastEvent.label}।`
    : `The case timeline has ${count} ${count === 1 ? 'event' : 'events'}. Latest event. ${lastEvent.label}.`;
}

export function describeCostCalculation(metric: CostMetric, language: Language) {
  const method = metric.schedule?.method ?? metric.method;
  const rounding = metric.schedule?.rounding ?? metric.rounding;
  if (!method) {
    const missing = metric.missing.map(readableLabel).join(' ');
    const intro = language === 'hi' ? 'अभी भुगतान की गणना के लिए पर्याप्त प्रमाण नहीं है।' : 'The repayment calculation needs more evidence.';
    return [intro, missing].filter(Boolean).join(' ');
  }
  const basis = classificationLabels[metric.classification]?.[language] ?? readableLabel(metric.classification);
  const intro = language === 'hi' ? 'भुगतान की गणना के लिए इस्तेमाल की गई विधि और राउंडिंग खोल दी है।' : 'The calculation details show the repayment method, inputs and rounding.';
  return `${intro} ${basis}. ${readableLabel(method)}${rounding ? `. ${readableLabel(rounding)}` : ''}`;
}

export function describeRepaymentEvidence(data: CaseLifecycle, agreementId: string, topic: RepaymentEvidenceTopic, language: Language) {
  const hi = language === 'hi';
  const records = (data.repayments?.records ?? []).filter(record => record.related_document_id === agreementId);
  const missing = (data.repayments?.missing_evidence ?? []).filter(record => record.related_document_id === agreementId);
  const differences = records.filter(record => record.status === 'PARTIAL' || record.status === 'ADDITIONAL');
  const review = records.filter(record => record.status === 'NEEDS_REVIEW' || record.status === 'UNCOMPARABLE');
  const payment = !records.length ? (hi ? 'इस समझौते के लिए अभी कोई भुगतान रसीद नहीं है।' : 'There are no payment receipts for this agreement yet.')
    : hi ? `समझौते से जुड़ी ${records.length} भुगतान रसीदें हैं।` : `This agreement has ${records.length} linked payment ${records.length === 1 ? 'receipt' : 'receipts'}.`;
  const gap = missing.length ? (hi ? `${missing.length} किस्तों के लिए तुलना योग्य रसीद चाहिए। भुगतान की स्थिति अज्ञात है।`
    : `${missing.length} ${missing.length === 1 ? 'instalment needs a comparable receipt' : 'instalments need comparable receipts'}. Payment status is unknown.`) : '';
  const issue = [...differences, ...review, ...missing].find(record => record.issue_id);
  if (topic === 'clarification') {
    const draft = data.clarifications?.find(item => item.issue_id === issue?.issue_id);
    const lastQuestion = draft ? [...draft.events].reverse().find(event => event.kind === 'edited' || event.kind === 'generated')?.text : undefined;
    if (lastQuestion) return { text: lastQuestion, target: 'clarification-requests' };
    if (!issue) return { text: '', target: 'repayment-evidence' };
    const suggested = issue.status === 'MISSING_EVIDENCE'
      ? (hi ? `किस्त ${issue.installment_number} की पूरी भुगतान रसीद भेजें या भुगतान की स्थिति लिखित में बताएं।`
        : `Please provide a completed payment receipt or confirm the payment status in writing for instalment ${issue.installment_number}.`)
      : (hi ? 'लिखित में बताएं कि इस भुगतान को किस किस्त में जोड़ा गया और राशि की गणना कैसे हुई।'
        : 'Please confirm in writing which instalment this payment applies to and how the amount was calculated.');
    const nextStep = hi ? 'सवाल का मसौदा बनाने के लिए प्रमाण के पास दिए गए बटन को चुनें।'
      : 'Select Draft a clarification question next to the repayment evidence to save a case draft.';
    return { text: `${suggested} ${nextStep}`, target: `repayment-issue-${issue.issue_id}` };
  }
  if (topic === 'difference') {
    const comparison = differences.length === 1 ? differences[0] : undefined;
    if (comparison?.amount != null && comparison.expected_amount != null) {
      const actual = spokenValue(comparison.amount, 'INR', language);
      const expected = spokenValue(comparison.expected_amount, 'INR', language);
      const row = comparison.installment_number;
      const message = hi ? `किस्त ${row} के लिए रसीद में ${actual} है। अनुसूची में ${expected} है। कारण की पुष्टि के लिए लिखित स्पष्टीकरण चाहिए।`
        : `The receipt for instalment ${row} records ${actual} and the schedule expects ${expected}. Ask for written clarification to verify the reason for the difference.`;
      return { text: message, target: comparison.issue_id ? `repayment-issue-${comparison.issue_id}` : 'repayment-evidence' };
    }
    const summary = differences.length ? (hi ? `${differences.length} रसीदों की राशि अनुसूची से अलग है। किस्त और रसीद की तारीख देखें।`
      : `${differences.length} receipts show an amount different from the schedule. Check the instalment and receipt date in Repayment evidence.`)
      : review.length ? (hi ? 'रसीदों की तुलना के लिए और जानकारी चाहिए।' : 'The receipts need more evidence before a payment difference can be verified.')
      : records.length ? (hi ? 'तुलना योग्य रसीदों में अनुसूची से कोई अंतर नहीं मिला।' : 'The comparable receipts match the scheduled amounts.') : payment;
    return { text: summary, target: 'repayment-evidence' };
  }
  if (topic === 'needed') {
    const receiptEvidence = hi ? 'ऐसी रसीद जोड़ें जिसमें किस्त नंबर, भुगतान राशि और भुगतान पूरा होने की पुष्टि साफ़ दिखे।'
      : 'Add a receipt that shows the instalment number, payment amount and confirmation that the payment was completed.';
    const showReceiptHelp = !records.length || review.length > 0 || missing.length > 0;
    return { text: [payment, gap, showReceiptHelp ? receiptEvidence : ''].filter(Boolean).join(' '),
      target: missing.length ? 'missing-repayment-evidence' : 'repayment-evidence' };
  }
  return { text: [payment, gap].filter(Boolean).join(' '), target: 'repayment-evidence' };
}
