export type SpeechPhase = 'VOICE_AVAILABLE' | 'PLAYBACK_REQUESTED' | 'PLAYBACK_STARTED' | 'PLAYBACK_COMPLETED' | 'PLAYBACK_CANCELLED' | 'PLAYBACK_FAILED' | 'PLAYBACK_TIMEOUT';
export type SpeechContext = { caseId: string; epoch: number; conversationRevision: number; messageId: string; language: string; playbackId: string };
export type SpeechResult = { phase: SpeechPhase; context: SpeechContext; detail?: string; startupMs?: number; playbackMs?: number };
export type SpeechAdapter = {
  speak: (utterance: SpeechSynthesisUtterance) => void;
  cancel: () => void;
  resume?: () => void;
  isPaused?: () => boolean;
  createUtterance?: (text: string) => SpeechSynthesisUtterance;
};

/** Optional, offline-only local TTS fallback adapter when browser SpeechSynthesis fails. */
export interface LocalTtsFallbackAdapter {
  readonly name: string;
  readonly offlineOnly: true;
  speak(text: string, language: 'hi' | 'en'): Promise<void>;
  stop(): void;
}

export type SpeechControllerOptions = {
  /** Delay (ms) after cancel() before speak() to avoid Safari/Chromium dropping replacement utterances. */
  cancelDelayMs?: number;
  /** Interval (ms) to call resume() while speaking to work around Chrome's 15s pause wedge (0 disables). */
  keepAliveMs?: number;
};

export function localVoices(voices: SpeechSynthesisVoice[]) {
  return voices.filter(voice => voice.localService);
}

export function chooseLocalVoice(voices: SpeechSynthesisVoice[], language: 'hi' | 'en') {
  const available = localVoices(voices).filter(voice => voice.lang.toLowerCase().split(/[-_]/)[0] === language);
  return available.find(voice => voice.lang.toLowerCase().replace('_', '-') === `${language}-in`) || available[0] || null;
}

/** Wait briefly for async browser voice discovery (Safari/Chrome often return [] on first load). */
export function waitForLocalVoices(
  synth: Pick<SpeechSynthesis, 'getVoices' | 'addEventListener' | 'removeEventListener'>,
  timeoutMs = 1500,
): Promise<SpeechSynthesisVoice[]> {
  const immediate = localVoices(synth.getVoices());
  if (immediate.length) return Promise.resolve(immediate);
  return new Promise(resolve => {
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      synth.removeEventListener('voiceschanged', onChanged);
      resolve(localVoices(synth.getVoices()));
    };
    const onChanged = () => {
      if (localVoices(synth.getVoices()).length) finish();
    };
    const timer = setTimeout(finish, timeoutMs);
    synth.addEventListener('voiceschanged', onChanged);
  });
}

/** Use a voice that can read the generated reply. This does not translate it. */
export function replyVoiceLanguage(text: string, preferred: 'hi' | 'en'): 'hi' | 'en' {
  const hindi = text.match(/\p{Script=Devanagari}+/gu)?.length ?? 0;
  const latin = text.match(/\p{Script=Latin}+/gu)?.length ?? 0;
  if (hindi === latin) return preferred;
  return hindi > latin ? 'hi' : 'en';
}

export function speechRecoveryMessage(detail: string) {
  switch (detail) {
    case 'not-allowed':
      return 'The browser blocked automatic playback. Tap Replay last reply to try again.';
    case 'voice-unavailable':
    case 'language-unavailable':
    case 'synthesis-unavailable':
      return 'The selected device voice is unavailable. Check the device voice and try replay.';
    case 'audio-busy':
    case 'audio-hardware':
      return 'The audio output is busy or unavailable. Check your output device and try replay.';
    case 'canceled':
    case 'interrupted':
      return 'Playback was interrupted. Tap Replay last reply to hear it again.';
    default:
      return detail;
  }
}

type ActiveSpeech = {
  utterance: SpeechSynthesisUtterance;
  context: SpeechContext;
  startedAt?: number;
  dispatchTimer?: ReturnType<typeof setTimeout>;
  startTimer?: ReturnType<typeof setTimeout>;
  endTimer?: ReturnType<typeof setTimeout>;
  keepAliveTimer?: ReturnType<typeof setInterval>;
};

export class SpeechOutputController {
  private active: ActiveSpeech | null = null;
  private queueNeedsReset = false;
  private adapter: SpeechAdapter;
  private report: (result: SpeechResult) => void;
  private startTimeout: number;
  private endTimeout: number;
  private cancelDelayMs: number;
  private keepAliveMs: number;

  constructor(
    adapter: SpeechAdapter,
    report: (result: SpeechResult) => void,
    startTimeout = 5000,
    endTimeout = 30000,
    options: SpeechControllerOptions = {},
  ) {
    this.adapter = adapter;
    this.report = report;
    this.startTimeout = startTimeout;
    this.endTimeout = endTimeout;
    this.cancelDelayMs = options.cancelDelayMs ?? 0;
    this.keepAliveMs = options.keepAliveMs ?? 0;
  }

  /** True whenever playback is requested or actively speaking (used to lock out mic capture). */
  isSpeaking(): boolean {
    return this.active !== null;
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

    const replacedPrevious = previous !== null;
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

    const requestedAt = performance.now();
    const active: ActiveSpeech = { utterance, context };
    this.active = active;

    const finish = (phase: SpeechPhase, detail?: string) => {
      if (this.active !== active) return;
      this.clear(active);
      if (phase === 'PLAYBACK_TIMEOUT') this.resetQueue();
      const startedAt = active.startedAt;
      this.report({
        phase, context, detail,
        ...(startedAt === undefined ? {} : {
          startupMs: Math.round(startedAt - requestedAt),
          playbackMs: Math.round(performance.now() - startedAt),
        }),
      });
    };

    utterance.onstart = () => {
      if (this.active !== active || active.startedAt !== undefined) return;
      active.startedAt = performance.now();
      clearTimeout(active.startTimer);
      active.endTimer = setTimeout(
        () => finish('PLAYBACK_TIMEOUT', 'Playback did not finish in time.'),
        this.endTimeout,
      );
      if (this.keepAliveMs > 0 && this.adapter.resume) {
        active.keepAliveTimer = setInterval(() => {
          if (this.active !== active) return;
          try {
            if (!this.adapter.isPaused || this.adapter.isPaused()) this.adapter.resume?.();
          } catch {
            // Keep-alive is best-effort only.
          }
        }, this.keepAliveMs);
      }
      this.report({ phase: 'PLAYBACK_STARTED', context, startupMs: Math.round(active.startedAt - requestedAt) });
    };
    utterance.onend = () => {
      if (active.startedAt !== undefined) finish('PLAYBACK_COMPLETED');
      else finish('PLAYBACK_FAILED', 'Playback ended without a start event.');
    };
    utterance.onerror = event => finish('PLAYBACK_FAILED', event.error || 'Speech playback failed.');
    active.startTimer = setTimeout(
      () => finish('PLAYBACK_TIMEOUT', 'No playback start event was received.'),
      this.startTimeout,
    );
    this.report({ phase: 'PLAYBACK_REQUESTED', context });

    const dispatch = () => {
      if (this.active !== active) return;
      try {
        if (this.adapter.isPaused?.()) this.adapter.resume?.();
        this.adapter.speak(utterance);
      } catch (error) {
        if (this.active !== active) return;
        this.clear(active);
        this.resetQueue();
        this.report({ phase: 'PLAYBACK_FAILED', context, detail: String(error) });
      }
    };

    if (replacedPrevious && this.cancelDelayMs > 0) {
      active.dispatchTimer = setTimeout(dispatch, this.cancelDelayMs);
    } else {
      dispatch();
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
    clearTimeout(active.dispatchTimer);
    clearTimeout(active.startTimer);
    clearTimeout(active.endTimer);
    if (active.keepAliveTimer !== undefined) clearInterval(active.keepAliveTimer);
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
