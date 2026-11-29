import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [, , manifestPath, source, guidePath] = process.argv;
if (!manifestPath || !source) {
  throw new Error('Usage: node replay_voice_intents.mjs MANIFEST reference|ASR_JSONL [VOICEGUIDE_SOURCE]');
}
const { guideVoice, requestedReplyLanguage } = await import(guidePath
  ? pathToFileURL(resolve(guidePath)).href
  : new URL('../frontend/src/voiceguide.ts', import.meta.url).href);
const { cases } = JSON.parse(readFileSync(manifestPath, 'utf8'));
const references = new Map(cases.map(item => [item.id, item]));
const rows = source === 'reference'
  ? cases.map(item => ({ id: item.id, raw: item.text, profile: 'reference', asr_uncertainty_reasons: [] }))
  : readFileSync(source, 'utf8').split('\n').filter(Boolean).map(line => JSON.parse(line)).filter(row => row.id);

function contextFor(item) {
  const compared = item.context === 'findings' || item.context === 'teach_back';
  const promisesConfirmed = compared || item.context === 'confirmed';
  const claimed = item.existing ?? (item.context ? { principal: '100000', processing_fee: '0' } : {});
  const claims = Object.entries(claimed).map(([category, value]) => ({ id: category, category, value }));
  const findings = compared ? [{
    finding_id: 'v1-processing', category: 'processing_fee', status: 'CONTRADICTED',
    promised_value: '0', document_value: '3000', evidence: { page: 1, text: 'Processing fee INR 3000.' },
    explanation: 'The agreement lists INR 3000.',
  }] : [];
  return {
    claims, promisesConfirmed, document: compared ? { id: 'v1', name: 'Fictional agreement', pages: [] } : null,
    findings, question: item.context === 'teach_back' ? 'What fee is written in the agreement?' : '',
    revision: [], busy: '', listening: false,
  };
}

for (const row of rows) {
  const item = references.get(row.id);
  if (!item) throw new Error(`Unknown sample ${row.id}`);
  const start = performance.now();
  const result = guideVoice(row.raw, contextFor(item));
  const replyLanguage = result.intent === 'explain' ? requestedReplyLanguage(row.raw) : undefined;
  const intentMilliseconds = performance.now() - start;
  const dispatched = !row.asr_uncertainty_reasons.length;
  console.log(JSON.stringify({
    ...row,
    intent_milliseconds: intentMilliseconds,
    classified_intent: result.intent,
    actual_intent: dispatched ? result.intent : null,
    action: dispatched ? result.action : { type: 'transcript_review' },
    reply_language: dispatched ? replyLanguage : undefined,
  }));
}
