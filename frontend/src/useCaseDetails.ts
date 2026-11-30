import { useCallback, useEffect, useRef, useState, type Dispatch, type RefObject, type SetStateAction } from 'react';
import {
  emptyRequest,
  type CaseCosts,
  type CaseLifecycle,
  type CostScenario,
  type ClarificationChange,
  type ClarificationRecord,
  type RequestState,
  type ScenarioRequest,
  type SupportingInput,
  type SupportingResult,
} from './caseDetails';

type Endpoint = 'costs' | 'lifecycle' | 'scenarios' | 'supporting-documents' | 'clarifications';

export function useCaseDetails(currentCase: RefObject<string>, caseEpoch: RefObject<number>) {
  const [costs, setCosts] = useState<RequestState<CaseCosts>>(emptyRequest);
  const [lifecycle, setLifecycle] = useState<RequestState<CaseLifecycle>>(emptyRequest);
  const [scenario, setScenario] = useState<RequestState<CostScenario>>(emptyRequest);
  const [supporting, setSupporting] = useState<RequestState<SupportingResult>>(emptyRequest);
  const [clarification, setClarification] = useState<RequestState<ClarificationRecord>>(emptyRequest);
  const [resetVersion, setResetVersion] = useState(0);
  const controllers = useRef(new Map<Endpoint, AbortController>());
  const abortAll = useCallback(() => {
    for (const controller of controllers.current.values()) controller.abort();
    controllers.current.clear();
  }, []);
  useEffect(() => abortAll, [abortAll]);

  const resetDetails = useCallback(() => {
    abortAll();
    setCosts(emptyRequest);
    setLifecycle(emptyRequest);
    setScenario(emptyRequest);
    setSupporting(emptyRequest);
    setClarification(emptyRequest);
    setResetVersion(version => version + 1);
  }, [abortAll]);

  const request = useCallback(async <T, Raw = T>(
    id: string,
    endpoint: Endpoint,
    setState: Dispatch<SetStateAction<RequestState<T>>>,
    failure: string,
    init?: RequestInit,
    select?: (data: Raw) => T,
    suffix = '',
  ): Promise<T | null> => {
    if (!id || currentCase.current !== id) return null;
    const epoch = caseEpoch.current;
    controllers.current.get(endpoint)?.abort();
    const controller = new AbortController();
    controllers.current.set(endpoint, controller);
    const stillCurrent = () => !controller.signal.aborted && currentCase.current === id && caseEpoch.current === epoch;
    setState(state => ({ ...state, pending: true, error: '' }));
    try {
      const response = await fetch(`/api/cases/${encodeURIComponent(id)}/${endpoint}${suffix}`, { ...init, signal: controller.signal });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data) throw new Error(typeof data?.detail === 'string' ? data.detail : failure);
      if (!stillCurrent()) return null;
      const result = select ? select(data) : data;
      setState({ data: result, pending: false, error: '' });
      return result;
    } catch (error) {
      if (stillCurrent()) {
        setState(state => ({ ...state, pending: false, error: error instanceof Error && error.name !== 'TypeError' ? error.message : failure }));
      }
      return null;
    } finally {
      if (controllers.current.get(endpoint) === controller) controllers.current.delete(endpoint);
    }
  }, [currentCase, caseEpoch]);

  const loadCosts = useCallback((id: string) => request(id, 'costs', setCosts, 'Cost evidence could not be loaded.'), [request]);
  const loadLifecycle = useCallback((id: string) => request(id, 'lifecycle', setLifecycle, 'Documents and timeline could not be loaded.'), [request]);

  function clearScenario() {
    controllers.current.get('scenarios')?.abort();
    controllers.current.delete('scenarios');
    setScenario(emptyRequest);
  }

  function runScenario(id: string, changes: ScenarioRequest) {
    setScenario(emptyRequest);
    return request(id, 'scenarios', setScenario, 'The scenario could not be calculated.', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(changes),
    }, (data: CaseCosts) => {
      if (!data.scenario) throw new Error('The response did not include a scenario result.');
      return data.scenario;
    });
  }

  async function attachSupporting(id: string, relatedDocumentId: string, input: SupportingInput) {
    if (!input.confirmed || !relatedDocumentId || !id || currentCase.current !== id) return false;
    const epoch = caseEpoch.current;
    const form = new FormData();
    form.append('file', input.file);
    form.append('source_type', input.sourceType);
    form.append('relationship', input.relationship);
    form.append('related_document_id', relatedDocumentId);
    form.append('confirmed', 'true');
    setSupporting(emptyRequest);
    const result = await request(id, 'supporting-documents', setSupporting, 'The supporting document could not be added.', {
      method: 'POST', body: form,
    });
    if (!result || currentCase.current !== id || caseEpoch.current !== epoch) return false;
    await loadLifecycle(id);
    return currentCase.current === id && caseEpoch.current === epoch;
  }

  async function changeClarification(id: string, change: { issue_id: string } | ClarificationChange, clarificationId?: string) {
    const epoch = caseEpoch.current;
    const result = await request(id, 'clarifications', setClarification, 'The clarification could not be saved.', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(change),
    }, undefined, clarificationId ? `/${encodeURIComponent(clarificationId)}/events` : '');
    if (!result || currentCase.current !== id || caseEpoch.current !== epoch) return false;
    await loadLifecycle(id);
    return currentCase.current === id && caseEpoch.current === epoch;
  }

  return {
    costs, lifecycle, scenario, supporting, clarification, resetVersion, resetDetails,
    loadCosts, loadLifecycle, runScenario, clearScenario, attachSupporting, changeClarification,
  };
}
