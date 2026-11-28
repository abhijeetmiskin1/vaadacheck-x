/** Owns a single microphone request, recording, or transcription at a time. */
export class RecordingSession {
  private current: AbortController | null = null;

  begin(): AbortController | null {
    if (this.current) return null;
    this.current = new AbortController();
    return this.current;
  }

  finish(attempt: AbortController): boolean {
    if (this.current !== attempt) return false;
    this.current = null;
    return true;
  }

  cancel(): boolean {
    const attempt = this.current;
    if (!attempt) return false;
    this.current = null;
    attempt.abort();
    return true;
  }
}
