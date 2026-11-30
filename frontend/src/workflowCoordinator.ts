/**
 * Authoritative case workflow coordinator.
 * Derives the current citizen stage, single recommended next action,
 * post-upload guidance, and dynamic natural-language verification summaries
 * strictly from actual case state (zero hardcoded demo values or fixtures).
 */

export type CoordinatorClaim = {
  id: string;
  category: string;
  value: string | null;
  unit?: string;
  confirmed?: boolean;
  selected?: boolean;
};

export type CoordinatorFinding = {
  finding_id: string;
  category: string;
  status: string;
  promised_value: string | null;
  document_value: string | null;
  unit?: string | null;
  document_unit?: string | null;
  evidence: { page: number; text: string } | null;
  explanation: string;
};

export type CoordinatorRevision = {
  key: string;
  category: string;
  explanation: string;
  current_conflicted_with_promise?: boolean | null;
};

export type CoordinatorDocument = {
  id: string;
  name: string;
  pages: readonly { page: number; text: string }[];
};

export type WorkflowStateInput = {
  claims: readonly CoordinatorClaim[];
  promisesConfirmed: boolean;
  document: CoordinatorDocument | null;
  findings: readonly CoordinatorFinding[];
  question: string;
  understandingStatus: string;
  revisionChanges: readonly CoordinatorRevision[];
  busy: string;
};

export type WorkflowStageId =
  | 'new_conversation'
  | 'collecting_promises'
  | 'reviewing_promises'
  | 'awaiting_confirmation'
  | 'awaiting_document'
  | 'reading_document'
  | 'document_ready'
  | 'ready_to_compare'
  | 'comparing'
  | 'findings_available'
  | 'understanding_assessment'
  | 'clarification_available'
  | 'revision_comparison';

export type RecommendedActionType =
  | 'start_or_report'
  | 'confirm_and_compare'
  | 'confirm_promises'
  | 'upload_agreement'
  | 'run_comparison'
  | 'start_understanding'
  | 'answer_understanding'
  | 'review_revision'
  | 'prepare_clarification'
  | 'none';

export type WorkflowGuidance = {
  stage: WorkflowStageId;
  stageLabel: string;
  headline: string;
  detail: string;
  actionLabel: string;
  actionType: RecommendedActionType;
};

export type FindingsBreakdown = {
  total: number;
  matched: CoordinatorFinding[];
  contradicted: CoordinatorFinding[];
  additional: CoordinatorFinding[];
  uncertainOrMissing: CoordinatorFinding[];
};

const LABELS_EN: Record<string, string> = {
  principal: 'loan amount',
  processing_fee: 'processing fee',
  transaction_fee: 'transaction fee',
  administration_fee: 'administration fee',
  documentation_fee: 'documentation fee',
  insurance: 'insurance',
  interest_rate: 'interest rate',
  reported_promise: 'reported promise',
};

const LABELS_HI: Record<string, string> = {
  principal: 'लोन की राशि',
  processing_fee: 'प्रोसेसिंग शुल्क',
  transaction_fee: 'ट्रांजैक्शन शुल्क',
  administration_fee: 'प्रशासन शुल्क',
  documentation_fee: 'दस्तावेज़ शुल्क',
  insurance: 'बीमा',
  interest_rate: 'ब्याज दर',
};

const IN_FORMAT = new Intl.NumberFormat('en-IN');

function labelFor(category: string, lang: 'en' | 'hi'): string {
  if (lang === 'hi' && LABELS_HI[category]) return LABELS_HI[category];
  return LABELS_EN[category] ?? category.replace(/_/g, ' ');
}

function spokenValue(value: string | null | undefined, category: string, unit: string | null | undefined, lang: 'en' | 'hi'): string {
  if (value == null) return lang === 'hi' ? 'स्पष्ट नहीं है' : 'not clearly specified';
  if (category === 'insurance') {
    if (lang === 'hi') {
      return ({ optional: 'वैकल्पिक है', required: 'अनिवार्य है', not_required: 'अनिवार्य नहीं है', absent: 'शामिल नहीं है' } as Record<string, string>)[value] ?? value;
    }
    return ({ optional: 'is optional', required: 'is mandatory', not_required: 'is not required', absent: 'is not included' } as Record<string, string>)[value] ?? value;
  }
  if (value === '0' && (!unit || unit === 'INR')) return lang === 'hi' ? 'शून्य रुपये' : 'zero rupees';
  if (unit === 'percent') return `${value}%`;
  if (/^\d+(?:\.\d+)?$/.test(value)) {
    const [whole, frac] = value.split('.');
    if (lang === 'hi') return `${value} रुपये`;
    return `₹${IN_FORMAT.format(BigInt(whole))}${frac ? `.${frac}` : ''}`;
  }
  return value;
}

function claimPhrase(claim: CoordinatorClaim, lang: 'en' | 'hi'): string {
  const lbl = labelFor(claim.category, lang);
  const val = spokenValue(claim.value, claim.category, claim.unit, lang);
  if (lang === 'hi') return claim.category === 'insurance' ? `${lbl} ${val}` : `${lbl} ${val} है`;
  return claim.category === 'insurance' ? `${lbl} ${val}` : `${lbl} ${val}`;
}

function joinNatural(items: string[], lang: 'en' | 'hi'): string {
  if (!items.length) return '';
  if (items.length === 1) return items[0];
  if (lang === 'hi') return `${items.slice(0, -1).join(', ')} और ${items[items.length - 1]}`;
  return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
}

/** Partition backend findings dynamically without hardcoding counts or categories. */
export function summarizeFindingsBreakdown(findings: readonly CoordinatorFinding[]): FindingsBreakdown {
  const matched: CoordinatorFinding[] = [];
  const contradicted: CoordinatorFinding[] = [];
  const additional: CoordinatorFinding[] = [];
  const uncertainOrMissing: CoordinatorFinding[] = [];
  for (const f of findings) {
    if (f.status === 'MATCHED') matched.push(f);
    else if (f.status === 'CONTRADICTED') contradicted.push(f);
    else if (f.status === 'ADDITIONAL_TERM') additional.push(f);
    else uncertainOrMissing.push(f);
  }
  return { total: findings.length, matched, contradicted, additional, uncertainOrMissing };
}

/** Derive the single authoritative workflow stage and contextual next action. */
export function deriveWorkflowGuidance(state: WorkflowStateInput): WorkflowGuidance {
  const activeClaims = state.claims.filter(c => c.selected !== false && c.category !== 'reported_promise');
  const hasClaims = activeClaims.length > 0;
  const hasDoc = state.document !== null;
  const hasFindings = state.findings.length > 0;
  const hasRevision = state.revisionChanges.length > 0;

  if (state.busy === 'Reading your agreement') {
    return {
      stage: 'reading_document',
      stageLabel: 'Reading document',
      headline: 'Reading your agreement on this device…',
      detail: 'Extracting pages and clauses locally.',
      actionLabel: '',
      actionType: 'none',
    };
  }
  if (state.busy === 'Comparing promises with evidence') {
    return {
      stage: 'comparing',
      stageLabel: 'Comparing',
      headline: 'Checking your confirmed promises against the agreement…',
      detail: 'Matching each reported term against written evidence.',
      actionLabel: '',
      actionType: 'none',
    };
  }
  if (state.question) {
    return {
      stage: 'understanding_assessment',
      stageLabel: 'Understanding check',
      headline: 'Explain the written term in your own words.',
      detail: state.question,
      actionLabel: 'Answer understanding check',
      actionType: 'answer_understanding',
    };
  }
  if (hasRevision && hasDoc && !hasFindings) {
    return {
      stage: 'revision_comparison',
      stageLabel: 'Revised agreement',
      headline: 'Review what changed in the revised agreement.',
      detail: hasClaims && state.promisesConfirmed
        ? 'Compare the revised agreement against your confirmed promises to update findings.'
        : 'Confirm your reported promises to compare them with the revised agreement.',
      actionLabel: hasClaims && state.promisesConfirmed ? 'Compare revised agreement' : 'Confirm promises & compare',
      actionType: hasClaims && state.promisesConfirmed ? 'run_comparison' : 'confirm_and_compare',
    };
  }
  if (hasFindings) {
    const breakdown = summarizeFindingsBreakdown(state.findings);
    const openCount = breakdown.contradicted.length + breakdown.additional.length + breakdown.uncertainOrMissing.length;
    if (state.understandingStatus) {
      return {
        stage: 'clarification_available',
        stageLabel: 'Next steps ready',
        headline: openCount > 0 ? 'Prepare a written clarification or upload a revised agreement.' : 'Comparison and understanding check complete.',
        detail: openCount > 0
          ? `${openCount} written ${openCount === 1 ? 'term still needs' : 'terms still need'} lender clarification before you agree.`
          : 'You can copy or download your case summary below.',
        actionLabel: openCount > 0 ? 'Review clarification questions' : '',
        actionType: openCount > 0 ? 'prepare_clarification' : 'none',
      };
    }
    return {
      stage: 'findings_available',
      stageLabel: hasRevision ? 'Revision compared' : 'Findings ready',
      headline: breakdown.contradicted.length > 0
        ? `${breakdown.contradicted.length} ${breakdown.contradicted.length === 1 ? 'contradiction' : 'contradictions'} found between your promises and the agreement.`
        : openCount > 0
          ? `${openCount} ${openCount === 1 ? 'term needs' : 'terms need'} your attention in the agreement.`
          : `All ${breakdown.matched.length} compared ${breakdown.matched.length === 1 ? 'term matches' : 'terms match'} your reported promises.`,
      detail: openCount > 0
        ? 'Review the summary below, inspect the cited page, or check your understanding.'
        : 'Inspect the cited pages below or check costs and consequences.',
      actionLabel: openCount > 0 ? 'Check my understanding' : '',
      actionType: openCount > 0 ? 'start_understanding' : 'none',
    };
  }
  if (hasDoc && hasClaims && !state.promisesConfirmed) {
    return {
      stage: 'awaiting_confirmation',
      stageLabel: 'Confirmation needed',
      headline: 'Your agreement is read. Confirm your reported promises to see the comparison.',
      detail: `${activeClaims.length} reported ${activeClaims.length === 1 ? 'promise is' : 'promises are'} waiting for your explicit confirmation before comparison runs.`,
      actionLabel: 'Confirm promises & compare',
      actionType: 'confirm_and_compare',
    };
  }
  if (hasDoc && hasClaims && state.promisesConfirmed) {
    return {
      stage: 'ready_to_compare',
      stageLabel: 'Ready to compare',
      headline: 'Both your confirmed promises and agreement are ready.',
      detail: 'Run the comparison to check for contradictions and missing disclosures.',
      actionLabel: 'Compare promises with agreement',
      actionType: 'run_comparison',
    };
  }
  if (hasClaims && !state.promisesConfirmed) {
    return {
      stage: 'reviewing_promises',
      stageLabel: 'Review promises',
      headline: 'Review and confirm your reported promises.',
      detail: 'Check each captured value, edit anything wrong, then confirm before adding your agreement.',
      actionLabel: 'Confirm reported promises',
      actionType: 'confirm_promises',
    };
  }
  if (hasClaims && state.promisesConfirmed && !hasDoc) {
    return {
      stage: 'awaiting_document',
      stageLabel: 'Add agreement',
      headline: 'Your promises are confirmed. Upload or photograph your loan agreement.',
      detail: 'Comparison will run automatically as soon as your agreement is read.',
      actionLabel: 'Upload or scan agreement',
      actionType: 'upload_agreement',
    };
  }
  if (hasDoc && !hasClaims) {
    return {
      stage: 'document_ready',
      stageLabel: 'Document ready',
      headline: `${state.document!.name} is ready. Tell me what your lender promised.`,
      detail: 'Share verbal promises like loan amount, processing fee, or insurance—or ask about written terms directly.',
      actionLabel: 'Report a verbal promise',
      actionType: 'start_or_report',
    };
  }
  return {
    stage: 'new_conversation',
    stageLabel: 'Ready',
    headline: 'Tell me what your lender promised, or add your loan agreement.',
    detail: 'You can start in either order—by voice, text, PDF upload, or page photos.',
    actionLabel: '',
    actionType: 'none',
  };
}

/** Compose proactive assistant guidance immediately after a document is read. */
export function buildPostUploadGuidance(
  doc: CoordinatorDocument,
  claims: readonly CoordinatorClaim[],
  promisesConfirmed: boolean,
  revisionSummary: string,
  lang: 'en' | 'hi',
): { message: string; promptConfirmation: boolean } {
  const pagesLabel = doc.pages.length === 1
    ? (lang === 'hi' ? '1 पेज' : '1 page')
    : (lang === 'hi' ? `${doc.pages.length} पेज` : `${doc.pages.length} pages`);
  const activeClaims = claims.filter(c => c.selected !== false && c.category !== 'reported_promise' && c.value !== null);

  if (revisionSummary) {
    if (promisesConfirmed && activeClaims.length) {
      return {
        message: lang === 'hi'
          ? `नया समझौता (${doc.name}, ${pagesLabel}) पढ़ लिया गया है। ${revisionSummary} अब आपके पुष्ट वादों से तुलना की जा रही है।`
          : `I read the revised agreement (${doc.name}, ${pagesLabel}). ${revisionSummary} Comparing it with your confirmed promises now.`,
        promptConfirmation: false,
      };
    }
    if (activeClaims.length) {
      return {
        message: lang === 'hi'
          ? `नया समझौता (${doc.name}, ${pagesLabel}) पढ़ लिया गया है। ${revisionSummary} तुलना करने के लिए कृपया अपने बताए वादों की पुष्टि करें।`
          : `I read the revised agreement (${doc.name}, ${pagesLabel}). ${revisionSummary} Please confirm your reported promises below so I can compare them.`,
        promptConfirmation: true,
      };
    }
    return {
      message: lang === 'hi'
        ? `नया समझौता (${doc.name}, ${pagesLabel}) पढ़ लिया गया है। ${revisionSummary}`
        : `I read the revised agreement (${doc.name}, ${pagesLabel}). ${revisionSummary}`,
      promptConfirmation: false,
    };
  }

  if (activeClaims.length && promisesConfirmed) {
    return {
      message: lang === 'hi'
        ? `समझौता (${doc.name}, ${pagesLabel}) पढ़ लिया गया है। अब आपके पुष्ट वादों से तुलना की जा रही है।`
        : `I’ve read ${doc.name} (${pagesLabel}). Comparing it with your confirmed promises now.`,
      promptConfirmation: false,
    };
  }

  if (activeClaims.length && !promisesConfirmed) {
    const list = joinNatural(activeClaims.map(c => claimPhrase(c, lang)), lang);
    return {
      message: lang === 'hi'
        ? `समझौता (${doc.name}, ${pagesLabel}) पढ़ लिया गया है। तुलना से पहले आपके बताए वादों की पुष्टि बाकी है: ${list}। क्या ये सही हैं? हाँ कहें या नीचे पुष्टि बटन दबाएँ।`
        : `I’ve read ${doc.name} (${pagesLabel}). Before I compare it, your reported promises still need confirmation: ${list}. Are these correct? Say yes or tap “Confirm promises & compare” below.`,
      promptConfirmation: true,
    };
  }

  return {
    message: lang === 'hi'
      ? `समझौता (${doc.name}, ${pagesLabel}) पढ़ लिया गया है। क्या एजेंट या बैंक ने लोन की राशि, प्रोसेसिंग शुल्क या बीमा के बारे में कोई मौखिक वादा किया था? आप सीधे लिखित शर्तों या लागत के बारे में भी पूछ सकते हैं।`
      : `I’ve read ${doc.name} (${pagesLabel}). Did your lender or agent make any verbal promises—such as the loan amount, processing fee, or insurance? You can also ask me about the written terms or costs directly.`,
    promptConfirmation: false,
  };
}

/** Compose a concise, natural spoken summary from actual backend verification findings. */
export function buildSpokenVerificationSummary(
  findings: readonly CoordinatorFinding[],
  lang: 'en' | 'hi',
): string {
  if (!findings.length) {
    return lang === 'hi'
      ? 'तुलना पूरी हुई, लेकिन कोई शर्त नहीं मिली।'
      : 'Comparison finished, but no comparable terms were found.';
  }
  const b = summarizeFindingsBreakdown(findings);
  const notSpecified = b.uncertainOrMissing.filter(f => f.status === 'NOT_FOUND');
  const needsReview = b.uncertainOrMissing.filter(f => f.status !== 'NOT_FOUND');
  const parts: string[] = [];

  if (lang === 'hi') {
    const counts: string[] = [];
    if (b.contradicted.length) counts.push(`${b.contradicted.length} में अंतर है`);
    if (b.additional.length) counts.push(`${b.additional.length} अतिरिक्त शर्त मिली`);
    if (notSpecified.length) counts.push(`${notSpecified.length} शर्त दस्तावेज़ में दर्ज नहीं है`);
    if (needsReview.length) counts.push(`${needsReview.length} जाँच योग्य है`);
    if (b.matched.length) counts.push(`${b.matched.length} शर्तें मिलती हैं`);
    parts.push(`तुलना पूरी हुई: ${counts.join(', ')}।`);
    for (const f of b.contradicted.slice(0, 6)) {
      const term = labelFor(f.category, 'hi');
      const rep = spokenValue(f.promised_value, f.category, f.unit, 'hi');
      const docVal = spokenValue(f.document_value, f.category, f.document_unit ?? f.unit, 'hi');
      const page = f.evidence ? ` (पेज ${f.evidence.page})` : '';
      parts.push(`${term} में अंतर है: आपने ${rep} बताया, जबकि दस्तावेज़ में ${docVal}${page}।`);
    }
    if (b.contradicted.length > 6) {
      parts.push(`${b.contradicted.length - 6} और शर्तों में अंतर है।`);
    }
    for (const f of b.additional.slice(0, 4)) {
      const term = labelFor(f.category, 'hi');
      const docVal = spokenValue(f.document_value, f.category, f.document_unit ?? f.unit, 'hi');
      const page = f.evidence ? ` (पेज ${f.evidence.page})` : '';
      parts.push(`अतिरिक्त शर्त: ${term} ${docVal}${page}।`);
    }
    if (notSpecified.length) {
      const names = joinNatural(notSpecified.map(f => labelFor(f.category, 'hi')), 'hi');
      parts.push(`दस्तावेज़ में दर्ज नहीं है: ${names}।`);
    }
    if (needsReview.length) {
      const names = joinNatural(needsReview.map(f => labelFor(f.category, 'hi')), 'hi');
      parts.push(`जाँच योग्य शर्तें: ${names}।`);
    }
    if (b.matched.length) {
      const matchedNames = joinNatural(b.matched.map(f => labelFor(f.category, 'hi')), 'hi');
      parts.push(`मिलती शर्तें: ${matchedNames}।`);
    }
    if (b.contradicted.length || b.additional.length || b.uncertainOrMissing.length) {
      parts.push('आप किसी शर्त को समझाने, प्रमाण पेज दिखाने, समझ जाँचने या स्पष्टीकरण तैयार करने के लिए कह सकते हैं।');
    }
    return parts.join(' ');
  }

  const countParts: string[] = [];
  if (b.contradicted.length) countParts.push(`${b.contradicted.length} ${b.contradicted.length === 1 ? 'contradiction' : 'contradictions'}`);
  if (b.additional.length) countParts.push(`${b.additional.length} additional ${b.additional.length === 1 ? 'charge' : 'charges'}`);
  if (notSpecified.length) countParts.push(`${notSpecified.length} ${notSpecified.length === 1 ? 'term not specified' : 'terms not specified'}`);
  if (needsReview.length) countParts.push(`${needsReview.length} ${needsReview.length === 1 ? 'term needs review' : 'terms need review'}`);
  if (b.matched.length) countParts.push(`${b.matched.length} ${b.matched.length === 1 ? 'term matches' : 'terms match'}`);
  parts.push(`Comparison complete: ${joinNatural(countParts, 'en')}.`);

  for (const f of b.contradicted.slice(0, 6)) {
    const term = labelFor(f.category, 'en');
    const rep = spokenValue(f.promised_value, f.category, f.unit, 'en');
    const docVal = spokenValue(f.document_value, f.category, f.document_unit ?? f.unit, 'en');
    const page = f.evidence ? ` on page ${f.evidence.page}` : '';
    if (f.category === 'insurance') {
      parts.push(`For ${term}, you reported that ${term} ${rep}, while the agreement says ${term} ${docVal}${page}.`);
    } else {
      parts.push(`For ${term}, you reported ${rep}, while the agreement says ${docVal}${page}.`);
    }
  }
  if (b.contradicted.length > 6) {
    parts.push(`${b.contradicted.length - 6} more terms also differ from what you reported.`);
  }
  for (const f of b.additional.slice(0, 4)) {
    const term = labelFor(f.category, 'en');
    const docVal = spokenValue(f.document_value, f.category, f.document_unit ?? f.unit, 'en');
    const page = f.evidence ? ` on page ${f.evidence.page}` : '';
    parts.push(`An additional ${term} of ${docVal} appears${page}.`);
  }
  if (notSpecified.length) {
    const names = joinNatural(notSpecified.map(f => labelFor(f.category, 'en')), 'en');
    parts.push(`Not specified in the agreement: ${names}.`);
  }
  if (needsReview.length) {
    const names = joinNatural(needsReview.map(f => labelFor(f.category, 'en')), 'en');
    parts.push(`Needs closer review: ${names}.`);
  }
  if (b.matched.length) {
    const matchedNames = joinNatural(b.matched.map(f => labelFor(f.category, 'en')), 'en');
    parts.push(`Matching terms: ${matchedNames}.`);
  }
  if (b.contradicted.length || b.additional.length || b.uncertainOrMissing.length) {
    parts.push('Would you like me to explain the first issue, show the evidence page, check your understanding, or prepare a clarification?');
  }
  return parts.join(' ');
}
