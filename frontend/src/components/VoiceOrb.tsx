import type { VoiceState } from "@/lib/types";
import { cn } from "@/lib/utils";

const LABELS: Record<VoiceState, string> = {
  IDLE: "Ready", LISTENING: "Listening", TRANSCRIBING: "Transcribing", THINKING: "Thinking",
  SPEAKING: "Speaking", PAUSED: "Paused", ENDED: "Finished",
};

/** The interviewer's visual identity: an orb that reacts to the conversation state and mic level. */
export function VoiceOrb({ state, level = 0 }: { state: VoiceState; level?: number }) {
  const speaking = state === "SPEAKING";
  const listening = state === "LISTENING";
  const busy = state === "THINKING" || state === "TRANSCRIBING";
  const scale = listening ? 1 + Math.min(0.25, level * 6) : 1;
  return (
    <div className="relative grid size-44 place-items-center" aria-live="polite">
      {(speaking || listening) && (
        <>
          <span className={cn("absolute inset-4 rounded-full animate-pulsering", speaking ? "bg-primary/40" : "bg-emerald-400/30")} />
          <span className={cn("absolute inset-4 rounded-full animate-pulsering [animation-delay:.8s]", speaking ? "bg-primary/30" : "bg-emerald-400/20")} />
        </>
      )}
      <div
        className={cn(
          "relative grid size-32 place-items-center rounded-full shadow-2xl transition-transform duration-100",
          "bg-[radial-gradient(circle_at_30%_25%,hsl(268_95%_80%),hsl(262_83%_55%)_45%,hsl(268_80%_28%))]",
          busy && "animate-pulse",
        )}
        style={{ transform: `scale(${scale})` }}
      >
        {speaking ? (
          <div className="flex h-10 items-center gap-1" aria-hidden>
            {[0, 1, 2, 3, 4].map((i) => (
              <span key={i} className="w-1.5 rounded-full bg-white/90 animate-bar" style={{ height: "100%", animationDelay: `${i * 0.12}s` }} />
            ))}
          </div>
        ) : (
          <span className="text-3xl font-semibold text-white">A</span>
        )}
      </div>
      <span className="sr-only">Interviewer is {LABELS[state].toLowerCase()}</span>
    </div>
  );
}

export function StatePill({ state }: { state: VoiceState }) {
  const tone = state === "LISTENING" ? "bg-emerald-500/15 text-emerald-500" : state === "SPEAKING" ? "bg-primary/15 text-primary"
    : state === "PAUSED" ? "bg-warning/15 text-warning" : "bg-muted text-muted-foreground";
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium", tone)}>
      <span className={cn("size-2 rounded-full bg-current", (state === "LISTENING" || state === "SPEAKING") && "animate-pulse")} />
      {LABELS[state]}
    </span>
  );
}

export function LevelMeter({ level }: { level: number }) {
  const bars = 16;
  const lit = Math.round(Math.min(1, level * 12) * bars);
  return (
    <div className="flex h-6 items-end gap-0.5" aria-label="Microphone level" role="meter" aria-valuenow={lit} aria-valuemin={0} aria-valuemax={bars}>
      {Array.from({ length: bars }, (_, i) => (
        <span key={i} className={cn("w-1 rounded-full transition-colors", i < lit ? "bg-emerald-400" : "bg-muted")} style={{ height: `${30 + (i / bars) * 70}%` }} />
      ))}
    </div>
  );
}
