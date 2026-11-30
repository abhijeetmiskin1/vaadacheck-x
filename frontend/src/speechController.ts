export type SpeechPhase = 'VOICE_AVAILABLE' | 'PLAYBACK_REQUESTED' | 'PLAYBACK_STARTED' | 'PLAYBACK_COMPLETED' | 'PLAYBACK_CANCELLED' | 'PLAYBACK_FAILED' | 'PLAYBACK_TIMEOUT';
export type SpeechContext = { caseId: string; epoch: number; conversationRevision: number; messageId: string; language: string; playbackId: string };
export type SpeechResult = { phase: SpeechPhase; context: SpeechContext; detail?: string };
export type SpeechAdapter = {
  speak: (utterance: SpeechSynthesisUtterance) => void;
  cancel: () => void;
  createUtterance?: (text: string) => SpeechSynthesisUtterance;
};

export function localVoices(voices: SpeechSynthesisVoice[]) {
  return voices.filter(voice => voice.localService);
}

export function chooseLocalVoice(voices: SpeechSynthesisVoice[], language: 'hi' | 'en') {
  const available = localVoices(voices).filter(voice => voice.lang.toLowerCase().split(/[-_]/)[0] === language);
  return available.find(voice => voice.lang.toLowerCase().replace('_', '-') === `${language}-in`) || available[0] || null;
}

type ActiveSpeech = {
  utterance: SpeechSynthesisUtterance;
  context: SpeechContext;
  started: boolean;
  startTimer?: ReturnType<typeof setTimeout>;
  endTimer?: ReturnType<typeof setTimeout>;
};

export class SpeechOutputController {
  private active: ActiveSpeech | null = null;
  private queueNeedsReset = false;
  private adapter: SpeechAdapter;
  private report: (result: SpeechResult) => void;
  private startTimeout: number;
  private endTimeout: number;

  constructor(
    adapter: SpeechAdapter,
    report: (result: SpeechResult) => void,
    startTimeout = 5000,
    endTimeout = 30000,
  ) {
    this.adapter = adapter;
    this.report = report;
    this.startTimeout = startTimeout;
    this.endTimeout = endTimeout;
  }

  speak(text: string, voice: SpeechSynthesisVoice, context: SpeechContext) {
    const previous = this.active;
    if (previous &&
      previous.context.caseId === context.caseId &&
      previous.context.epoch === context.epoch &&
      previous.context.messageId === context.messageId &&
      previous.utterance.text === text &&
      previous.utterance.voice?.voiceURI === voice.voiceURI &&
      previous.utterance.voice?.lang === voice.lang) {
      // An in-flight reply already satisfies this replay click.
      return;
    }

    if (previous) this.cancel();
    if (this.queueNeedsReset) {
      const resetError = this.resetQueue();
      if (resetError) {
        this.report({ phase: 'PLAYBACK_FAILED', context, detail: resetError });
        return;
      }
    }

    let utterance: SpeechSynthesisUtterance;
    try {
      utterance = this.adapter.createUtterance?.(text) ?? new SpeechSynthesisUtterance(text);
      utterance.voice = voice;
      utterance.lang = voice.lang;
    } catch (error) {
      this.report({ phase: 'PLAYBACK_FAILED', context, detail: String(error) });
      return;
    }

    const active: ActiveSpeech = { utterance, context, started: false };
    this.active = active;

    const finish = (phase: SpeechPhase, detail?: string) => {
      if (this.active !== active) return;
      this.clear(active);
      if (phase === 'PLAYBACK_TIMEOUT') this.resetQueue();
      this.report({ phase, context, detail });
    };

    utterance.onstart = () => {
      if (this.active !== active || active.started) return;
      active.started = true;
      clearTimeout(active.startTimer);
      active.endTimer = setTimeout(
        () => finish('PLAYBACK_TIMEOUT', 'Playback did not finish in time.'),
        this.endTimeout,
      );
      this.report({ phase: 'PLAYBACK_STARTED', context });
    };
    utterance.onend = () => {
      if (active.started) finish('PLAYBACK_COMPLETED');
      else finish('PLAYBACK_FAILED', 'Playback ended without a start event.');
    };
    utterance.onerror = event => finish('PLAYBACK_FAILED', event.error || 'Speech playback failed.');
    active.startTimer = setTimeout(
      () => finish('PLAYBACK_TIMEOUT', 'No playback start event was received.'),
      this.startTimeout,
    );
    this.report({ phase: 'PLAYBACK_REQUESTED', context });

    try {
      if (this.active === active) this.adapter.speak(utterance);
    } catch (error) {
      if (this.active !== active) return;
      this.clear(active);
      this.resetQueue();
      this.report({ phase: 'PLAYBACK_FAILED', context, detail: String(error) });
    }
  }

  cancel() {
    const active = this.active;
    if (!active) return;
    this.clear(active);
    const detail = this.resetQueue();
    this.report({ phase: detail ? 'PLAYBACK_FAILED' : 'PLAYBACK_CANCELLED', context: active.context, detail });
  }

  private clear(active: ActiveSpeech) {
    this.active = null;
    clearTimeout(active.startTimer);
    clearTimeout(active.endTimer);
  }

  private resetQueue() {
    try {
      this.adapter.cancel();
      this.queueNeedsReset = false;
      return undefined;
    } catch (error) {
      this.queueNeedsReset = true;
      return `Could not stop speech playback: ${String(error)}`;
    }
  }
}
