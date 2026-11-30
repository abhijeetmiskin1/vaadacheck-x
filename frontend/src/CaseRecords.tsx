import { useState, type FormEvent, type ReactNode } from 'react';
import { ClarificationRecords } from './ClarificationRecords';
import { Calculator, ChevronDown, FileText, History, Upload } from 'lucide-react';
import {
  classificationLabels,
  formatFinancialValue,
  metricTopics,
  readableLabel,
  relationships,
  sourceTypes,
  sourceRelationships,
  topicLabels,
  type CaseCosts,
  type CaseLifecycle,
  type Charge,
  type ClarificationChange,
  type ClarificationRecord,
  type CostMetric,
  type CostScenario,
  type LifecycleDocument,
  type FeeCollection,
  type RepaymentRecord,
  type RequestState,
  type ScenarioRequest,
  type SourceEvidence,
  type SupportingInput,
  type SupportingResult,
} from './caseDetails';

type ActiveAgreement = { id: string; name: string; pages: readonly unknown[] };
type SourceLink = (documentId?: string | null, page?: number) => string | undefined;

function EvidenceCitation({ evidence, link, fallbackId, label }: {
  evidence: SourceEvidence;
  link: SourceLink;
  fallbackId?: string | null;
  label?: string;
}) {
  const href = link(evidence.document_id || fallbackId, evidence.page);
  return <blockquote className="record-evidence">
    <p>“{evidence.text}”</p>
    {href
      ? <a className="text-button" href={href} target="_blank" rel="noopener noreferrer">{label ?? 'Open original'} · Page {evidence.page}</a>
      : <small>Page {evidence.page}</small>}
  </blockquote>;
}

function DetailStatus<T>({ state, onRetry }: { state: RequestState<T>; onRetry?: () => void }) {
  return <>
    {state.pending && <p className="helper" role="status">Loading…</p>}
    {state.error && <div className="record-error" role="alert">
      <p>{state.error}</p>{onRetry && <button className="text-button" type="button" onClick={onRetry}>Try again</button>}
    </div>}
  </>;
}

function CostBasis({ value }: { value: CostMetric['classification'] }) {
  return <span className="cost-basis" data-basis={value}>{classificationLabels[value]?.en || readableLabel(value)}</span>;
}

function CostInputValue({ value }: { value: unknown }) {
  if (Array.isArray(value)) return <ul>{value.map((item, index) => <li key={index}><CostInputValue value={item}/></li>)}</ul>;
  if (value && typeof value === 'object') {
    return <dl className="cost-inputs">{Object.entries(value).filter(([, item]) => item != null).map(([name, item]) =>
      <div key={name}><dt>{readableLabel(name)}</dt><dd><CostInputValue value={item}/></dd></div>
    )}</dl>;
  }
  return typeof value === 'string' ? <>{value.includes('_') ? readableLabel(value) : value}</> : <>{value == null ? 'Unknown' : String(value)}</>;
}

function CostMetricCard({ topic, metric, scenario = false }: { topic: typeof metricTopics[number]; metric: CostMetric; scenario?: boolean }) {
  const hasInputs = Boolean(metric.inputs && typeof metric.inputs === 'object' && Object.keys(metric.inputs).length > 0);
  return <article className="cost-metric" id={scenario ? undefined : `cost-${topic}`} tabIndex={scenario ? undefined : -1}>
    <h3>{topicLabels[topic].en}</h3>
    <p className="cost-value">{formatFinancialValue(metric.value, metric.unit)}</p>
    <CostBasis value={metric.classification}/>
    {metric.emi != null && <p className="helper">Monthly instalment <b>{formatFinancialValue(metric.emi, 'INR')}</b></p>}
    {metric.interest != null && <p className="helper">Total interest <b>{formatFinancialValue(metric.interest, 'INR')}</b></p>}
    <details className="record-disclosure" id={topic === 'repayment' ? `cost-calculation-repayment${scenario ? '-scenario' : ''}` : undefined}>
      <summary>Calculation details <ChevronDown size={15} aria-hidden="true"/></summary>
      {metric.method && <p>{readableLabel(metric.method)}</p>}
      {!!metric.missing.length && <><h4>Evidence needed</h4><ul>{metric.missing.map(item => <li key={item}>{readableLabel(item)}</li>)}</ul></>}
      {!!metric.assumptions.length && <><h4>Assumptions</h4><ul>{metric.assumptions.map(item => <li key={item}>{readableLabel(item)}</li>)}</ul></>}
      {hasInputs && <><h4>Inputs</h4><CostInputValue value={metric.inputs}/></>}
      {metric.rounding && <><h4>Rounding</h4><p>{readableLabel(metric.rounding)}</p></>}
    </details>
  </article>;
}

function ChargeList({ charges, agreementLink }: { charges: readonly Charge[]; agreementLink: SourceLink }) {
  if (!charges.length) return <p className="helper">No itemized charges were found in the available evidence.</p>;
  return <div className="record-rows">
    {charges.map((charge, index) => <article key={`${charge.category}-${index}`} className="record-row">
      <div className="finding-top"><h3>{readableLabel(charge.category)}</h3><CostBasis value={charge.classification}/></div>
      <p className="record-meta">
        <strong>{formatFinancialValue(charge.value, charge.unit)}</strong>
        {charge.collection && <span>{readableLabel(charge.collection)}</span>}
        {charge.timing && <span>{readableLabel(charge.timing)}</span>}
      </p>
      {charge.condition && <p className="helper">{readableLabel(charge.condition)}</p>}
      {charge.evidence && <EvidenceCitation evidence={charge.evidence} link={agreementLink}/>}
    </article>)}
  </div>;
}

const collectionChoices: FeeCollection[] = [
  'deducted_from_disbursement', 'paid_separately', 'financed_in_loan', 'deducted_later', 'not_upfront',
];

function RepaymentSchedule({ metric, agreementLink, scenario = false }: { metric: CostMetric; agreementLink: SourceLink; scenario?: boolean }) {
  const schedule = metric.schedule;
  const title = scenario ? 'Scenario repayment schedule' : 'Repayment schedule';
  return <details className="record-disclosure record-form" id={scenario ? 'scenario-repayment-schedule' : 'repayment-schedule'}>
    <summary>{title} <ChevronDown size={16} aria-hidden="true"/></summary>
    {schedule ? <>
      <div className="schedule-summary">
        <CostBasis value={schedule.classification}/>
        <span>{schedule.installments.length} monthly instalments</span>
        <span>Scheduled payments <strong>{formatFinancialValue(schedule.total_amount, 'INR')}</strong></span>
        <span>Scheduled interest <strong>{formatFinancialValue(schedule.total_interest, 'INR')}</strong></span>
      </div>
      <p className="helper">{readableLabel(schedule.method)}. {readableLabel(schedule.rounding)}</p>
      <div className="schedule-scroll" tabIndex={0} role="region" aria-label={title}>
        <table className="schedule-table" aria-label={title}>
          <thead><tr>
            <th scope="col">Instalment</th><th scope="col">Due date</th><th scope="col">Payment</th>
            <th scope="col">Principal</th><th scope="col">Interest</th><th scope="col">Principal remaining</th>
          </tr></thead>
          <tbody>{schedule.installments.map(row => {
            const source = schedule.inputs?.[`installment_due_date_${row.number}`]?.evidence;
            const href = source && agreementLink(source.document_id, source.page);
            return <tr key={row.number}>
              <th scope="row">{row.number}</th>
              <td>{row.due_date ? <time dateTime={row.due_date}>{row.due_date}</time> : 'Unknown'}
                {href && <a className="schedule-source" aria-label={`Open agreement evidence for instalment ${row.number} due date, page ${source.page}`} href={href} target="_blank" rel="noopener noreferrer">Page {source.page}</a>}</td>
              <td>{formatFinancialValue(row.amount, 'INR')}</td>
              <td>{formatFinancialValue(row.principal, 'INR')}</td>
              <td>{formatFinancialValue(row.interest, 'INR')}</td>
              <td>{formatFinancialValue(row.outstanding_principal, 'INR')}</td>
            </tr>;
          })}</tbody>
        </table>
      </div>
    </> : <>
      <CostBasis value="INSUFFICIENT_EVIDENCE"/>
      <p className="helper">A repayment schedule is unavailable. Check the calculation details for the terms needed.</p>
      {!!metric.missing.length && <ul>{metric.missing.map(item => <li key={item}>{readableLabel(item)}</li>)}</ul>}
    </>}
  </details>;
}

const scenarioAmounts = [
  { field: 'principal', label: 'Loan amount (₹)', pattern: String.raw`[0-9]+(\.[0-9]{1,2})?`, detail: 'Includes fees financed in the loan.' },
  { field: 'annual_rate', label: 'Annual interest rate (%)', pattern: String.raw`[0-9]+(\.[0-9]+)?` },
  { field: 'tenure_months', label: 'Tenure (months)', pattern: '[0-9]+', inputMode: 'numeric', maxLength: 3 },
  { field: 'processing_fee', label: 'Processing fee (₹)', pattern: String.raw`[0-9]+(\.[0-9]{1,2})?` },
  { field: 'administration_fee', label: 'Administration fee (₹)', pattern: String.raw`[0-9]+(\.[0-9]{1,2})?` },
  { field: 'insurance_cost', label: 'Insurance cost (₹)', pattern: String.raw`[0-9]+(\.[0-9]{1,2})?` },
] as const;

const scenarioCollections = [
  { field: 'collection', label: 'How the processing fee is collected' },
  { field: 'administration_collection', label: 'How the administration fee is collected' },
  { field: 'insurance_collection', label: 'How the insurance cost is collected' },
] as const;

function ScenarioForm({ state, disabled, run, clear, agreementLink }: {
  state: RequestState<CostScenario>;
  disabled: boolean;
  run: (input: ScenarioRequest) => void;
  clear: () => void;
  agreementLink: SourceLink;
}) {
  const [changes, setChanges] = useState<ScenarioRequest>({});
  const hasChanges = Object.values(changes).some(Boolean);
  function update<K extends keyof ScenarioRequest>(key: K, value: ScenarioRequest[K]) {
    setChanges(previous => ({ ...previous, [key]: value }));
    if (state.data || state.pending || state.error) clear();
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (disabled || state.pending || !hasChanges) return;
    run(changes);
  }
  function reset() {
    setChanges({});
    clear();
  }
  const result = state.data;
  return <details className="record-disclosure record-form" id="cost-scenario">
    <summary>Test a what-if scenario <ChevronDown size={16} aria-hidden="true"/></summary>
    <p className="helper">Enter the terms you want to test. Blank fields use the agreement evidence.</p>
    <form onSubmit={submit}>
      <div className="record-fields scenario-fields">
        {scenarioAmounts.map(({ field, label, pattern, ...options }) => <label key={field}>
          {label}<input inputMode={'inputMode' in options ? options.inputMode : 'decimal'} placeholder="Keep current evidence"
            value={changes[field] ?? ''} pattern={pattern} maxLength={'maxLength' in options ? options.maxLength : 22}
            onChange={event => update(field, event.target.value.trim() || undefined)}/>
          {'detail' in options && <small className="helper">{options.detail}</small>}
        </label>)}
        {scenarioCollections.map(({ field, label }) => <label key={field}>
          {label}<select value={changes[field] ?? ''} onChange={event => update(field, (event.target.value || undefined) as FeeCollection | undefined)}>
            <option value="">Keep current evidence</option>
            {collectionChoices.map(value => <option key={value} value={value}>{readableLabel(value)}</option>)}
          </select>
        </label>)}
        <label>Insurance<select value={changes.insurance ?? ''} onChange={event => update('insurance', (event.target.value || undefined) as ScenarioRequest['insurance'])}>
          <option value="">Keep current evidence</option>
          <option value="optional">Optional</option><option value="required">Required</option>
        </select></label>
      </div>
      <div className="scenario-actions">
        <button className="primary" type="submit" disabled={disabled || state.pending || !hasChanges}>Calculate scenario</button>
        {hasChanges && <button className="quiet-button" type="button" disabled={disabled} onClick={reset}>Reset to agreement</button>}
      </div>
    </form>
    <DetailStatus state={state}/>
    {result && <div className="scenario-result" aria-label="Scenario results">
      <div className="finding-top"><h3>Scenario results</h3><CostBasis value={result.classification}/></div>
      {!!result.assumptions.length && <ul>{result.assumptions.map(item => <li key={item}>{readableLabel(item)}</li>)}</ul>}
      <div className="cost-ledger">{metricTopics.map(topic => <CostMetricCard key={topic} topic={topic} metric={result[topic]} scenario/>)}</div>
      <RepaymentSchedule metric={result.repayment} agreementLink={agreementLink} scenario/>
      {!!result.charges.length && <details className="record-disclosure">
        <summary>Scenario fees and charges <ChevronDown size={15} aria-hidden="true"/></summary>
        <ChargeList charges={result.charges} agreementLink={agreementLink}/>
      </details>}
    </div>}
  </details>;
}

export function CostPanel({ agreement, costs, scenario, disabled, agreementLink, reload, runScenario, clearScenario }: {
  agreement: ActiveAgreement | null;
  costs: RequestState<CaseCosts>;
  scenario: RequestState<CostScenario>;
  disabled: boolean;
  agreementLink: SourceLink;
  reload: () => void;
  runScenario: (input: ScenarioRequest) => void;
  clearScenario: () => void;
}) {
  const data = costs.data;
  return <section className="panel case-record-panel" id="costs" aria-labelledby="costs-title">
    <div className="panel-head">
      <div className="icon-box"><Calculator size={20} aria-hidden="true"/></div>
      <div><h2 id="costs-title" tabIndex={-1}>Costs and consequences</h2><p>Review what the agreement supports about what you receive and repay.</p></div>
    </div>
    {!agreement ? <p className="helper">Add an agreement to check its costs.</p> : <>
      <DetailStatus state={costs} onRetry={reload}/>
      {data && <>
        <div className="cost-ledger">{metricTopics.map(topic => <CostMetricCard key={topic} metric={data[topic]} topic={topic}/>)}</div>
        <RepaymentSchedule metric={data.repayment} agreementLink={agreementLink}/>
        <details className="record-disclosure record-form" id="cost-charges">
          <summary>Fees and charges <ChevronDown size={16} aria-hidden="true"/></summary>
          <ChargeList charges={data.charges} agreementLink={agreementLink}/>
        </details>
        {!!data.known_terms.length && <details className="record-disclosure record-form">
          <summary>Terms found in the agreement <ChevronDown size={16} aria-hidden="true"/></summary>
          <div className="record-rows">{data.known_terms.map((term, index) => <article key={`${term.key}-${index}`} className="record-row">
            <div className="finding-top"><h3>{readableLabel(term.key)}</h3><strong>{formatFinancialValue(term.value, term.unit)}</strong></div>
            <p className="record-meta">{[term.collection_method, term.timing, term.condition].filter((item): item is string => Boolean(item)).map((item, index) => <span key={index}>{readableLabel(item)}</span>)}</p>
            {term.evidence && <EvidenceCitation evidence={term.evidence} link={agreementLink} fallbackId={agreement.id}/>}
          </article>)}</div>
        </details>}
      </>}
      <ScenarioForm state={scenario} disabled={disabled} run={runScenario} clear={clearScenario} agreementLink={agreementLink}/>
    </>}
  </section>;
}

const comparisonLabels: Record<string, string> = {
  MATCHES: 'Matches', DIFFERS: 'Differs', CONDITIONAL: 'Conditional', MISSING: 'Missing extracted term',
  NEEDS_REVIEW: 'Needs review', OBSERVED: 'Recorded', UNEXPLAINED_DIFFERENCE: 'Unexplained difference',
};

function SupportingForm({ agreement, state, disabled, attach }: {
  agreement: ActiveAgreement;
  state: RequestState<SupportingResult>;
  disabled: boolean;
  attach: (input: SupportingInput) => Promise<boolean>;
}) {
  const [file, setFile] = useState<File>();
  const [sourceType, setSourceType] = useState<SupportingInput['sourceType']>();
  const [relationship, setRelationship] = useState<SupportingInput['relationship']>();
  const [confirmed, setConfirmed] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const canAdd = !disabled && !submitting && !state.pending && !!(file && sourceType && relationship && confirmed);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canAdd || !file || !sourceType || !relationship || !confirmed) return;
    const form = event.currentTarget;
    setSubmitted(true);
    setSubmitting(true);
    try {
      if (await attach({ file, sourceType, relationship, confirmed })) {
        const picker = form.querySelector<HTMLInputElement>('input[type="file"]');
        if (picker) picker.value = '';
        setFile(undefined);
        setConfirmed(false);
      }
    } finally {
      setSubmitting(false);
    }
  }
  function edit() {
    setConfirmed(false);
    setSubmitted(false);
  }
  return <details className="record-disclosure record-form" id="add-supporting-document">
    <summary><span><Upload size={17} aria-hidden="true"/> Add a supporting document</span><ChevronDown size={16} aria-hidden="true"/></summary>
    <p className="helper">Attach a disclosure, sanction letter, disbursement receipt, payment receipt, or written clarification to <strong>{agreement.name}</strong>.</p>
    <form onSubmit={submit} className="supporting-form" aria-busy={submitting}>
      <div className="record-fields">
        <label>Source type<select required disabled={submitting} value={sourceType ?? ''} onChange={event => { edit(); setSourceType(event.target.value as SupportingInput['sourceType']); setRelationship(undefined); }}>
          <option value="">Choose source type</option>
          {Object.entries(sourceTypes).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        <label>Relationship to the agreement<select required disabled={submitting || !sourceType} value={relationship ?? ''} onChange={event => { edit(); setRelationship(event.target.value as SupportingInput['relationship']); }}>
          <option value="">Choose a relationship</option>
          {sourceType && <option value={sourceRelationships[sourceType]}>{relationships[sourceRelationships[sourceType]]}</option>}
        </select></label>
        <label>Supporting file<input type="file" required disabled={submitting} accept="application/pdf,image/jpeg,image/png,.pdf,.jpg,.jpeg,.png" onChange={event => { edit(); setFile(event.target.files?.[0]); }}/></label>
      </div>
      {sourceType === 'payment_receipt' && <p className="helper">For comparison, the receipt needs the instalment number, payment amount and confirmation that the payment was completed.</p>}
      <label className="supporting-confirmation"><input type="checkbox" checked={confirmed} disabled={submitting || !file || !sourceType || !relationship} onChange={event => setConfirmed(event.target.checked)}/> I confirm the source type and its relationship to this agreement.</label>
      <button className="primary" type="submit" disabled={!canAdd}>Add supporting document</button>
    </form>
    {submitted && <DetailStatus state={state}/>}
    {submitted && state.data && <p className="record-success" role="status">
      {state.data.duplicate ? `${state.data.document.name} is already attached.` : `${state.data.document.name} was added as a supporting document.`}
    </p>}
  </details>;
}

function DocumentRow({ document, href, priorAgreement }: {
  document: LifecycleDocument;
  href: string;
  priorAgreement?: boolean;
}) {
  return <li><FileText size={17} aria-hidden="true"/><div>
    <strong>{document.name}</strong>
    <div className="record-meta">
      <span>{sourceTypes[document.source_type as keyof typeof sourceTypes] || readableLabel(document.source_type)}</span>
      {document.relationship && <span>{relationships[document.relationship as keyof typeof relationships] || readableLabel(document.relationship)}</span>}
      <span>{document.page_count} {document.page_count === 1 ? 'page' : 'pages'}</span>
      {priorAgreement && <span>Linked to a previous agreement</span>}
    </div>
    <a className="text-button" href={href} target="_blank" rel="noopener noreferrer">Open original</a>
  </div></li>;
}

const eventDateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

const repaymentStatus = {
  MATCHES: 'Matches scheduled amount', PARTIAL: 'Partial payment', ADDITIONAL: 'Additional payment',
  NEEDS_REVIEW: 'Needs review', UNCOMPARABLE: 'Schedule unavailable', MISSING_EVIDENCE: 'Evidence needed',
};

function RepaymentEvidence({ repayments, documents, agreementId, agreementLink, supportingLink, clarificationButton }: {
  repayments: NonNullable<CaseLifecycle['repayments']>;
  documents: LifecycleDocument[];
  agreementId?: string;
  agreementLink: SourceLink;
  supportingLink: (documentId: string, page?: number) => string;
  clarificationButton: (id: string) => ReactNode;
}) {
  function recordRow(record: RepaymentRecord, index: number) {
    const receipt = documents.find(document => document.id === record.document_id);
    const title = record.installment_number != null ? `Instalment ${record.installment_number}` : 'Payment receipt';
    const conflicting = record.provenance?.conflicting_receipt_fields ?? {};
    const receiptCitations = Object.entries(record.provenance?.receipt_fields ?? {}).flatMap(([field, citation]) =>
      (conflicting[field] ?? [citation]).filter(item => Boolean(item?.text)).map(item => ({ field, citation: item })));
    const receiptLabels: Record<string, string> = { amount: 'Open receipt amount', installment_number: 'Open receipt instalment', payment_date: 'Open receipt date', status: 'Open receipt status' };
    const version = record.provenance?.agreement?.document_version;
    const receiptLink: SourceLink = (id, page) => {
      const documentId = id || record.document_id;
      return documentId ? supportingLink(documentId, page) : undefined;
    };
    return <article className="record-row" key={`${record.document_id ?? record.related_document_id}-${record.installment_number ?? index}`} id={record.issue_id ? `repayment-issue-${record.issue_id}` : undefined} tabIndex={record.issue_id ? -1 : undefined}>
      <div className="finding-top"><h3>{title}</h3><span className="status" data-comparison={record.status}>{repaymentStatus[record.status] || readableLabel(record.status)}</span></div>
      <p className="helper">{record.reason}</p>
      <dl className="repayment-values">
        <div><dt>Expected payment</dt><dd>{formatFinancialValue(record.expected_amount, 'INR')}</dd></div>
        <div><dt>Recorded payment</dt><dd>{formatFinancialValue(record.amount, 'INR')}</dd></div>
        {record.difference != null && <div><dt>Recorded minus expected</dt><dd>{formatFinancialValue(record.difference, 'INR')}</dd></div>}
      </dl>
      <p className="record-meta">
        {record.related_document_id !== agreementId && <span>{version ? `Linked to agreement version ${version}` : 'Linked to a previous agreement'}</span>}
        {record.due_date && <span>Due <time dateTime={record.due_date}>{record.due_date}</time></span>}
        {record.payment_date && <span>Paid <time dateTime={record.payment_date}>{record.payment_date}</time></span>}
        {receipt && <a className="text-button" href={supportingLink(receipt.id)} target="_blank" rel="noopener noreferrer">Open {receipt.name}</a>}
      </p>
      {record.agreement_evidence && <EvidenceCitation evidence={record.agreement_evidence} link={agreementLink} fallbackId={record.related_document_id} label="Open agreement terms"/>}
      {record.provenance?.due_date_evidence && <EvidenceCitation evidence={record.provenance.due_date_evidence} link={agreementLink} fallbackId={record.related_document_id} label="Open agreement due date"/>}
      {receiptCitations.map(({ field, citation }, index) => <EvidenceCitation key={`${field}-${index}`} evidence={citation} link={receiptLink} label={receiptLabels[field] || 'Open receipt evidence'}/>)}
      {!receiptCitations.length && record.evidence && <EvidenceCitation evidence={record.evidence} link={receiptLink} label="Open receipt evidence"/>}
      {record.issue_id && clarificationButton(record.issue_id)}
    </article>;
  }
  return <details className="record-disclosure record-form" id="repayment-evidence">
    <summary>Repayment evidence <ChevronDown size={16} aria-hidden="true"/></summary>
    {repayments.records.length ? <div className="record-rows">{repayments.records.map(recordRow)}</div>
      : <p className="helper">No payment receipts have been attached. Add a payment receipt to record what was paid.</p>}
    {!!repayments.missing_evidence.length && <details className="record-disclosure" id="missing-repayment-evidence">
      <summary>Instalments with no comparable receipt ({repayments.missing_evidence.length}) <ChevronDown size={15} aria-hidden="true"/></summary>
      <p className="helper">These entries flag gaps in the case evidence. Payment status is unknown.</p>
      <div className="record-rows">{repayments.missing_evidence.map(recordRow)}</div>
    </details>}
    {agreementId && <button className="text-button" type="button" onClick={() => {
      const form = document.getElementById('add-supporting-document');
      if (form instanceof HTMLDetailsElement) {
        form.open = true;
        form.querySelector('summary')?.focus();
      }
    }}>Add a payment receipt</button>}
  </details>;
}

export function LifecyclePanel({
  agreement, lifecycle, supporting, clarification, disabled, agreementLink, supportingLink, reload, attach,
  seedClarification, changeClarification, clarificationExport, children,
}: {
  agreement: ActiveAgreement | null;
  lifecycle: RequestState<CaseLifecycle>;
  supporting: RequestState<SupportingResult>;
  clarification: RequestState<ClarificationRecord>;
  disabled: boolean;
  agreementLink: SourceLink;
  supportingLink: (documentId: string, page?: number) => string;
  reload: () => void;
  attach: (input: SupportingInput) => Promise<boolean>;
  seedClarification: (id: string) => void;
  changeClarification: (id: string, event: ClarificationChange) => Promise<boolean>;
  clarificationExport: (id: string) => string;
  children?: ReactNode;
}) {
  const data = lifecycle.data;
  const records = data?.clarifications ?? [];
  const canChange = !disabled && !clarification.pending;
  function clarificationButton(issueId: string) {
    const tracked = records.some(record => record.issue_id === issueId);
    return <button className="text-button" type="button" disabled={!canChange} onClick={() => seedClarification(issueId)}>
      {tracked ? 'View clarification request' : 'Draft a clarification question'}
    </button>;
  }
  return <section className="panel case-record-panel" id="documents-timeline" aria-labelledby="documents-timeline-title">
    <div className="panel-head">
      <div className="icon-box"><History size={20} aria-hidden="true"/></div>
      <div><h2 id="documents-timeline-title" tabIndex={-1}>Documents and timeline</h2><p>See which documents are on file and when they were added.</p></div>
    </div>
    <DetailStatus state={lifecycle} onRetry={reload}/>
    {(agreement || Boolean(data?.documents.length || data?.timeline.length)) && <div className="case-record-grid">
      <div>
        <h3>Case documents</h3>
        <ul className="source-list">
          {agreement && <li><FileText size={17} aria-hidden="true"/><div>
            <strong>{agreement.name}</strong>
            <div className="record-meta"><span>Current agreement</span><span>{agreement.pages.length} {agreement.pages.length === 1 ? 'page' : 'pages'}</span></div>
            <a className="text-button" href={agreementLink(agreement.id)} target="_blank" rel="noopener noreferrer">Open original</a>
          </div></li>}
          {data?.documents.map(document => <DocumentRow key={document.id} document={document} href={supportingLink(document.id)} priorAgreement={!!agreement && document.related_document_id !== agreement.id}/>)}
        </ul>
      </div>
      <div>
        <h3>Timeline</h3>
        <ol className="record-timeline">
          {data?.timeline.map((event, index) => {
            const date = new Date(event.created_at);
            const original = event.document_id && (data.documents.some(item => item.id === event.document_id)
              ? supportingLink(event.document_id)
              : agreementLink(event.document_id));
            return <li key={`${event.kind}-${event.document_id ?? ''}-${index}`}>
              <strong>{event.label}</strong>
              {Number.isFinite(date.getTime()) && <time dateTime={event.created_at}>{eventDateFormat.format(date)}</time>}
              {original && event.document_id !== agreement?.id && <a className="text-button" href={original} target="_blank" rel="noopener noreferrer">Open timeline document</a>}
            </li>;
          })}
        </ol>
        {data && data.timeline.length === 0 && <p className="helper">No events recorded yet.</p>}
      </div>
    </div>}
    {!agreement && data?.timeline.length === 0 && <p className="helper">Add an agreement to begin your document record.</p>}
    {!!data?.warning_issues?.length ? <ul className="record-warning">{data.warning_issues.map(warning => <li key={warning.issue_id}>
      <p>{warning.explanation}</p>{warning.category !== 'unavailable_agreement' && clarificationButton(warning.issue_id)}
    </li>)}</ul> : !!data?.warnings?.length && <ul className="record-warning">{data.warnings.map(warning => <li key={warning}>{warning}</li>)}</ul>}
    {!!data?.comparisons.length && <details className="record-disclosure record-form" open>
      <summary>What supporting documents show <ChevronDown size={16} aria-hidden="true"/></summary>
      <div className="record-rows">{data.comparisons.map((item, index) => <article className="record-row" key={`${item.document_id}-${item.category}-${index}`}>
        <div className="finding-top"><h3>{readableLabel(item.category)}</h3><span className="status" data-comparison={item.status}>{comparisonLabels[item.status] || readableLabel(item.status)}</span></div>
        <p className="helper">{item.explanation}</p>
        {item.difference != null && <p className="helper"><strong>{formatFinancialValue(item.difference, item.unit)}</strong> difference{item.comparison_category && ` in ${readableLabel(item.comparison_category).toLowerCase()}`}</p>}
        <div className="record-comparison">
          <div><small>Related agreement</small><strong>{formatFinancialValue(item.agreement_value, item.agreement_unit ?? item.unit)}</strong>
            {item.agreement_condition && <p className="helper">{item.agreement_condition}</p>}
            {item.agreement_evidence && <EvidenceCitation evidence={item.agreement_evidence} link={agreementLink} fallbackId={item.related_document_id}/>}
          </div>
          <div><small>Supporting document</small><strong>{formatFinancialValue(item.supporting_value, item.supporting_unit ?? item.unit)}</strong>
            {item.supporting_condition && <p className="helper">{item.supporting_condition}</p>}
            {item.evidence && <EvidenceCitation evidence={item.evidence} link={(id, page) => supportingLink(id || item.document_id, page)}/>}
          </div>
        </div>
        {item.issue_id && clarificationButton(item.issue_id)}
      </article>)}</div>
    </details>}
    {data?.repayments && (agreement || data.repayments.records.length > 0) && <RepaymentEvidence repayments={data.repayments} documents={data.documents} agreementId={agreement?.id} agreementLink={agreementLink}
      supportingLink={supportingLink} clarificationButton={clarificationButton}/>}
    <ClarificationRecords records={records} state={clarification} documents={data?.documents ?? []}
      disabled={!canChange} change={changeClarification} exportUrl={clarificationExport} supportingLink={supportingLink}/>
    {agreement && <SupportingForm agreement={agreement} state={supporting} disabled={disabled} attach={attach}/>}
    {children}
  </section>;
}
