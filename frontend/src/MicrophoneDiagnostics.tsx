import { useEffect, useRef, useState } from 'react';

const MAX_SECONDS = 8;
const FORMATS = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'];

export function createVoiceRecorder(stream: MediaStream): MediaRecorder {
  for (const mimeType of FORMATS) {
    if (!MediaRecorder.isTypeSupported(mimeType)) continue;
    try { return new MediaRecorder(stream, { mimeType }); }
    catch (error) {
      if (!(error instanceof DOMException) || error.name !== 'NotSupportedError') throw error;
    }
  }
  return new MediaRecorder(stream);
}

type Summary = {
  microphone: string;
  format: string;
  settings: MediaTrackSettings;
  analyserRate?: number;
  durationSeconds: number;
  peak: number | null;
  quietWindows: number;
  clippingWindows: number;
  windows: number;
};

type AsrCheckResult = {
  transcript: string;
  suggested_transcript?: string | null;
  language?: string;
  uncertain?: boolean;
  uncertainty_reasons?: string[];
  timings_ms?: { decode_ms?: number; asr_ms?: number };
  audio_diagnostics?: {
    rms_dbfs?: number | null;
    peak_amplitude?: number;
    clipped?: boolean;
    mostly_silent?: boolean;
    warnings?: string[];
  };
};

type Recording = {
  audioContext?: AudioContext;
  stream?: MediaStream;
  recorder?: MediaRecorder;
  meterTimer?: number;
  stopTimer?: number;
};

type Props = {
  disabled: boolean;
  active: boolean;
  onActiveChange: (active: boolean) => void;
  recognitionLanguage?: 'auto' | 'hi' | 'en';
};

function release(recording: Recording) {
  window.clearInterval(recording.meterTimer);
  window.clearTimeout(recording.stopTimer);
  recording.stream?.getTracks().forEach(track => track.stop());
  if (recording.audioContext && recording.audioContext.state !== 'closed') {
    void recording.audioContext.close().catch(() => {});
  }
}

function browserSetting(value: boolean | undefined) {
  return value === undefined ? 'Not reported' : value ? 'On' : 'Off';
}

function captureAssessment(summary: Summary): string {
  if (summary.peak === null) return 'Listen to your clip above to verify microphone clarity.';
  if (summary.peak < 0.015 || (summary.windows > 0 && summary.quietWindows / summary.windows > 0.85)) {
    return 'Capture is very quiet. Check your input device or speak closer to the microphone.';
  }
  if (summary.clippingWindows > 3 || summary.peak >= 0.99) {
    return 'Capture shows clipping. Lower input gain or move slightly back from the microphone.';
  }
  return 'Capture level looks clear. Listen to the clip to confirm intelligibility.';
}

export function MicrophoneDiagnostics({ disabled, active, onActiveChange, recognitionLanguage = 'auto' }: Props) {
  const operation = useRef<Recording | null>(null);
  const objectUrl = useRef('');
  const clipBlob = useRef<Blob | null>(null);
  const clipRef = useRef<HTMLAudioElement>(null);
  const [preview, setPreview] = useState('');
  const [recording, setRecording] = useState(false);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState('');
  const [asrChecking, setAsrChecking] = useState(false);
  const [asrResult, setAsrResult] = useState<AsrCheckResult | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    if (disabled || active) clipRef.current?.pause();
  }, [disabled, active]);

  async function refreshDevices() {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    try {
      const list = await navigator.mediaDevices.enumerateDevices();
      setDevices(list.filter(d => d.kind === 'audioinput'));
    } catch {
      // Device enumeration is optional.
    }
  }

  function discard() {
    clipRef.current?.pause();
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
    objectUrl.current = '';
    clipBlob.current = null;
    setPreview('');
    setSummary(null);
    setAsrResult(null);
  }

  useEffect(() => () => {
    const current = operation.current;
    operation.current = null;
    if (current) release(current);
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
  }, []);

  function complete(current: Recording) {
    if (operation.current !== current) return false;
    operation.current = null;
    release(current);
    setRecording(false);
    onActiveChange(false);
    return true;
  }

  function closeDiagnostics() {
    if (operation.current) complete(operation.current);
    discard();
    setError('');
  }

  async function testClipRecognition() {
    const clip = clipBlob.current;
    if (!clip || asrChecking || active) return;
    setAsrChecking(true);
    setError('');
    setAsrResult(null);
    try {
      const form = new FormData();
      form.append('file', clip, 'diagnostic-clip');
      form.append('language', recognitionLanguage);
      const response = await fetch('/api/voice/transcribe', { method: 'POST', body: form });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Local transcription check failed.');
      setAsrResult(data);
    } catch (cause) {
      setError(String(cause));
    } finally {
      setAsrChecking(false);
    }
  }

  async function start() {
    if (disabled || active || operation.current) return;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder !== 'function') {
      setError('This browser cannot record here. Open the app on localhost or HTTPS in a browser with microphone support.');
      return;
    }

    discard();
    setError('');
    const current: Recording = {};
    operation.current = current;
    onActiveChange(true);
    let startedAt = 0;
    let peak = 0, quietWindows = 0, clippingWindows = 0, windows = 0;
    try {
      current.audioContext = new AudioContext();
      void current.audioContext.resume().catch(() => {});
    } catch {
      // Playback provides the primary recording check if a level meter is unavailable.
    }

    try {
      const audioConstraints: MediaTrackConstraints | boolean = selectedDeviceId
        ? { deviceId: { exact: selectedDeviceId } }
        : true;
      const stream = await navigator.mediaDevices.getUserMedia({ audio: audioConstraints });
      current.stream = stream;
      if (operation.current !== current) { release(current); return; }
      void refreshDevices();
      const [track] = stream.getAudioTracks();
      const microphone = track.label || 'Browser default';
      const settings = track.getSettings();
      const chunks: Blob[] = [];
      const recorder = createVoiceRecorder(stream);
      current.recorder = recorder;
      recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      recorder.onerror = () => {
        if (complete(current)) setError('Recording interrupted. Check the selected microphone and try again.');
      };
      recorder.onstop = () => {
        const durationSeconds = Math.max(0, (performance.now() - startedAt) / 1000);
        if (!complete(current)) return;
        const clip = new Blob(chunks, { type: recorder.mimeType || chunks[0]?.type });
        if (!clip.size) {
          setError('No audio was captured. Check the browser’s microphone permissions and input device.');
          return;
        }
        clipBlob.current = clip;
        const address = URL.createObjectURL(clip);
        objectUrl.current = address;
        setPreview(address);
        setSummary({
          microphone, settings,
          format: clip.type || 'Not reported', analyserRate: current.audioContext?.sampleRate,
          durationSeconds, peak: windows ? peak : null, windows, quietWindows, clippingWindows,
        });
      };

      recorder.start();
      startedAt = performance.now();
      setRecording(true);
      current.stopTimer = window.setTimeout(() => {
        if (recorder.state === 'recording') recorder.stop();
      }, MAX_SECONDS * 1000);

      const context = current.audioContext;
      if (context) try {
        const input = context.createMediaStreamSource(stream);
        const analyser = context.createAnalyser();
        const mute = context.createGain();
        mute.gain.value = 0;
        input.connect(analyser).connect(mute).connect(context.destination);
        const samples = new Float32Array(analyser.fftSize);
        current.meterTimer = window.setInterval(() => {
          if (context.state !== 'running') return;
          analyser.getFloatTimeDomainData(samples);
          let max = 0, power = 0;
          for (const sample of samples) {
            max = Math.max(max, Math.abs(sample));
            power += sample * sample;
          }
          windows++;
          peak = Math.max(max, peak);
          if (max >= 0.99) clippingWindows++;
          if (Math.sqrt(power / samples.length) < 0.007) quietWindows++;
        }, 50);
      } catch {
        // A browser may support recording while its analyser is unavailable.
      }
    } catch (cause) {
      if (!complete(current)) return;
      const denied = cause instanceof DOMException && (cause.name === 'NotAllowedError' || cause.name === 'SecurityError');
      setError(denied
        ? 'Allow microphone access in this browser’s site settings and try again.'
        : 'The microphone could not start. Check the browser’s selected input and close other recording apps.');
    }
  }

  const settings = summary?.settings;
  return <details onToggle={event => {
    if (event.currentTarget.open) void refreshDevices();
    else closeDiagnostics();
  }}>
    <summary>Microphone check</summary>
    <p>Record up to {MAX_SECONDS} seconds of fictional speech and listen to how your microphone captured it. This clip stays in this tab and is discarded on close, replacement or reload.</p>
    {devices.length > 0 && <label className="language-select">
      Input microphone
      <select value={selectedDeviceId} onChange={e => setSelectedDeviceId(e.target.value)} disabled={disabled || active}>
        <option value="">Browser default</option>
        {devices.map((d, idx) => <option key={d.deviceId || idx} value={d.deviceId}>{d.label || `Microphone ${idx + 1}`}</option>)}
      </select>
    </label>}
    <button type="button" disabled={disabled || active} onClick={() => void start()}>Record test clip</button>
    {active && <button type="button" onClick={() => {
      const current = operation.current;
      if (!current) return;
      if (current.recorder?.state === 'recording') current.recorder.stop();
      else complete(current);
    }}>{recording ? 'Stop recording' : 'Cancel microphone request'}</button>}
    {active && <p role="status">{recording ? 'Recording test clip.' : 'Requesting microphone access.'}</p>}
    {error && <p role="alert">{error}</p>}
    {preview && <>
      <audio ref={clipRef} controls src={preview} aria-label="Replay your test clip" onPlay={event => {
        if (disabled || active) event.currentTarget.pause();
      }} />
      <button type="button" disabled={asrChecking || active} onClick={() => void testClipRecognition()}>
        {asrChecking ? 'Checking local recognition…' : 'Test local recognition on this clip'}
      </button>
      <button type="button" onClick={discard}>Discard test clip</button>
    </>}
    {summary && <>
      <p role="status"><strong>{captureAssessment(summary)}</strong></p>
      <dl>
        <dt>Microphone</dt><dd>{summary.microphone}</dd>
        <dt>Format and capture time</dt><dd>{summary.format}, {summary.durationSeconds.toFixed(1)} seconds</dd>
        <dt>Input sample rate and channels</dt><dd>{settings?.sampleRate ? `${settings.sampleRate} Hz` : 'Rate not reported'}, {settings?.channelCount ?? 'channel count not reported'}</dd>
        <dt>Meter sample rate</dt><dd>{summary.analyserRate ? `${summary.analyserRate} Hz` : 'Unavailable'}</dd>
        <dt>Peak and quiet periods</dt><dd>{summary.peak === null ? 'Meter unavailable' : `${summary.peak.toFixed(3)} of full scale, ${summary.clippingWindows} near-clipping and ${summary.quietWindows} quiet windows out of ${summary.windows}`}</dd>
        <dt>Echo cancellation</dt><dd>{browserSetting(settings?.echoCancellation)}</dd>
        <dt>Noise suppression</dt><dd>{browserSetting(settings?.noiseSuppression)}</dd>
        <dt>Automatic gain control</dt><dd>{browserSetting(settings?.autoGainControl)}</dd>
      </dl>
    </>}
    {asrResult && <dl>
      <dt>Raw local transcript</dt><dd>{asrResult.transcript}</dd>
      {asrResult.suggested_transcript && <><dt>Domain recovery suggestion</dt><dd>{asrResult.suggested_transcript}</dd></>}
      <dt>Detected language &amp; uncertainty</dt><dd>{asrResult.language || 'unknown'}{asrResult.uncertain ? ` · uncertain (${(asrResult.uncertainty_reasons || []).join(', ')})` : ' · confident'}</dd>
      {asrResult.audio_diagnostics && <><dt>Server audio signal</dt><dd>RMS {asrResult.audio_diagnostics.rms_dbfs ?? 'n/a'} dBFS, peak {asrResult.audio_diagnostics.peak_amplitude ?? 'n/a'}{asrResult.audio_diagnostics.warnings?.length ? ` · ${asrResult.audio_diagnostics.warnings.join(', ')}` : ' · clean'}</dd></>}
      {asrResult.timings_ms && <><dt>Local decode / ASR time</dt><dd>{asrResult.timings_ms.decode_ms ?? 0} ms decode, {asrResult.timings_ms.asr_ms ?? 0} ms ASR</dd></>}
    </dl>}
  </details>;
}
