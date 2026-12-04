/**
 * Demo-mode transcription using the browser's Web Speech API. Used only when the server
 * runs without a Groq key; real deployments transcribe on the server with Whisper.
 */

/* eslint-disable @typescript-eslint/no-explicit-any */
type Rec = any;

export class BrowserRecognizer {
  private rec: Rec | null = null;
  private finalText = "";
  private interim = "";
  onUpdate?: (text: string) => void;

  static supported(): boolean {
    return typeof window !== "undefined" && !!((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);
  }

  start() {
    if (!BrowserRecognizer.supported()) return;
    const Ctor = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    this.finalText = "";
    this.interim = "";
    const rec: Rec = new Ctor();
    rec.lang = "en-US";
    rec.continuous = true;
    rec.interimResults = true;
    rec.onresult = (ev: any) => {
      let interim = "";
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const r = ev.results[i];
        if (r.isFinal) this.finalText += r[0].transcript + " ";
        else interim += r[0].transcript;
      }
      this.interim = interim;
      this.onUpdate?.(this.text);
    };
    rec.onend = () => {
      // Chrome stops after silence; restart while we still want results
      if (this.rec === rec) {
        try {
          rec.start();
        } catch {
          /* already started */
        }
      }
    };
    this.rec = rec;
    try {
      rec.start();
    } catch {
      /* ignore */
    }
  }

  get text(): string {
    return `${this.finalText}${this.interim}`.trim();
  }

  stop(): string {
    const r = this.rec;
    this.rec = null;
    try {
      r?.stop();
    } catch {
      /* ignore */
    }
    return this.text;
  }
}
