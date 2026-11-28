import { useCallback, useEffect, useRef, useState } from 'react';
import './document-capture.css';

export type DocumentCaptureProps = {
  onComplete(file: File): void;
  onCancel(): void;
  onSpeak?: (text: string) => void;
};

type CapturePage = {
  id: string;
  blob: Blob;
  width: number;
  height: number;
  warnings: string[];
  source: 'camera' | 'upload';
};

type CameraState = 'idle' | 'requesting' | 'ready' | 'error';

const MAX_PDF_BYTES = 12 * 1024 * 1024;
const MAX_INPUT_BYTES = 12 * 1024 * 1024;
const JPEG_QUALITY = 0.84;
const MAX_PAGES = 100;

function stopTracks(stream: MediaStream | null): void {
  stream?.getTracks().forEach((track) => track.stop());
}

function cameraErrorMessage(error: unknown): string {
  const name = error instanceof DOMException ? error.name : '';
  if (name === 'NotAllowedError' || name === 'SecurityError') {
    return 'Camera access was blocked. Allow camera access in your browser, or upload page images instead.';
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
    return 'No camera was found. You can upload page images instead.';
  }
  if (name === 'NotReadableError' || name === 'TrackStartError') {
    return 'The camera is busy or unavailable. Close other camera apps, then try again or upload images.';
  }
  return 'The camera could not start. You can still upload page images instead.';
}

function canvasBlob(canvas: HTMLCanvasElement, quality = JPEG_QUALITY): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error('The image could not be prepared in this browser.'));
    }, 'image/jpeg', quality);
  });
}

async function inspectPage(blob: Blob, width: number, height: number): Promise<string[]> {
  const warnings: string[] = [];
  if (width < 1000 || height < 1200) {
    warnings.push('Resolution may be low for small print. Check that the page text is readable.');
  }
  let bitmap: ImageBitmap | null = null;
  try {
    bitmap = await createImageBitmap(blob);
    const maxSide = 112;
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
    const sampleWidth = Math.max(3, Math.round(bitmap.width * scale));
    const sampleHeight = Math.max(3, Math.round(bitmap.height * scale));
    const canvas = document.createElement('canvas');
    canvas.width = sampleWidth;
    canvas.height = sampleHeight;
    const context = canvas.getContext('2d', { willReadFrequently: true });
    if (!context) return warnings;
    context.drawImage(bitmap, 0, 0, sampleWidth, sampleHeight);
    const pixels = context.getImageData(0, 0, sampleWidth, sampleHeight).data;
    const luminance = new Float32Array(sampleWidth * sampleHeight);
    let total = 0;
    for (let i = 0, pixel = 0; i < pixels.length; i += 4, pixel += 1) {
      const value = pixels[i] * 0.2126 + pixels[i + 1] * 0.7152 + pixels[i + 2] * 0.0722;
      luminance[pixel] = value;
      total += value;
    }
    const average = total / luminance.length;
    if (average < 68) warnings.push('This page looks quite dark. More light may make the text easier to read.');
    const nearWhite = luminance.filter((value) => value > 250).length / luminance.length;
    const darkPixels = luminance.filter((value) => value < 35).length / luminance.length;
    if (nearWhite > 0.995 && darkPixels < 0.002) {
      warnings.push('The image may be overexposed. Check that faint text is still visible.');
    }

    // A small-image Laplacian-variance check is only a rough blur hint; document
    // texture, camera sharpening, and perspective can all affect its result.
    let laplacianTotal = 0;
    let laplacianSquaredTotal = 0;
    let samples = 0;
    for (let y = 1; y < sampleHeight - 1; y += 1) {
      for (let x = 1; x < sampleWidth - 1; x += 1) {
        const at = y * sampleWidth + x;
        const laplacian = luminance[at - 1] + luminance[at + 1] +
          luminance[at - sampleWidth] + luminance[at + sampleWidth] - 4 * luminance[at];
        laplacianTotal += laplacian;
        laplacianSquaredTotal += laplacian * laplacian;
        samples += 1;
      }
    }
    const mean = laplacianTotal / Math.max(samples, 1);
    const variance = laplacianSquaredTotal / Math.max(samples, 1) - mean * mean;
    if (variance < 85) warnings.push('Possible blur. Review the small text yourself or retake this page.');
  } catch {
    // Image-quality checks are advisory. A decode limitation must not discard a page.
  } finally {
    bitmap?.close();
  }
  return warnings;
}

async function imageFileToJpeg(file: File): Promise<{ blob: Blob; width: number; height: number }> {
  if (file.size > MAX_INPUT_BYTES) throw new Error('Each page image must be 12 MB or smaller.');
  if (!['image/jpeg', 'image/png'].includes(file.type)) {
    throw new Error('Choose a JPEG or PNG image for each page.');
  }
  const bitmap = await createImageBitmap(file);
  try {
    if (bitmap.width * bitmap.height > 20_000_000) {
      throw new Error('Images are limited to 20 megapixels. Choose a smaller image.');
    }
    const canvas = document.createElement('canvas');
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    const context = canvas.getContext('2d');
    if (!context) throw new Error('This browser could not prepare the page image.');
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0);
    return { blob: await canvasBlob(canvas, 0.9), width: bitmap.width, height: bitmap.height };
  } finally {
    bitmap.close();
  }
}

function ascii(value: string): Uint8Array {
  const result = new Uint8Array(value.length);
  for (let i = 0; i < value.length; i += 1) result[i] = value.charCodeAt(i) & 0xff;
  return result;
}

function joinBytes(parts: Uint8Array[]): Uint8Array {
  const result = new Uint8Array(parts.reduce((total, part) => total + part.byteLength, 0));
  let offset = 0;
  for (const part of parts) {
    result.set(part, offset);
    offset += part.byteLength;
  }
  return result;
}

async function jpegPagesToPdf(pages: CapturePage[]): Promise<Blob> {
  const imageBytes = await Promise.all(pages.map(async (page) => new Uint8Array(await page.blob.arrayBuffer())));
  const objectParts = new Map<number, Uint8Array[]>();
  const pageIds = pages.map((_, index) => 3 + index * 3);
  const kids = pageIds.map((id) => `${id} 0 R`).join(' ');
  objectParts.set(1, [ascii('<< /Type /Catalog /Pages 2 0 R >>')]);
  objectParts.set(2, [ascii(`<< /Type /Pages /Kids [${kids}] /Count ${pages.length} >>`)]);

  pages.forEach((page, index) => {
    const pageId = pageIds[index];
    const contentId = pageId + 1;
    const imageId = pageId + 2;
    const width = Math.max(1, Math.round(page.width));
    const height = Math.max(1, Math.round(page.height));
    const content = ascii(`q\n${width} 0 0 ${height} 0 0 cm\n/Im0 Do\nQ\n`);
    objectParts.set(pageId, [ascii(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${width} ${height}] /Resources << /XObject << /Im0 ${imageId} 0 R >> >> /Contents ${contentId} 0 R >>`)]);
    objectParts.set(contentId, [ascii(`<< /Length ${content.byteLength} >>\nstream\n`), content, ascii('endstream')]);
    objectParts.set(imageId, [
      ascii(`<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${imageBytes[index].byteLength} >>\nstream\n`),
      imageBytes[index],
      ascii('\nendstream'),
    ]);
  });

  const header = joinBytes([ascii('%PDF-1.4\n%'), new Uint8Array([0xe2, 0xe3, 0xcf, 0xd3]), ascii('\n')]);
  const maxId = 2 + pages.length * 3;
  const parts: Uint8Array[] = [header];
  const offsets = new Array<number>(maxId + 1).fill(0);
  let byteOffset = header.byteLength;
  for (let id = 1; id <= maxId; id += 1) {
    const body = objectParts.get(id);
    if (!body) throw new Error('The PDF page could not be assembled.');
    const object = [ascii(`${id} 0 obj\n`), ...body, ascii('\nendobj\n')];
    offsets[id] = byteOffset;
    parts.push(...object);
    byteOffset += object.reduce((sum, part) => sum + part.byteLength, 0);
  }
  const xrefOffset = byteOffset;
  const xref = ['xref\n', `0 ${maxId + 1}\n`, '0000000000 65535 f \n'];
  for (let id = 1; id <= maxId; id += 1) xref.push(`${String(offsets[id]).padStart(10, '0')} 00000 n \n`);
  const trailer = `trailer\n<< /Size ${maxId + 1} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`;
  parts.push(ascii(xref.join('')), ascii(trailer));
  return new Blob(parts, { type: 'application/pdf' });
}

function PagePreview({ page, index, count, onMove, onRemove, onRetake, onUploadReplacement, busy }: {
  page: CapturePage;
  index: number;
  count: number;
  busy: boolean;
  onMove(delta: number): void;
  onRemove(): void;
  onRetake(): void;
  onUploadReplacement(): void;
}) {
  const [previewUrl, setPreviewUrl] = useState('');
  useEffect(() => {
    const url = URL.createObjectURL(page.blob);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [page.blob]);

  return (
    <li className="document-capture__page">
      {previewUrl && <img className="document-capture__thumbnail" src={previewUrl} alt={`Preview of captured page ${index + 1}`} />}
      <div className="document-capture__page-info">
        <h3>Page {index + 1}</h3>
        <p>{page.width} × {page.height} pixels · {page.source === 'camera' ? 'Camera image' : 'Uploaded image'}</p>
        {page.warnings.length > 0 ? (
          <ul className="document-capture__warnings" aria-label={`Image quality reminders for page ${index + 1}`}>
            {page.warnings.map((warning) => <li key={warning}>{warning}</li>)}
          </ul>
        ) : <p className="document-capture__quality">No simple capture warning detected. This does not guarantee OCR accuracy.</p>}
        <div className="document-capture__page-actions">
          <button type="button" onClick={onMove.bind(null, -1)} disabled={busy || index === 0} aria-label={`Move page ${index + 1} earlier`}>Move earlier</button>
          <button type="button" onClick={onMove.bind(null, 1)} disabled={busy || index === count - 1} aria-label={`Move page ${index + 1} later`}>Move later</button>
          <button type="button" onClick={onRetake} disabled={busy} aria-label={`Retake page ${index + 1} with camera`}>Retake</button>
          <button type="button" onClick={onUploadReplacement} disabled={busy} aria-label={`Upload a replacement image for page ${index + 1}`}>Replace image</button>
          <button type="button" className="document-capture__remove" onClick={onRemove} disabled={busy} aria-label={`Remove page ${index + 1}`}>Remove</button>
        </div>
      </div>
    </li>
  );
}

export default function DocumentCapture({ onComplete, onCancel, onSpeak }: DocumentCaptureProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const mountedRef = useRef(false);
  const dismissedRef = useRef(false);
  const requestIdRef = useRef(0);
  const previewAnnouncedRef = useRef(false);
  const [cameraState, setCameraState] = useState<CameraState>('idle');
  const [previewReady, setPreviewReady] = useState(false);
  const [closed, setClosed] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [pages, setPages] = useState<CapturePage[]>([]);
  const [retakeIndex, setRetakeIndex] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const stopCamera = useCallback(() => {
    requestIdRef.current += 1;
    stopTracks(streamRef.current);
    streamRef.current = null;
    previewAnnouncedRef.current = false;
    if (videoRef.current) videoRef.current.srcObject = null;
    if (mountedRef.current) {
      setPreviewReady(false);
      setCameraState('idle');
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    dismissedRef.current = false;
    previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    titleRef.current?.focus();
    return () => {
      mountedRef.current = false;
      dismissedRef.current = true;
      requestIdRef.current += 1;
      stopTracks(streamRef.current);
      streamRef.current = null;
    };
  }, []);

  useEffect(() => {
    const video = videoRef.current;
    const stream = streamRef.current;
    if (!video || !stream || cameraState !== 'ready') return;
    const unavailable = () => {
      if (streamRef.current !== stream || dismissedRef.current) return;
      stopCamera();
      setCameraState('error');
      setCameraError('The camera preview stopped. Try the camera again or upload page images.');
    };
    const tracks = stream.getVideoTracks();
    tracks.forEach((track) => track.addEventListener('ended', unavailable));
    video.srcObject = stream;
    void video.play().catch(unavailable);
    return () => tracks.forEach((track) => track.removeEventListener('ended', unavailable));
  }, [cameraState, stopCamera]);

  const startCamera = async () => {
    if (streamRef.current || cameraState === 'requesting') return;
    setCameraError('');
    setError('');
    setMessage('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraState('error');
      setCameraError('Camera capture is unavailable in this browser. Upload page images instead.');
      return;
    }
    const requestId = ++requestIdRef.current;
    setCameraState('requesting');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1440 } },
      });
      if (!mountedRef.current || dismissedRef.current || requestId !== requestIdRef.current) {
        stopTracks(stream);
        return;
      }
      stopTracks(streamRef.current);
      streamRef.current = stream;
      setCameraState('ready');
    } catch (cameraFailure) {
      if (requestId !== requestIdRef.current || !mountedRef.current) return;
      setCameraState('error');
      setCameraError(cameraErrorMessage(cameraFailure));
    }
  };

  const handlePreviewReady = (video: HTMLVideoElement) => {
    if (!streamRef.current || dismissedRef.current || previewAnnouncedRef.current || !video.videoWidth || !video.videoHeight ||
        video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) return;
    previewAnnouncedRef.current = true;
    setPreviewReady(true);
    setMessage('Camera ready. Keep the whole page in view, then capture it.');
    onSpeak?.('Camera ready. Keep the whole page in view, then capture it.');
  };

  const cancel = () => {
    dismissedRef.current = true;
    setClosed(true);
    stopCamera();
    onCancel();
    previousFocusRef.current?.focus();
  };

  const addJpegPage = async (blob: Blob, width: number, height: number, source: CapturePage['source']) => {
    const page: CapturePage = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      blob,
      width,
      height,
      warnings: await inspectPage(blob, width, height),
      source,
    };
    if (!mountedRef.current || dismissedRef.current) return;
    setPages((current) => {
      if (retakeIndex === null) return [...current, page];
      return current.map((item, index) => index === retakeIndex ? page : item);
    });
    const nextCount = retakeIndex === null ? pages.length + 1 : pages.length;
    setRetakeIndex(null);
    setMessage(`Page ready. ${nextCount} ${nextCount === 1 ? 'page' : 'pages'} in the document.`);
    setError('');
  };

  const capturePage = async () => {
    if (retakeIndex === null && pages.length >= MAX_PAGES) {
      setError('The agreement can contain up to 100 supplied pages.');
      return;
    }
    const video = videoRef.current;
    if (!previewReady || !video || video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) {
      setError('The camera image is not ready yet. Wait briefly and try again.');
      return;
    }
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext('2d');
    if (!context) {
      setError('This browser could not prepare the page image. Try uploading a photo.');
      return;
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    setBusy(true);
    try {
      const jpeg = await canvasBlob(canvas);
      // The exact camera-captured JPEG bytes are stored in the final PDF image stream.
      await addJpegPage(jpeg, canvas.width, canvas.height, 'camera');
    } catch (captureFailure) {
      setError(captureFailure instanceof Error ? captureFailure.message : 'The page could not be captured.');
    } finally {
      setBusy(false);
    }
  };

  const handleFiles = async (files: FileList | null) => {
    if (!files?.length) return;
    setBusy(true);
    setError('');
    stopCamera();
    try {
      const allSelected = Array.from(files);
      const replacingPage = retakeIndex !== null;
      const selected = replacingPage ? allSelected.slice(0, 1) : allSelected;
      if (!replacingPage && pages.length + selected.length > MAX_PAGES) {
        throw new Error('The agreement can contain up to 100 supplied pages.');
      }
      const prepared: CapturePage[] = [];
      for (const file of selected) {
        const { blob, width, height } = await imageFileToJpeg(file);
        if (!mountedRef.current || dismissedRef.current) return;
        prepared.push({
          id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
          blob,
          width,
          height,
          warnings: await inspectPage(blob, width, height),
          source: 'upload',
        });
      }
      if (!mountedRef.current || dismissedRef.current) return;
      setPages((current) => retakeIndex === null
        ? [...current, ...prepared]
        : current.map((item, pageIndex) => pageIndex === retakeIndex ? prepared[0] : item));
      setRetakeIndex(null);
      setMessage(replacingPage
        ? `Page ${(retakeIndex ?? 0) + 1} replaced. Review the page before continuing.`
        : `${selected.length} ${selected.length === 1 ? 'page image' : 'page images'} added. Review their order before continuing.`);
      if (replacingPage && allSelected.length > 1) {
        setMessage(`Page ${(retakeIndex ?? 0) + 1} replaced. Only the first selected image was used.`);
      }
    } catch (uploadFailure) {
      setError(uploadFailure instanceof Error ? uploadFailure.message : 'The selected image could not be prepared.');
    } finally {
      if (mountedRef.current) setBusy(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const movePage = (index: number, delta: number) => {
    setPages((current) => {
      const destination = index + delta;
      if (destination < 0 || destination >= current.length) return current;
      const reordered = [...current];
      [reordered[index], reordered[destination]] = [reordered[destination], reordered[index]];
      return reordered;
    });
  };

  const complete = async () => {
    if (!pages.length || busy) return;
    setBusy(true);
    setError('');
    try {
      const pdf = await jpegPagesToPdf(pages);
      if (pdf.size > MAX_PDF_BYTES) {
        throw new Error('The combined PDF is over 12 MB. Remove pages or capture fewer pages before adding it to the agreement.');
      }
      const file = new File([pdf], `vaadacheck-pages-${Date.now()}.pdf`, { type: 'application/pdf' });
      if (!mountedRef.current || dismissedRef.current) return;
      dismissedRef.current = true;
      setClosed(true);
      stopCamera();
      onComplete(file);
    } catch (pdfFailure) {
      setError(pdfFailure instanceof Error ? pdfFailure.message : 'The pages could not be assembled into a PDF.');
    } finally {
      if (mountedRef.current && !dismissedRef.current) setBusy(false);
    }
  };

  const chooseUpload = () => fileInputRef.current?.click();
  const speakGuidance = () => onSpeak?.('Capture every page in order. Keep the document flat, all corners in view, and text in focus. Check every page before adding it to the agreement.');

  if (closed) return null;

  return (
    <section className="document-capture" aria-labelledby="document-capture-title">
      <header className="document-capture__header">
        <div>
          <p className="document-capture__eyebrow">Document camera</p>
          <h2 id="document-capture-title" ref={titleRef} tabIndex={-1}>Capture agreement pages</h2>
          <p className="document-capture__intro">Photograph each page, review the order, then add them as one PDF. Images stay in this browser until you continue.</p>
        </div>
        <button type="button" className="document-capture__close" onClick={cancel} aria-label="Close document capture">Close</button>
      </header>

      <div className="document-capture__camera">
        <div className="document-capture__video-wrap">
          {cameraState === 'ready' ? (
            <video ref={videoRef} className="document-capture__video" autoPlay muted playsInline
              onLoadedData={(event) => handlePreviewReady(event.currentTarget)}
              aria-label="Live camera preview of the document" />
          ) : (
            <div className="document-capture__camera-placeholder" role="status">
              <span aria-hidden="true">▧</span>
              {cameraState === 'requesting' ? 'Waiting for camera permission…' : 'Camera is off'}
            </div>
          )}
          <p className="document-capture__camera-note">Keep the page flat, all corners visible, and avoid shadows.</p>
        </div>
        <div className="document-capture__camera-actions">
          {cameraState === 'ready' ? (
            <>
              {!previewReady && <span role="status">Waiting for a camera image…</span>}
              <button type="button" className="document-capture__primary" onClick={capturePage} disabled={busy || !previewReady}>Capture {retakeIndex === null ? 'page' : `page ${retakeIndex + 1}`}</button>
              <button type="button" onClick={stopCamera}>Stop camera</button>
            </>
          ) : (
            <button type="button" className="document-capture__primary" onClick={startCamera} disabled={busy || cameraState === 'requesting'}>
              {cameraState === 'requesting' ? 'Requesting camera…' : cameraState === 'error' ? 'Try camera again' : 'Start camera'}
            </button>
          )}
          <button type="button" onClick={speakGuidance} disabled={!onSpeak}>Read capture tips</button>
        </div>
        {cameraError && <p className="document-capture__error" role="alert">{cameraError}</p>}
      </div>

      <div className="document-capture__upload">
        <div>
          <h3>Or upload page images</h3>
          <p>JPEG or PNG. Up to 20 megapixels per image; the finished PDF must be 12 MB or smaller.</p>
        </div>
        <button type="button" onClick={chooseUpload} disabled={busy}>
          {retakeIndex === null ? 'Choose page images' : `Choose replacement for page ${retakeIndex + 1}`}
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png"
          multiple={retakeIndex === null}
          className="document-capture__file-input"
          aria-label={retakeIndex === null ? 'Choose JPEG or PNG page images' : `Choose a replacement image for page ${retakeIndex + 1}`}
          aria-hidden="true"
          tabIndex={-1}
          onChange={(event) => void handleFiles(event.currentTarget.files)}
        />
      </div>

      <div className="document-capture__review">
        <div className="document-capture__review-heading">
          <div>
            <h3>Review pages <span className="document-capture__count">{pages.length}</span></h3>
            <p>Use the move controls to put pages in reading order. Retake or replace any page that is hard to read.</p>
          </div>
          <button type="button" className="document-capture__secondary" onClick={chooseUpload} disabled={busy}>Add more pages</button>
        </div>
        <p className="document-capture__quality-note">Check that you supplied every page of the original agreement. Image checks are rough hints. Text is read after you continue.</p>
        {pages.length > 0 ? (
          <ol className="document-capture__pages" aria-label="Captured agreement pages">
            {pages.map((page, index) => (
              <PagePreview
                key={page.id}
                page={page}
                index={index}
                count={pages.length}
                busy={busy}
                onMove={(delta) => movePage(index, delta)}
                onRemove={() => setPages((current) => current.filter((item) => item.id !== page.id))}
                onRetake={() => { setRetakeIndex(index); void startCamera(); }}
                onUploadReplacement={() => { setRetakeIndex(index); chooseUpload(); }}
              />
            ))}
          </ol>
        ) : <p className="document-capture__empty">No pages yet. Start the camera or choose images from this device.</p>}
      </div>

      {message && <p className="document-capture__status" role="status" aria-live="polite">{message}</p>}
      {error && <p className="document-capture__error" role="alert">{error}</p>}

      <footer className="document-capture__footer">
        <button type="button" onClick={cancel} disabled={busy}>Cancel</button>
        <button type="button" className="document-capture__primary" onClick={() => void complete()} disabled={pages.length === 0 || busy}>
          {busy ? 'Preparing PDF…' : 'Use these pages'}
        </button>
      </footer>
    </section>
  );
}
