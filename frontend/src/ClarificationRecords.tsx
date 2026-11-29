import { useState, type FormEvent } from 'react';
import { ChevronDown, Download } from 'lucide-react';
import {
  readableLabel,
  type ClarificationChange,
  type ClarificationRecord,
  type LifecycleDocument,
  type RequestState,
} from './caseDetails';

const statusLabels = {
  DRAFT: 'Draft',
  PENDING_RESPONSE: 'Awaiting response',
  RESPONSE_RECORDED: 'Response recorded',
  EVIDENCE_LINKED: 'Written response linked',
};
const eventLabels = { generated: 'Question drafted', edited: 'Draft edited', shared: 'Shared by you', responded: 'Response recorded' };

type RecordActions = {
  disabled: boolean;
  change: (id: string, event: ClarificationChange) => Promise<boolean>;
  exportUrl: (id: string) => string;
  supportingLink: (id: string) => string;
};

function ClarificationForm({ record, documents, disabled, change, exportUrl, supportingLink }: RecordActions & {
  record: ClarificationRecord;
  documents: LifecycleDocument[];
}) {
  const draftText = [...record.events].reverse().find(event => event.kind === 'generated' || event.kind === 'edited')?.text ?? '';
  const [draft, setDraft] = useState(draftText);
  const [confirmShared, setConfirmShared] = useState(false);
  const [response, setResponse] = useState('');
  const [responseDocument, setResponseDocument] = useState('');
  const changed = draft.trim() !== draftText;
  const eligibleDocuments = documents.filter(document => document.source_type === 'written_clarification' &&
    document.related_document_id === record.original_issue.related_document_id);

  async function recordResponse(event: FormEvent) {
    event.preventDefault();
    if (disabled || (!response.trim() && !responseDocument)) return;
    if (await change(record.id, { kind: 'responded', text: response.trim() || undefined, document_id: responseDocument || undefined })) {
      setResponse('');
      setResponseDocument('');
    }
  }

  return <article className="record-row">
    <div className="finding-top"><h3>{readableLabel(record.original_issue.category)}</h3><span className="status">{statusLabels[record.state]}</span></div>
    <p className="helper">{record.original_issue.explanation}</p>
    <form className="clarification-form" onSubmit={event => {
      event.preventDefault();
      if (!disabled && changed && draft.trim()) void change(record.id, { kind: 'edited', text: draft.trim() });
    }}>
      <label>Question for the lender<textarea value={draft} maxLength={4000} onChange={event => setDraft(event.target.value)}/></label>
      <div className="evidence-actions">
        <button className="quiet-button" type="submit" disabled={disabled || !changed || !draft.trim()}>Save question</button>
        <a className="text-button" href={exportUrl(record.id)} download><Download size={16} aria-hidden="true"/> Download clarification record</a>
      </div>
    </form>
    {record.state === 'DRAFT' && <div className="clarification-form">
      <label className="supporting-confirmation"><input type="checkbox" checked={confirmShared} disabled={disabled || changed}
        onChange={event => setConfirmShared(event.target.checked)}/> I shared the saved question with the lender.</label>
      <button className="quiet-button" type="button" disabled={disabled || changed || !confirmShared} onClick={async () => {
        if (await change(record.id, { kind: 'shared' })) setConfirmShared(false);
      }}>Record as shared</button>
    </div>}
    <form className="clarification-form" onSubmit={recordResponse}>
      <label>Response from the lender<textarea value={response} maxLength={4000} onChange={event => setResponse(event.target.value)}/></label>
      {!!eligibleDocuments.length && <label>Link a written clarification<select value={responseDocument} onChange={event => setResponseDocument(event.target.value)}>
        <option value="">Choose a supporting document</option>
        {eligibleDocuments.map(document => <option key={document.id} value={document.id}>{document.name}</option>)}
      </select></label>}
      <button className="quiet-button" type="submit" disabled={disabled || (!response.trim() && !responseDocument)}>Record response</button>
    </form>
    <details className="record-disclosure">
      <summary>Clarification history <ChevronDown size={15} aria-hidden="true"/></summary>
      <ol className="record-timeline">
        {record.events.map(event => <li key={event.id}>
          <strong>{eventLabels[event.kind]}</strong>
          {event.text && <p dir="auto">{event.text}</p>}
          {event.document_id && <a className="text-button" href={supportingLink(event.document_id)} target="_blank" rel="noopener noreferrer">Open written response</a>}
        </li>)}
      </ol>
    </details>
  </article>;
}

export function ClarificationRecords({ records, state, documents, ...actions }: RecordActions & {
  records: ClarificationRecord[];
  state: RequestState<ClarificationRecord>;
  documents: LifecycleDocument[];
}) {
  if (!records.length && !state.pending && !state.error) return null;
  return <details className="record-disclosure record-form" id="clarification-requests" open>
    <summary>Clarification requests <ChevronDown size={16} aria-hidden="true"/></summary>
    {state.pending && <p className="helper" role="status">Saving clarification…</p>}
    {state.error && <p className="record-error" role="alert">{state.error}</p>}
    <div className="record-rows">
      {records.map(record => <ClarificationForm key={record.id} record={record} documents={documents} {...actions}/>)}
    </div>
  </details>;
}
