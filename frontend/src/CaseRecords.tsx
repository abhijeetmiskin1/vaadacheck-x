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
    <details className="record-disclosure">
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

const collectionChoices = ['deducted_from_disbursement', 'paid_separately', 'financed_in_loan', 'not_upfront'] as const;

function ScenarioForm({ state, disabled, run, agreementLink }: {
  state: RequestState<CostScenario>;
  disabled: boolean;
  run: (input: ScenarioRequest) => void;
  agreementLink: SourceLink;
}) {
  const [fee, setFee] = useState('');
  const [collection, setCollection] = useState<ScenarioRequest['collection']>();
  const [insurance, setInsurance] = useState<ScenarioRequest['insurance']>();
  const [showResult, setShowResult] = useState(false);
  function submit(event: FormEvent) {
    event.preventDefault();
    const feeValue = fee.trim();
    if (disabled || state.pending || (!feeValue && !collection && !insurance)) return;
    setShowResult(true);
    run({ processing_fee: feeValue || undefined, collection, insurance });
  }
  const result = showResult ? state.data : null;
  return <details className="record-disclosure record-form" id="cost-scenario">
    <summary>Test a what-if scenario <ChevronDown size={16} aria-hidden="true"/></summary>
    <p className="helper">Choose one or more assumptions to calculate a separate scenario.</p>
    <form className="record-fields" onSubmit={submit} onChange={() => setShowResult(false)}>
      <label>Processing fee (₹)<input inputMode="decimal" placeholder="Keep current evidence" value={fee} pattern="[0-9]+(\.[0-9]{1,2})?" onChange={event => setFee(event.target.value)}/></label>
      <label>How the fee is collected<select value={collection ?? ''} onChange={event => setCollection((event.target.value || undefined) as ScenarioRequest['collection'])}>
        <option value="">Keep current evidence</option>
        {collectionChoices.map(value => <option key={value} value={value}>{readableLabel(value)}</option>)}
      </select></label>
      <label>Insurance<select value={insurance ?? ''} onChange={event => setInsurance((event.target.value || undefined) as ScenarioRequest['insurance'])}>
        <option value="">Keep current evidence</option>
        <option value="optional">Optional</option><option value="required">Required</option>
      </select></label>
      <button className="primary" type="submit" disabled={disabled || state.pending || (!fee.trim() && !collection && !insurance)}>Calculate scenario</button>
    </form>
    {showResult && <DetailStatus state={state}/>}
    {result && <div className="scenario-result" aria-label="Scenario results">
      <div className="finding-top"><h3>Scenario results</h3><CostBasis value={result.classification}/></div>
      {!!result.assumptions.length && <ul>{result.assumptions.map(item => <li key={item}>{readableLabel(item)}</li>)}</ul>}
      <div className="cost-ledger">{metricTopics.map(topic => <CostMetricCard key={topic} topic={topic} metric={result[topic]} scenario/>)}</div>
      {!!result.charges.length && <details className="record-disclosure">
        <summary>Scenario fees and charges <ChevronDown size={15} aria-hidden="true"/></summary>
        <ChargeList charges={result.charges} agreementLink={agreementLink}/>
      </details>}
    </div>}
  </details>;
}

export function CostPanel({ agreement, costs, scenario, disabled, agreementLink, reload, runScenario }: {
  agreement: ActiveAgreement | null;
  costs: RequestState<CaseCosts>;
  scenario: RequestState<CostScenario>;
  disabled: boolean;
  agreementLink: SourceLink;
  reload: () => void;
  runScenario: (input: ScenarioRequest) => void;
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
      <ScenarioForm state={scenario} disabled={disabled} run={runScenario} agreementLink={agreementLink}/>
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
  const canAdd = !disabled && !state.pending && !!(file && sourceType && relationship && confirmed);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canAdd || !file || !sourceType || !relationship || !confirmed) return;
    const form = event.currentTarget;
    setSubmitted(true);
    if (await attach({ file, sourceType, relationship, confirmed })) {
      setFile(undefined);
      setConfirmed(false);
      form.reset();
    }
  }
  function edit() {
    setConfirmed(false);
    setSubmitted(false);
  }
  return <details className="record-disclosure record-form" id="add-supporting-document">
    <summary><span><Upload size={17} aria-hidden="true"/> Add a supporting document</span><ChevronDown size={16} aria-hidden="true"/></summary>
    <p className="helper">Attach a disclosure, sanction letter, receipt, or written clarification to <strong>{agreement.name}</strong>.</p>
    <form onSubmit={submit} className="supporting-form">
      <div className="record-fields">
        <label>Source type<select required value={sourceType ?? ''} onChange={event => { edit(); setSourceType(event.target.value as SupportingInput['sourceType']); setRelationship(undefined); }}>
          <option value="">Choose source type</option>
          {Object.entries(sourceTypes).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        <label>Relationship to the agreement<select required disabled={!sourceType} value={relationship ?? ''} onChange={event => { edit(); setRelationship(event.target.value as SupportingInput['relationship']); }}>
          <option value="">Choose a relationship</option>
          {sourceType && <option value={sourceRelationships[sourceType]}>{relationships[sourceRelationships[sourceType]]}</option>}
        </select></label>
        <label>Supporting file<input type="file" required accept="application/pdf,image/jpeg,image/png,.pdf,.jpg,.jpeg,.png" onChange={event => { edit(); setFile(event.target.files?.[0]); }}/></label>
      </div>
      <label className="supporting-confirmation"><input type="checkbox" checked={confirmed} disabled={!file || !sourceType || !relationship} onChange={event => setConfirmed(event.target.checked)}/> I confirm the source type and its relationship to this agreement.</label>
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
    <ClarificationRecords records={records} state={clarification} documents={data?.documents ?? []}
      disabled={!canChange} change={changeClarification} exportUrl={clarificationExport} supportingLink={supportingLink}/>
    {agreement && <SupportingForm agreement={agreement} state={supporting} disabled={disabled} attach={attach}/>}
    {children}
  </section>;
}
