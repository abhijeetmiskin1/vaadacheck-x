import test from 'node:test';
import assert from 'node:assert/strict';
import { detectAudioContainer, prepareAudioUpload } from '../src/audioCapture.ts';

const WEBM_BYTES = new Uint8Array([0x1a, 0x45, 0xdf, 0xa3, 0x9f, 0x42, 0x86, 0x81, 0x01, 0x00, 0x00, 0x00]);
const OGG_BYTES = new Uint8Array([0x4f, 0x67, 0x67, 0x53, 0x00, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]);
const WAV_BYTES = new Uint8Array([0x52, 0x49, 0x46, 0x46, 0x24, 0x00, 0x00, 0x00, 0x57, 0x41, 0x56, 0x45]);
const MP4_FTYP_BYTES = new Uint8Array([0x00, 0x00, 0x00, 0x18, 0x66, 0x74, 0x79, 0x70, 0x4d, 0x34, 0x41, 0x20]);
const MP4_WIDE_BYTES = new Uint8Array([0x00, 0x00, 0x00, 0x08, 0x77, 0x69, 0x64, 0x65, 0x00, 0x00, 0x00, 0x10]);
const GARBAGE_BYTES = new Uint8Array([0x48, 0x65, 0x6c, 0x6c, 0x6f, 0x20, 0x77, 0x6f, 0x72, 0x6c, 0x64, 0x21]);

test('detectAudioContainer identifies supported Chromium and Safari container signatures', () => {
  assert.equal(detectAudioContainer(WEBM_BYTES), 'webm');
  assert.equal(detectAudioContainer(OGG_BYTES), 'ogg');
  assert.equal(detectAudioContainer(WAV_BYTES), 'wav');
  assert.equal(detectAudioContainer(MP4_FTYP_BYTES), 'mp4');
  assert.equal(detectAudioContainer(MP4_WIDE_BYTES), 'mp4');
  assert.equal(detectAudioContainer(GARBAGE_BYTES), null);
  assert.equal(detectAudioContainer(new Uint8Array([0x00, 0x01])), null);
});

test('prepareAudioUpload aligns MIME type and extension to verified container bytes', async () => {
  // Chromium WebM with codecs parameter
  const webmRes = await prepareAudioUpload(
    [new Blob([WEBM_BYTES], { type: 'audio/webm;codecs=opus' })],
    'audio/webm;codecs=opus',
    'promise-audio',
  );
  assert.equal(webmRes.ok, true);
  if (webmRes.ok) {
    assert.equal(webmRes.mediaType, 'audio/webm');
    assert.equal(webmRes.filename, 'promise-audio.webm');
    assert.equal(webmRes.blob.type, 'audio/webm');
  }

  // Safari MP4 where MediaRecorder.mimeType is blank or video/mp4
  const safariRes = await prepareAudioUpload(
    [new Blob([], { type: '' }), new Blob([MP4_FTYP_BYTES], { type: 'video/mp4' })],
    '',
    'promise-audio',
  );
  assert.equal(safariRes.ok, true);
  if (safariRes.ok) {
    assert.equal(safariRes.mediaType, 'audio/mp4');
    assert.equal(safariRes.filename, 'promise-audio.m4a');
    assert.equal(safariRes.blob.type, 'audio/mp4');
  }

  // Safari QuickTime wide-box MP4
  const safariWideRes = await prepareAudioUpload(
    [new Blob([MP4_WIDE_BYTES], { type: 'audio/x-m4a' })],
    'audio/mp4',
    'diagnostic-clip',
  );
  assert.equal(safariWideRes.ok, true);
  if (safariWideRes.ok) {
    assert.equal(safariWideRes.mediaType, 'audio/mp4');
    assert.equal(safariWideRes.filename, 'diagnostic-clip.m4a');
  }
});

test('prepareAudioUpload safely rejects empty and malformed recordings without relabeling', async () => {
  const emptyRes = await prepareAudioUpload([], 'audio/webm', 'promise-audio');
  assert.equal(emptyRes.ok, false);

  const malformedRes = await prepareAudioUpload(
    [new Blob([GARBAGE_BYTES], { type: 'audio/webm' })],
    'audio/webm',
    'promise-audio',
  );
  assert.equal(malformedRes.ok, false);
});
