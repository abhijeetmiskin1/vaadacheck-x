import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ChevronDown, Clipboard, Download } from 'lucide-react';

const sections = {
  claims: 'Reported promises',
  documents: 'Document references',
  findings: 'Findings',
  understanding: 'Understanding checks',
  revisions: 'Agreement changes',
  clarifications: 'Clarification records',
  costs: 'Costs and consequences',
  repayments: 'Repayment evidence',
  timeline: 'Case timeline',
  quotes: 'Quoted source text',
};
type Section = keyof typeof sections;

export function EvidencePackage({ caseId, isCurrent }: { caseId: string; isCurrent: () => boolean }) {
  const [selection, setSelection] = useState<Section[]>(['claims', 'documents', 'findings']);
  const [pending, setPending] = useState(false);
  const [digest, setDigest] = useState('');
  const [error, setError] = useState('');
  const [copyStatus, setCopyStatus] = useState('');
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  async function download(event: FormEvent) {
    event.preventDefault();
    if (!selection.length || request.current || !isCurrent()) return;
    const controller = new AbortController();
    request.current = controller;
    const active = () => !controller.signal.aborted && isCurrent();
    setPending(true);
    setDigest('');
    setError('');
    setCopyStatus('');
    try {
      const query = new URLSearchParams(selection.map(section => ['include', section]));
      const response = await fetch(`/api/cases/${encodeURIComponent(caseId)}/evidence-package?${query}`, { signal: controller.signal });
      if (!response.ok) throw new Error('The evidence package could not be prepared. Try again.');
      const hash = response.headers.get('X-Vaada-Evidence-SHA256');
      if (!hash || !/^[0-9a-f]{64}$/i.test(hash)) throw new Error('The evidence package did not include a valid SHA-256 digest.');
      const blob = await response.blob();
      if (!active()) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `vaadacheck-evidence-${caseId.slice(0, 8)}.json`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setDigest(hash);
    } catch (err) {
      if (active()) setError(err instanceof TypeError ? 'The evidence package could not be downloaded. Try again.' : String((err as Error).message));
    } finally {
      if (request.current === controller) request.current = null;
      if (active()) setPending(false);
    }
  }

  async function copyDigest() {
    try {
      await navigator.clipboard.writeText(digest);
      if (isCurrent()) setCopyStatus('Digest copied.');
    } catch {
      if (isCurrent()) setCopyStatus('Select the digest and copy it manually.');
    }
  }

  return <details className="record-disclosure record-form">
    <summary>Export case evidence <ChevronDown size={16} aria-hidden="true"/></summary>
    <form className="evidence-package" onSubmit={download}>
      <fieldset disabled={pending}>
        <legend>Include in the JSON file</legend>
        <div className="export-options">
          {(Object.entries(sections) as Array<[Section, string]>).map(([section, label]) => <label key={section}>
            <input type="checkbox" checked={selection.includes(section)} onChange={event => {
              const included = event.target.checked;
              setSelection(current => included ? [...current, section] : current.filter(item => item !== section));
            }}/>{label}
          </label>)}
        </div>
      </fieldset>
      <button className="quiet-button" type="submit" disabled={pending || !selection.length}><Download size={16} aria-hidden="true"/> Download evidence JSON</button>
    </form>
    {pending && <p className="helper" role="status">Preparing evidence package…</p>}
    {error && <p className="record-error" role="alert">{error}</p>}
    {digest && <div className="export-digest">
      <label>SHA-256 digest for the last download<input readOnly value={digest} spellCheck={false}/></label>
      <button className="quiet-button" type="button" onClick={() => void copyDigest()}><Clipboard size={16} aria-hidden="true"/> Copy digest</button>
      <p className="helper">Keep this digest separately from the JSON. A later integrity check needs the independently retained digest to compare against the file.</p>
      {copyStatus && <p className="helper" role="status">{copyStatus}</p>}
    </div>}
  </details>;
}
