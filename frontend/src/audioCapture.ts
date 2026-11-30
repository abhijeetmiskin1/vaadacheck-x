/**
 * Shared browser audio recording contract between the frontend MediaRecorder
 * pipeline and backend /api/voice/transcribe validation.
 *
 * Inspects actual container magic bytes without relabeling invalid data,
 * handles Chromium/Safari MIME differences, and attaches matching extensions.
 */

export type AudioContainer = 'webm' | 'ogg' | 'wav' | 'mp4' | 'mp3' | 'aac';

export const PREFERRED_AUDIO_FORMATS: readonly string[] = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/mp4;codecs=mp4a.40.2',
  'audio/mp4',
  'audio/ogg;codecs=opus',
  'audio/ogg',
];

export const CONTAINER_CONTRACT: Record<AudioContainer, { mediaType: string; extension: string }> = {
  webm: { mediaType: 'audio/webm', extension: 'webm' },
  ogg: { mediaType: 'audio/ogg', extension: 'ogg' },
  wav: { mediaType: 'audio/wav', extension: 'wav' },
  mp4: { mediaType: 'audio/mp4', extension: 'm4a' },
  mp3: { mediaType: 'audio/mpeg', extension: 'mp3' },
  aac: { mediaType: 'audio/aac', extension: 'aac' },
};

const ISO_BMFF_BOXES = new Set(['ftyp', 'styp', 'moov', 'mdat', 'free', 'wide']);

export function createVoiceRecorder(stream: MediaStream): MediaRecorder {
  for (const mimeType of PREFERRED_AUDIO_FORMATS) {
    if (typeof MediaRecorder.isTypeSupported === 'function' && !MediaRecorder.isTypeSupported(mimeType)) {
      continue;
    }
    try {
      return new MediaRecorder(stream, { mimeType });
    } catch (error) {
      if (!(error instanceof DOMException) || error.name !== 'NotSupportedError') throw error;
    }
  }
  return new MediaRecorder(stream);
}

/** Identify supported audio container bytes (mirrors backend/voice.py recording_format). */
export function detectAudioContainer(bytes: Uint8Array): AudioContainer | null {
  if (bytes.length < 4) return null;
  // EBML / WebM
  if (bytes[0] === 0x1a && bytes[1] === 0x45 && bytes[2] === 0xdf && bytes[3] === 0xa3) {
    return 'webm';
  }
  // OggS
  if (bytes[0] === 0x4f && bytes[1] === 0x67 && bytes[2] === 0x67 && bytes[3] === 0x53) {
    return 'ogg';
  }
  // RIFF/RF64 + WAVE
  if (
    bytes.length >= 12 &&
    bytes[0] === 0x52 &&
    ((bytes[1] === 0x49 && bytes[2] === 0x46 && bytes[3] === 0x46) ||
      (bytes[1] === 0x46 && bytes[2] === 0x36 && bytes[3] === 0x34)) &&
    bytes[8] === 0x57 && bytes[9] === 0x41 && bytes[10] === 0x56 && bytes[11] === 0x45
  ) {
    return 'wav';
  }
  // ISO-BMFF / QuickTime MP4/M4A
  if (bytes.length >= 8) {
    const boxSize = ((bytes[0] << 24) | (bytes[1] << 16) | (bytes[2] << 8) | bytes[3]) >>> 0;
    const boxType = String.fromCharCode(bytes[4], bytes[5], bytes[6], bytes[7]);
    if ((boxSize >= 8 || boxSize === 1) && ISO_BMFF_BOXES.has(boxType)) {
      return 'mp4';
    }
  }
  // ID3 MP3
  if (bytes[0] === 0x49 && bytes[1] === 0x44 && bytes[2] === 0x33) {
    return 'mp3';
  }
  // ADTS AAC or MPEG frame sync
  if (bytes[0] === 0xff) {
    if ((bytes[1] & 0xf6) === 0xf0) return 'aac';
    if ((bytes[1] & 0xe0) === 0xe0 && (bytes[1] & 0x06) !== 0) return 'mp3';
  }
  return null;
}

export type PreparedAudioUpload =
  | { ok: true; blob: Blob; filename: string; mediaType: string; container: AudioContainer }
  | { ok: false; error: string };

/**
 * Assemble recorded chunks into a validated upload Blob whose MIME type and
 * filename extension match the verified container signature.
 */
export async function prepareAudioUpload(
  chunks: readonly Blob[],
  recorderMimeType: string,
  baseName = 'promise-audio',
): Promise<PreparedAudioUpload> {
  const nonEmpty = chunks.filter(chunk => chunk.size > 0);
  if (!nonEmpty.length) {
    return { ok: false, error: 'No audio was captured. Check the microphone and try again.' };
  }
  const chunkType = nonEmpty.find(c => c.type)?.type || '';
  const rawType = (chunkType || recorderMimeType || '').split(';', 1)[0].trim().toLowerCase();
  const assembled = new Blob(nonEmpty, { type: rawType || undefined });
  if (!assembled.size) {
    return { ok: false, error: 'No audio was captured. Check the microphone and try again.' };
  }
  const headerBuffer = await assembled.slice(0, 16).arrayBuffer();
  const container = detectAudioContainer(new Uint8Array(headerBuffer));
  if (!container) {
    return {
      ok: false,
      error: 'The recording was incomplete or too short to read. Please speak again or check your microphone.',
    };
  }
  const contract = CONTAINER_CONTRACT[container];
  const finalBlob = assembled.type === contract.mediaType
    ? assembled
    : new Blob(nonEmpty, { type: contract.mediaType });
  return {
    ok: true,
    blob: finalBlob,
    filename: `${baseName}.${contract.extension}`,
    mediaType: contract.mediaType,
    container,
  };
}
