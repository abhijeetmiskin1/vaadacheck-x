import type { CostTopic } from './voiceguide';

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

export type ScenarioRequest = {
  processing_fee?: string;
  collection?: 'deducted_from_disbursement' | 'paid_separately' | 'financed_in_loan' | 'not_upfront';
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

export function describeCosts(data: CaseCosts, topic: CostTopic | undefined, language: Language) {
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
    return language === 'hi' ? `${name} ${spokenValue(metric.value, metric.unit, language)}। ${basis}।`
      : `${name} is ${spokenValue(metric.value, metric.unit, language)}. ${basis}.`;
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
