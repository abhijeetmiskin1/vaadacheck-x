type TurnEnd = 'pause' | 'no-speech';

const SPEECH_START_MS = 100;
const SPEECH_PAUSE_MS = 1450;
const NO_SPEECH_MS = 10000;
const MIN_SPEECH_LEVEL = 0.007;

export class RecordingPause {
  private readonly startedAt: number;
  private soundSince: number | null = null;
  private lastSpeech: number | null = null;
  private noiseLevel = 0.002;

  constructor(startedAt: number) {
    this.startedAt = startedAt;
  }

  observe(level: number, now: number): TurnEnd | undefined {
    if (level >= Math.max(MIN_SPEECH_LEVEL, this.noiseLevel * 3)) {
      this.soundSince ??= now;
      if (this.lastSpeech !== null || now - this.soundSince >= SPEECH_START_MS) {
        this.lastSpeech = now;
      }
    } else {
      this.soundSince = null;
      this.noiseLevel = this.noiseLevel * 0.94 + level * 0.06;
      if (this.lastSpeech !== null && now - this.lastSpeech >= SPEECH_PAUSE_MS) return 'pause';
    }
    if (this.lastSpeech === null && now - this.startedAt >= NO_SPEECH_MS) return 'no-speech';
  }
}

/** Observe the same stream as MediaRecorder without playing it or sending samples anywhere. */
export class RecordingPauseMonitor {
  private readonly context = new AudioContext();
  private input?: MediaStreamAudioSourceNode;
  private analyser?: AnalyserNode;
  private timer?: number;
  private closed = false;

  constructor() {
    // Safari can require resume() during the microphone button's user gesture.
    void this.context.resume().catch(() => {});
  }

  watch(stream: MediaStream, onReady: () => void, onEnd: (reason: TurnEnd) => void): void {
    this.input = this.context.createMediaStreamSource(stream);
    const analyser = this.context.createAnalyser();
    this.analyser = analyser;
    analyser.fftSize = 2048;
    this.input.connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    let pause: RecordingPause | undefined;

    this.timer = window.setInterval(() => {
      if (this.context.state !== 'running') return;
      const now = performance.now();
      if (!pause) {
        pause = new RecordingPause(now);
        onReady();
      }
      analyser.getFloatTimeDomainData(samples);
      let power = 0;
      for (const sample of samples) power += sample * sample;
      const reason = pause.observe(Math.sqrt(power / samples.length), now);
      if (reason) {
        this.close();
        onEnd(reason);
      }
    }, 50);
  }

  close(): void {
    if (this.closed) return;
    this.closed = true;
    if (this.timer !== undefined) window.clearInterval(this.timer);
    this.timer = undefined;
    this.input?.disconnect();
    this.analyser?.disconnect();
    this.input = undefined;
    this.analyser = undefined;
    if (this.context.state !== 'closed') void this.context.close().catch(() => {});
  }
}
