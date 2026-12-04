/**
 * Interviewer voice output: plays server-synthesised WAV chunks in order, or falls back
 * to the browser's speech synthesis. stop() supports barge-in.
 */

function b64ToBlob(b64: string, mime: string): Blob {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type: mime });
}

export class VoicePlayer {
  private queue: { url: string; last: boolean }[] = [];
  private audio: HTMLAudioElement | null = null;
  private utteranceId: string | null = null;
  private onDone: (() => void) | null = null;
  private speaking = false;
  private lastReceived = false;
  muted = false;

  begin(utteranceId: string, onDone: () => void) {
    this.stop();
    this.utteranceId = utteranceId;
    this.onDone = onDone;
    this.lastReceived = false;
  }

  /** Server audio chunk */
  enqueue(utteranceId: string, b64: string, mime: string, last: boolean) {
    if (utteranceId !== this.utteranceId) return;
    this.queue.push({ url: URL.createObjectURL(b64ToBlob(b64, mime)), last });
    if (last) this.lastReceived = true;
    if (!this.audio) this.playNext();
  }

  private playNext() {
    const item = this.queue.shift();
    if (!item) {
      this.audio = null;
      if (this.lastReceived) this.finish();
      return;
    }
    const a = new Audio(item.url);
    a.muted = this.muted;
    this.audio = a;
    const next = () => {
      URL.revokeObjectURL(item.url);
      this.playNext();
    };
    a.onended = next;
    a.onerror = next;
    a.play().catch(next); // autoplay blocked: skip silently, transcript still shows the text
  }

  /** Browser speech synthesis (free; used in demo mode, TTS_PROVIDER=browser, or as fallback). */
  speak(text: string) {
    if (!("speechSynthesis" in window) || this.muted || !text) {
      // nothing to play: give the reader a moment proportional to the text
      const ms = Math.min(6000, 600 + text.split(" ").length * 60);
      setTimeout(() => this.finish(), this.muted ? 300 : ms);
      return;
    }
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const voices = window.speechSynthesis.getVoices();
    u.voice = voices.find((v) => /en[-_](US|GB|IN)/i.test(v.lang) && /female|samantha|google|natural/i.test(v.name))
      ?? voices.find((v) => v.lang.startsWith("en")) ?? null;
    u.rate = 1.0;
    this.speaking = true;
    u.onend = () => this.finish();
    u.onerror = () => this.finish();
    window.speechSynthesis.speak(u);
  }

  private finish() {
    const cb = this.onDone;
    this.onDone = null;
    this.speaking = false;
    cb?.();
  }

  stop() {
    this.onDone = null;
    this.queue.forEach((q) => URL.revokeObjectURL(q.url));
    this.queue = [];
    if (this.audio) {
      this.audio.pause();
      this.audio = null;
    }
    if (this.speaking && "speechSynthesis" in window) window.speechSynthesis.cancel();
    this.speaking = false;
  }
}
