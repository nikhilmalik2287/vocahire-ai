/**
 * Microphone capture with energy-based voice activity detection (VAD).
 *
 * The mic stream stays open for the whole interview (one permission prompt). Each answer
 * is captured between start() and stop() and returned as a 16 kHz mono WAV. End-of-turn
 * is detected after `silenceMs` of silence following speech, or the user presses Done.
 */
import { concat, encodeWav, resample } from "./wav";

const TARGET_RATE = 16000;

const WORKLET = `
class Tap extends AudioWorkletProcessor {
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) this.port.postMessage(ch.slice(0));
    return true;
  }
}
registerProcessor("vocahire-tap", Tap);
`;

export type MicError = "denied" | "not_found" | "unsupported" | "in_use" | "unknown";

export interface RecorderOptions {
  silenceMs?: number;
  maxSeconds?: number;
  onLevel?: (rms: number) => void;
  onSpeechStart?: () => void;
  onAutoStop?: () => void;
}

export class MicRecorder {
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: AudioWorkletNode | ScriptProcessorNode | null = null;
  private chunks: Float32Array[] = [];
  private recording = false;
  private startedAt = 0;
  private noiseFloor = 0.004;
  private speechMs = 0;
  private silenceMsAcc = 0;
  private heardSpeech = false;
  private opts: Required<Omit<RecorderOptions, "onLevel" | "onSpeechStart" | "onAutoStop">> & RecorderOptions;

  constructor(opts: RecorderOptions = {}) {
    this.opts = { silenceMs: 2600, maxSeconds: 170, ...opts };
  }

  static supported(): boolean {
    return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof AudioContext !== "undefined";
  }

  async open(): Promise<void> {
    if (this.ctx) return;
    if (!MicRecorder.supported()) throw new MicFailure("unsupported");
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      });
    } catch (e) {
      const name = (e as DOMException).name;
      throw new MicFailure(
        name === "NotAllowedError" || name === "SecurityError" ? "denied"
          : name === "NotFoundError" ? "not_found"
          : name === "NotReadableError" ? "in_use" : "unknown",
      );
    }
    this.ctx = new AudioContext();
    const src = this.ctx.createMediaStreamSource(this.stream);
    const onFrame = (f: Float32Array) => this.onFrame(f);
    if (this.ctx.audioWorklet) {
      const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
      await this.ctx.audioWorklet.addModule(url);
      URL.revokeObjectURL(url);
      const node = new AudioWorkletNode(this.ctx, "vocahire-tap");
      node.port.onmessage = (ev) => onFrame(ev.data as Float32Array);
      src.connect(node);
      this.node = node;
    } else {
      const node = this.ctx.createScriptProcessor(4096, 1, 1);
      node.onaudioprocess = (ev) => onFrame(new Float32Array(ev.inputBuffer.getChannelData(0)));
      src.connect(node);
      node.connect(this.ctx.destination);
      this.node = node;
    }
    // detect the mic being unplugged mid-interview
    this.stream.getAudioTracks()[0]?.addEventListener("ended", () => this.opts.onAutoStop?.());
  }

  private onFrame(frame: Float32Array) {
    let sum = 0;
    for (let i = 0; i < frame.length; i++) sum += frame[i] * frame[i];
    const rms = Math.sqrt(sum / frame.length);
    this.opts.onLevel?.(rms);
    const frameMs = (frame.length / (this.ctx?.sampleRate ?? 48000)) * 1000;
    const isSpeech = rms > Math.max(0.012, this.noiseFloor * 3);
    if (!isSpeech) this.noiseFloor = this.noiseFloor * 0.98 + rms * 0.02; // adapt to room noise
    if (!this.recording) return;
    this.chunks.push(frame);
    if (isSpeech) {
      this.speechMs += frameMs;
      this.silenceMsAcc = 0;
      if (!this.heardSpeech && this.speechMs > 200) {
        this.heardSpeech = true;
        this.opts.onSpeechStart?.();
      }
    } else if (this.heardSpeech) {
      this.silenceMsAcc += frameMs;
      if (this.silenceMsAcc >= this.opts.silenceMs) this.opts.onAutoStop?.();
    }
    if ((performance.now() - this.startedAt) / 1000 > this.opts.maxSeconds) this.opts.onAutoStop?.();
  }

  async start(): Promise<void> {
    await this.open();
    if (this.ctx?.state === "suspended") await this.ctx.resume();
    this.chunks = [];
    this.speechMs = 0;
    this.silenceMsAcc = 0;
    this.heardSpeech = false;
    this.startedAt = performance.now();
    this.recording = true;
  }

  get isRecording() {
    return this.recording;
  }

  get hasSpeech() {
    return this.heardSpeech;
  }

  stop(): { wav: ArrayBuffer; seconds: number } | null {
    if (!this.recording || !this.ctx) return null;
    this.recording = false;
    const pcm = resample(concat(this.chunks), this.ctx.sampleRate, TARGET_RATE);
    this.chunks = [];
    if (pcm.length < TARGET_RATE * 0.3) return null;
    return { wav: encodeWav(pcm, TARGET_RATE), seconds: pcm.length / TARGET_RATE };
  }

  cancel() {
    this.recording = false;
    this.chunks = [];
  }

  async close() {
    this.recording = false;
    this.node?.disconnect();
    this.stream?.getTracks().forEach((t) => t.stop());
    await this.ctx?.close().catch(() => undefined);
    this.ctx = null;
    this.stream = null;
    this.node = null;
  }
}

export class MicFailure extends Error {
  constructor(public kind: MicError) {
    super(kind);
  }
}

export const MIC_MESSAGES: Record<MicError, string> = {
  denied: "Microphone access was blocked. Allow it in your browser's site settings, then try again — or switch to typed answers.",
  not_found: "No microphone was found. Connect one and try again, or switch to typed answers.",
  in_use: "Your microphone is being used by another app. Close it and try again.",
  unsupported: "This browser can't record audio here. Use a recent Chrome, Edge, Firefox or Safari over HTTPS, or type your answers.",
  unknown: "The microphone couldn't be started. Try again or switch to typed answers.",
};
