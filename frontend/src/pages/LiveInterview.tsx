import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft, CheckCircle2, Hand, Keyboard, Loader2, Mic, MicOff, Pause, PhoneOff, Play, RotateCcw, Send, Square, Volume2, VolumeX, Wifi, WifiOff, X,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Session } from "@/lib/types";
import { useInterviewSocket } from "@/hooks/useInterviewSocket";
import { MIC_MESSAGES, MicFailure, MicRecorder } from "@/audio/recorder";
import { BrowserRecognizer } from "@/audio/browserRecognition";
import { LevelMeter, StatePill, VoiceOrb } from "@/components/VoiceOrb";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/form";
import { Alert, ErrorState, Loading, Progress, Tabs } from "@/components/ui/misc";
import { CATEGORY_LABELS, cn, fmtClock, newTurnId } from "@/lib/utils";

type InputMode = "voice" | "text";

export default function LiveInterview() {
  const { id } = useParams();
  const nav = useNavigate();
  const sessionQ = useQuery({ queryKey: ["interview", id], queryFn: () => api<Session>(`/api/interviews/${id}`) });
  const s = useInterviewSocket(id);

  const [mode, setMode] = useState<InputMode>(MicRecorder.supported() ? "voice" : "text");
  const [consent, setConsent] = useState(false);
  const [micError, setMicError] = useState<string | null>(null);
  const [micReady, setMicReady] = useState(false);
  const [level, setLevel] = useState(0);
  const [muted, setMuted] = useState(false);
  const [draft, setDraft] = useState("");
  const [liveText, setLiveText] = useState("");
  const [hint, setHint] = useState<string | null>(null);
  const [tab, setTab] = useState<"transcript" | "about">("transcript");
  const [, tick] = useState(0);

  const recorder = useRef<MicRecorder | null>(null);
  const recognizer = useRef<BrowserRecognizer | null>(null);
  const turnId = useRef<string>(newTurnId());
  const finishing = useRef(false);
  const lastLevelAt = useRef(0);
  const chatEnd = useRef<HTMLDivElement>(null);

  const session = sessionQ.data;
  const started = s.info ? s.info.status !== "created" : session ? session.status !== "created" : false;
  const q = s.question;

  // clock
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 1000); return () => clearInterval(t); }, []);
  const elapsed = s.info ? s.info.elapsed_seconds + (s.info.status === "in_progress" ? (Date.now() - s.infoAt) / 1000 : 0) : 0;
  const total = (s.info?.duration_minutes ?? session?.config.duration_minutes ?? 15) * 60;

  useEffect(() => { chatEnd.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [s.items.length]);
  useEffect(() => { if (q) turnId.current = newTurnId(); }, [q?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const getRecorder = useCallback(() => {
    recorder.current ??= new MicRecorder({
      onLevel: (rms) => { const now = performance.now(); if (now - lastLevelAt.current > 80) { lastLevelAt.current = now; setLevel(rms); } },
      onAutoStop: () => finishRef.current?.(),
    });
    return recorder.current;
  }, []);

  const openMic = useCallback(async () => {
    setMicError(null);
    try {
      await getRecorder().open();
      setMicReady(true);
      return true;
    } catch (e) {
      setMicError(MIC_MESSAGES[e instanceof MicFailure ? e.kind : "unknown"]);
      setMode("text");
      return false;
    }
  }, [getRecorder]);

  // finish the current spoken answer and send it
  const finishAnswer = useCallback(() => {
    const rec = recorder.current;
    if (!rec?.isRecording || !q || finishing.current) return;
    finishing.current = true;
    const clientText = recognizer.current?.stop() ?? "";
    const heard = rec.hasSpeech;
    const res = rec.stop();
    setLiveText("");
    finishing.current = false;
    if (!res || !heard) {
      setHint("I didn't catch anything — answer again, or switch to typing.");
      void rec.start();
      if (s.demo && BrowserRecognizer.supported()) recognizer.current?.start();
      return;
    }
    setHint(null);
    s.submitAudio(q.id, turnId.current, res.wav, s.demo ? clientText : undefined);
  }, [q, s]);
  const finishRef = useRef<() => void>();
  finishRef.current = finishAnswer;

  // auto-start recording whenever the interviewer hands the turn to the candidate
  useEffect(() => {
    const rec = recorder.current;
    if (s.voice === "LISTENING" && mode === "voice" && micReady && rec && !rec.isRecording) {
      void rec.start().then(() => {
        if (s.demo && BrowserRecognizer.supported()) {
          recognizer.current ??= new BrowserRecognizer();
          recognizer.current.onUpdate = setLiveText;
          recognizer.current.start();
        }
      });
    }
    if (s.voice !== "LISTENING" && rec?.isRecording) { rec.cancel(); recognizer.current?.stop(); setLiveText(""); }
  }, [s.voice, mode, micReady, s.demo]);

  useEffect(() => () => { void recorder.current?.close(); recognizer.current?.stop(); }, []);

  // keyboard: Space = done answering
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.code !== "Space" || (e.target as HTMLElement).closest("textarea,input,button")) return;
      if (s.voice === "LISTENING" && mode === "voice") { e.preventDefault(); finishAnswer(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [s.voice, mode, finishAnswer]);

  useEffect(() => {
    if (s.completed) {
      void recorder.current?.close();
      const t = setTimeout(() => nav(s.completed!.reportReady ? `/interviews/${id}/report` : "/interviews"), 3500);
      return () => clearTimeout(t);
    }
  }, [s.completed, id, nav]);

  useEffect(() => { if (session?.status === "completed") nav(`/interviews/${id}/report`, { replace: true }); }, [session, id, nav]);

  const begin = async () => {
    if (mode === "voice" && !(await openMic())) return;
    s.start();
  };
  const resumeAfterReload = async () => { if (mode === "voice") await openMic(); };

  const sendText = () => {
    if (!q || !draft.trim()) return;
    s.submitText(q.id, turnId.current, draft.trim());
    setDraft("");
  };

  const answeredCount = useMemo(() => s.items.filter((i) => i.role === "candidate").length, [s.items]);

  if (sessionQ.isLoading) return <Loading label="Preparing your interview…" />;
  if (sessionQ.isError || !session) return <ErrorState message="This interview could not be loaded." onRetry={() => sessionQ.refetch()} />;
  const cfg = session.config;
  const busy = s.voice === "TRANSCRIBING" || s.voice === "THINKING";
  const paused = s.voice === "PAUSED";

  return (
    <div className="mx-auto max-w-[1400px] space-y-4">
      {/* header */}
      <div className="flex flex-wrap items-center gap-3">
        <Link to="/interviews" className="rounded-lg border p-2 hover:bg-accent" aria-label="Back to history"><ArrowLeft className="size-4" /></Link>
        <h1 className="text-lg font-semibold">Interview for {cfg.job_role}</h1>
        <span className="text-sm text-muted-foreground">| {CATEGORY_LABELS[cfg.category]} · {cfg.experience_level}</span>
        <div className="flex-1" />
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
          {s.conn === "open" ? <Wifi className="size-3.5 text-success" /> : <WifiOff className="size-3.5 text-warning" />}
          {s.conn === "open" ? "Connected" : s.conn === "reconnecting" ? "Reconnecting…" : s.conn === "failed" ? "Disconnected" : "Connecting…"}
        </span>
        {started && <span className="rounded-full border px-3 py-1 font-mono text-sm tabular-nums" aria-label="Elapsed time">{fmtClock(elapsed)} / {fmtClock(total)}</span>}
      </div>

      {s.demo && <Alert kind="warning" title="Demo mode — simulated AI">Questions come from a curated bank and scores are keyword estimates. {mode === "voice" && !BrowserRecognizer.supported() && "This browser has no built-in speech recognition, so please type your answers."}</Alert>}
      {s.error && (
        <div className="flex items-start gap-2"><Alert className="flex-1" kind={s.error.code === "connection" ? "error" : "warning"} title={s.error.message} />
          <Button variant="ghost" size="icon" onClick={s.clearError} aria-label="Dismiss"><X /></Button></div>
      )}
      {micError && <Alert kind="error" title="Microphone problem">{micError}</Alert>}

      <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
        <div className="space-y-4">
          {/* stage */}
          <Card className="relative overflow-hidden border-primary/20 bg-[radial-gradient(80%_60%_at_50%_0%,hsl(var(--primary)/0.25),transparent)]">
            <div className="flex items-center justify-between p-4">
              <div className="flex items-center gap-2">
                <div className="grid size-9 place-items-center rounded-full bg-primary text-sm font-semibold text-primary-foreground">A</div>
                <div><p className="text-sm font-medium italic">Ava</p><p className="text-xs text-muted-foreground">AI interviewer</p></div>
              </div>
              <div className="flex items-center gap-2">
                {s.voice === "LISTENING" && mode === "voice" && <span className="flex items-center gap-1.5 rounded-full bg-destructive/15 px-2.5 py-1 text-xs text-destructive"><span className="size-2 animate-pulse rounded-full bg-destructive" /> Recording</span>}
                <StatePill state={s.voice} />
              </div>
            </div>

            {!started ? (
              <PreStart mode={mode} setMode={setMode} consent={consent} setConsent={setConsent} onTestMic={openMic} micReady={micReady} level={level}
                onBegin={begin} disabled={s.conn !== "open"} demo={s.demo} />
            ) : s.completed ? (
              <div className="flex flex-col items-center gap-3 px-6 pb-12 pt-6 text-center">
                <CheckCircle2 className="size-12 text-success" />
                <p className="text-lg font-semibold">Interview complete</p>
                <p className="text-sm text-muted-foreground">{s.completed.reportReady ? "Your report is ready. Opening it now…" : "No answers were recorded, so there's no report."}</p>
                {s.completed.reportReady && <Link to={`/interviews/${id}/report`}><Button>View report</Button></Link>}
              </div>
            ) : (
              <div className="flex flex-col items-center px-6 pb-6">
                <VoiceOrb state={s.voice} level={mode === "voice" ? level : 0} />
                <p className="mt-2 min-h-[1.5rem] text-center text-sm text-muted-foreground" aria-live="polite">
                  {s.voice === "SPEAKING" && "Ava is speaking…"}
                  {s.voice === "LISTENING" && (mode === "voice" ? (micReady ? "Your turn — answer out loud. Press Done (or Space) when finished." : "Enable your microphone to answer.") : "Your turn — type your answer.")}
                  {s.voice === "TRANSCRIBING" && "Transcribing your answer…"}
                  {s.voice === "THINKING" && "Ava is considering your answer…"}
                  {paused && "Interview paused. The timer is stopped."}
                </p>
                {liveText && <p className="mt-2 max-w-2xl text-center text-sm italic text-muted-foreground">“{liveText}”</p>}
                {hint && <p className="mt-2 text-sm text-warning">{hint}</p>}
                {started && !micReady && mode === "voice" && s.voice !== "ENDED" && <Button className="mt-3" variant="outline" onClick={resumeAfterReload}><Mic /> Enable microphone</Button>}

                {/* controls */}
                <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
                  {mode === "voice" && <div className="rounded-full border px-3 py-2"><LevelMeter level={s.voice === "LISTENING" ? level : 0} /></div>}
                  {s.voice === "SPEAKING" && <Button variant="secondary" onClick={s.bargeIn} title="Stop the interviewer and answer now"><Hand /> Interrupt</Button>}
                  {s.voice === "SPEAKING" && <Button variant="ghost" onClick={s.skipPlayback}>Skip</Button>}
                  {s.voice === "LISTENING" && mode === "voice" && micReady && <Button onClick={finishAnswer} className="min-w-32"><Square /> Done</Button>}
                  {busy && <Button variant="outline" onClick={s.cancelTurn}><Loader2 className="animate-spin" /> Cancel</Button>}
                  <RoundBtn label="Repeat question" onClick={s.repeat} disabled={s.voice !== "LISTENING"}><RotateCcw /></RoundBtn>
                  <RoundBtn label={muted ? "Unmute interviewer" : "Mute interviewer"} onClick={() => { setMuted(!muted); s.setMuted(!muted); }}>{muted ? <VolumeX /> : <Volume2 />}</RoundBtn>
                  <RoundBtn label={mode === "voice" ? "Switch to typing" : "Switch to voice"} onClick={async () => { if (mode === "text") { if (await openMic()) setMode("voice"); } else { recorder.current?.cancel(); setMode("text"); } }}>
                    {mode === "voice" ? <Keyboard /> : <Mic />}
                  </RoundBtn>
                  <RoundBtn label={paused ? "Resume" : "Pause"} onClick={paused ? s.resume : s.pause} disabled={busy}>{paused ? <Play /> : <Pause />}</RoundBtn>
                  <button onClick={() => { if (confirm("End the interview now? You'll get a report for the questions answered so far.")) s.end(); }}
                    className="grid size-12 place-items-center rounded-full bg-destructive text-destructive-foreground shadow-lg hover:bg-destructive/90" aria-label="End interview" title="End interview">
                    <PhoneOff className="size-5" />
                  </button>
                </div>
              </div>
            )}
          </Card>

          {/* current question strip */}
          {started && q && !s.completed && (
            <div className="flex items-start gap-3 rounded-2xl border bg-card p-4">
              <div className="flex h-8 items-end gap-0.5" aria-hidden>{[3, 6, 9, 5, 8, 4, 7].map((h, i) => <span key={i} className={cn("w-1 rounded-full bg-primary/70", s.voice === "SPEAKING" && "animate-bar")} style={{ height: `${h * 10}%`, animationDelay: `${i * 0.1}s` }} />)}</div>
              <div><p className="text-xs text-muted-foreground">Question {q.sequence} · {q.topic}</p><p className="mt-0.5 font-medium">{q.text}</p></div>
            </div>
          )}

          {mode === "text" && started && !s.completed && (
            <Card><CardContent className="space-y-2 pt-5">
              <Textarea aria-label="Your answer" placeholder={s.voice === "LISTENING" ? "Type your answer… (Ctrl+Enter to send)" : "Wait for the question…"} value={draft} disabled={s.voice !== "LISTENING" && s.voice !== "SPEAKING"}
                onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) sendText(); }} className="min-h-[110px]" maxLength={8000} />
              <div className="flex justify-between"><span className="text-xs text-muted-foreground">{draft.length}/8000</span><Button onClick={sendText} disabled={!draft.trim() || busy || paused}><Send /> Send answer</Button></div>
            </CardContent></Card>
          )}

          {/* progress cards (bottom row, like the reference layout) */}
          {started && (
            <div className="grid gap-4 md:grid-cols-2">
              <Card><CardHeader><CardTitle>Interview progress</CardTitle></CardHeader><CardContent className="space-y-3 text-sm">
                <Row label="Time used"><Progress value={(elapsed / total) * 100} /></Row>
                <Row label="Current difficulty"><Progress value={((s.info?.current_difficulty ?? cfg.start_difficulty) / 5) * 100} tone="bg-warning" /></Row>
                <div className="flex justify-between"><span className="text-muted-foreground">Topic</span><span className="font-medium">{s.info?.current_topic ?? q?.topic ?? "—"}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">Answers given</span><span className="font-medium">{answeredCount}</span></div>
              </CardContent></Card>
              <Card><CardHeader><CardTitle>Your setup</CardTitle></CardHeader><CardContent className="space-y-3 text-sm">
                <div className="flex justify-between"><span className="text-muted-foreground">Input</span><span className="flex items-center gap-1.5 font-medium">{mode === "voice" ? <><Mic className="size-4" /> Voice</> : <><Keyboard className="size-4" /> Typing</>}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">Microphone</span><span className="flex items-center gap-1.5 font-medium">{micReady ? <><Mic className="size-4 text-success" /> Ready</> : <><MicOff className="size-4 text-muted-foreground" /> Off</>}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">Mode</span><span className="font-medium capitalize">{cfg.difficulty_mode} difficulty</span></div>
                <p className="text-xs text-muted-foreground">Scores stay hidden until the end so you can focus. Audio is processed in memory and not stored.</p>
              </CardContent></Card>
            </div>
          )}
        </div>

        {/* transcript panel */}
        <Card className="flex h-[calc(100vh-11rem)] min-h-[420px] flex-col">
          <div className="p-3"><Tabs value={tab} onChange={setTab} tabs={[{ value: "transcript", label: "Transcript" }, { value: "about", label: "How it works" }]} /></div>
          {tab === "transcript" ? (
            <div className="flex-1 space-y-4 overflow-y-auto px-4 pb-4" aria-live="polite">
              {s.items.length === 0 && <p className="pt-10 text-center text-sm text-muted-foreground">The conversation will appear here.</p>}
              {s.items.map((m) => (
                <div key={m.id} className={cn("flex flex-col", m.role === "candidate" ? "items-end" : "items-start")}>
                  <span className="mb-1 text-xs text-muted-foreground">{m.role === "candidate" ? "You" : "Ava"}</span>
                  <div className={cn("max-w-[90%] rounded-2xl px-3.5 py-2.5 text-sm", m.role === "candidate" ? "rounded-br-md bg-primary text-primary-foreground" : "rounded-bl-md bg-muted")}>{m.text}</div>
                  <span className="mt-1 text-[11px] text-muted-foreground">{new Date(m.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}{m.meta && m.role === "candidate" ? ` · ${m.meta}` : ""}</span>
                </div>
              ))}
              <div ref={chatEnd} />
            </div>
          ) : (
            <div className="space-y-3 overflow-y-auto px-4 pb-4 text-sm text-muted-foreground">
              <p><strong className="text-foreground">Turn-based voice.</strong> Ava speaks, then listens. Your answer is recorded until you press Done or pause for about 2.5 seconds after speaking, then it's transcribed and evaluated.</p>
              <p><strong className="text-foreground">Adaptive questions.</strong> Strong answers lead to harder questions; partial answers get a follow-up; weak answers get a simpler diagnostic question. After repeated difficulty, Ava moves to a new topic.</p>
              <p><strong className="text-foreground">Fair scoring.</strong> Accent, grammar slips and filler words don't affect technical scores. Delivery metrics are shown separately.</p>
              <p><strong className="text-foreground">Shortcuts.</strong> Space = Done. Ctrl+Enter sends a typed answer.</p>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="space-y-1"><span className="text-muted-foreground">{label}</span>{children}</div>;
}

function RoundBtn({ label, onClick, disabled, children }: { label: string; onClick: () => void; disabled?: boolean; children: React.ReactNode }) {
  return (
    <button onClick={onClick} disabled={disabled} aria-label={label} title={label}
      className="grid size-11 place-items-center rounded-full border bg-background/60 backdrop-blur hover:bg-accent disabled:opacity-40 [&_svg]:size-[18px]">
      {children}
    </button>
  );
}

function PreStart(props: {
  mode: InputMode; setMode: (m: InputMode) => void; consent: boolean; setConsent: (v: boolean) => void; onTestMic: () => Promise<boolean>;
  micReady: boolean; level: number; onBegin: () => void; disabled: boolean; demo: boolean;
}) {
  const { mode, setMode, consent, setConsent, onTestMic, micReady, level, onBegin, disabled } = props;
  return (
    <div className="mx-auto max-w-xl space-y-5 px-6 pb-8 pt-2">
      <div className="flex justify-center"><VoiceOrb state="IDLE" /></div>
      <div className="text-center"><p className="text-lg font-semibold">Ready when you are</p><p className="text-sm text-muted-foreground">Find a quiet spot. Headphones help avoid echo.</p></div>
      <div className="grid grid-cols-2 gap-2">
        {(["voice", "text"] as const).map((m) => (
          <button key={m} onClick={() => setMode(m)} aria-pressed={mode === m} className={cn("flex items-center justify-center gap-2 rounded-xl border py-3 text-sm", mode === m && "border-primary bg-primary/10 font-medium")}>
            {m === "voice" ? <><Mic className="size-4" /> Answer by voice</> : <><Keyboard className="size-4" /> Type answers</>}
          </button>
        ))}
      </div>
      {mode === "voice" && (
        <div className="flex items-center justify-between rounded-xl border p-3">
          <div className="text-sm"><p className="font-medium">Microphone check</p><p className="text-xs text-muted-foreground">{micReady ? "Say something — the bars should move." : "Allow access when your browser asks."}</p></div>
          {micReady ? <LevelMeter level={level} /> : <Button size="sm" variant="outline" onClick={() => void onTestMic()}><Mic /> Test mic</Button>}
        </div>
      )}
      <label className="flex items-start gap-3 rounded-xl border p-3 text-sm">
        <input type="checkbox" className="mt-1 size-4 accent-[hsl(var(--primary))]" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        <span>I agree that my {mode === "voice" ? "microphone audio is recorded during my answers and sent for transcription" : "typed answers are sent for evaluation"}.
          Audio is processed in memory and <strong>not stored</strong>; transcripts and scores are saved to my account until I delete them.</span>
      </label>
      <Button size="lg" className="w-full" disabled={!consent || disabled} onClick={onBegin}><Play /> Start interview</Button>
      {disabled && <p className="text-center text-xs text-muted-foreground">Connecting to the interview server…</p>}
    </div>
  );
}
