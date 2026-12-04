import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowDownRight, ArrowUpRight, Download, Info, Mic, Quote } from "lucide-react";
import { Bar, BarChart, CartesianGrid, PolarAngleAxis, PolarGrid, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, downloadFile } from "@/lib/api";
import type { Question, Report as R } from "@/lib/types";
import { PageHeader } from "@/components/AppLayout";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert, Badge, ErrorState, Loading, Tabs } from "@/components/ui/misc";
import { MetricBar, ScoreRing } from "@/components/ScoreRing";
import { CATEGORY_LABELS, cn, fmtDate, fmtScore, scoreTone } from "@/lib/utils";
import { chartTooltip } from "./Dashboard";

const DIMS = ["correctness", "relevance", "depth", "reasoning", "clarity", "practical", "completeness"] as const;

export default function Report() {
  const { id } = useParams();
  const [tab, setTab] = useState<"overview" | "transcript" | "plan">("overview");
  const [dl, setDl] = useState(false);
  const rep = useQuery({ queryKey: ["report", id], queryFn: () => api<R>(`/api/interviews/${id}/report`), retry: 1 });
  const qs = useQuery({ queryKey: ["questions", id], queryFn: () => api<Question[]>(`/api/interviews/${id}/questions`) });
  if (rep.isLoading) return <Loading label="Building your report…" />;
  if (rep.isError || !rep.data) return <ErrorState message={(rep.error as Error)?.message ?? "Report unavailable."} onRetry={() => rep.refetch()} />;
  const r = rep.data;
  const c = r.communication;
  const delta = r.comparison.delta_vs_previous;

  return (
    <div className="space-y-6">
      <PageHeader title={`Report · ${r.session.config.job_role}`}
        description={`${CATEGORY_LABELS[r.session.config.category]} · ${r.session.config.experience_level} · ${fmtDate(r.session.created_at)} · ${r.questions_answered} answers`}
        actions={<>
          <Button variant="outline" loading={dl} onClick={async () => { setDl(true); try { await downloadFile(`/api/interviews/${id}/report.pdf`, `vocahire-report-${id?.slice(0, 8)}.pdf`); } finally { setDl(false); } }}><Download /> Export PDF</Button>
          <Link to="/interviews/new"><Button><Mic /> Practise again</Button></Link>
        </>} />
      <Alert kind={r.demo ? "warning" : "info"} title={r.demo ? "Demo report" : "Scores are estimates"}>
        {r.demo ? "This interview ran in demo mode: scores are simple keyword estimates, not AI evaluations." : `Scores are AI-generated estimates (${r.generated_by}) on a 0–10 rubric, meant to guide practice — not objective measurements.`}
      </Alert>
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "overview", label: "Overview" }, { value: "transcript", label: "Transcript & feedback" }, { value: "plan", label: "Learning plan" }]} />

      {tab === "overview" && (
        <>
          <div className="grid gap-4 lg:grid-cols-[auto_1fr]">
            <Card className="glow-card"><CardContent className="flex flex-col items-center gap-3 pt-6">
              <ScoreRing value={r.overall_score} label="Overall" size={140} />
              {delta !== null && <p className={cn("flex items-center gap-1 text-sm", delta >= 0 ? "text-success" : "text-destructive")}>{delta >= 0 ? <ArrowUpRight className="size-4" /> : <ArrowDownRight className="size-4" />}{Math.abs(delta).toFixed(1)} vs previous</p>}
            </CardContent></Card>
            <Card><CardHeader><CardTitle>Summary</CardTitle></CardHeader><CardContent className="space-y-4">
              <p className="text-sm leading-relaxed">{r.summary}</p>
              <div className="grid gap-4 sm:grid-cols-4">
                <ScoreRing value={r.technical_score} label="Technical" size={84} sub="correctness" />
                <ScoreRing value={r.relevance_score} label="Relevance" size={84} color="hsl(var(--warning))" />
                <ScoreRing value={r.conceptual_score} label="Conceptual" size={84} color="hsl(200 90% 55%)" sub="depth" />
                <ScoreRing value={r.problem_solving_score} label="Problem-solving" size={84} color="hsl(var(--success))" sub="reasoning" />
              </div>
            </CardContent></Card>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card><CardHeader><CardTitle>Topic scores</CardTitle></CardHeader><CardContent className="h-64">
              <ResponsiveContainer><BarChart data={r.topic_scores} layout="vertical" margin={{ left: 20 }}><CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" /><XAxis type="number" domain={[0, 10]} fontSize={11} stroke="hsl(var(--muted-foreground))" /><YAxis type="category" dataKey="topic" width={150} fontSize={11} stroke="hsl(var(--muted-foreground))" /><Tooltip {...chartTooltip} /><Bar dataKey="score" fill="hsl(var(--primary))" radius={[0, 6, 6, 0]} barSize={22} isAnimationActive={false} /></BarChart></ResponsiveContainer>
            </CardContent></Card>
            <Card><CardHeader><CardTitle>Communication</CardTitle><CardDescription>Measured from audio and transcript — separate from technical scores.</CardDescription></CardHeader><CardContent className="space-y-3">
              {c.answers_measured === 0 ? <p className="text-sm text-muted-foreground">No voice answers were recorded, so delivery wasn't measured.</p> : <>
                <div className="grid grid-cols-3 gap-3 text-center">
                  {[["Pace", c.words_per_minute ? `${Math.round(c.words_per_minute)} wpm` : "—"], ["Fillers", `${fmtScore(c.filler_per_100_words)}/100w`], ["Avg answer", c.avg_answer_seconds ? `${Math.round(c.avg_answer_seconds)} s` : "—"]].map(([k, v]) => (
                    <div key={k} className="rounded-xl border p-3"><p className="text-xs text-muted-foreground">{k}</p><p className="font-semibold">{v}</p></div>
                  ))}
                </div>
                <ul className="space-y-1.5 text-sm">{c.tips.map((t) => <li key={t} className="flex gap-2"><Info className="mt-0.5 size-4 shrink-0 text-primary" />{t}</li>)}</ul>
                {c.quality_flags.length > 0 && <div className="flex flex-wrap gap-1.5">{c.quality_flags.map((f) => <Badge key={f} variant="warning">{f.replace(/_/g, " ")}</Badge>)}</div>}
              </>}
            </CardContent></Card>
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <AnswerList title="Strong answers" items={r.strong_answers} empty="No answers scored 7.5 or above this time." />
            <AnswerList title="Answers to work on" items={r.weak_answers} empty="No answers scored below 4.5. Nice." />
            <Card><CardHeader><CardTitle>Missing concepts</CardTitle></CardHeader><CardContent className="flex flex-wrap gap-2">
              {r.missing_concepts.length === 0 ? <p className="text-sm text-muted-foreground">None recorded.</p> : r.missing_concepts.map((m) => <Badge key={m} variant="destructive">{m}</Badge>)}
            </CardContent></Card>
          </div>
          {r.comparison.sessions_compared > 0 && <p className="text-sm text-muted-foreground">Compared with your last {r.comparison.sessions_compared} interview(s): recent average {fmtScore(r.comparison.recent_average)}.</p>}
        </>
      )}

      {tab === "transcript" && (qs.isLoading ? <Loading /> : <div className="space-y-4">{qs.data?.map((q) => <QuestionCard key={q.id} q={q} />)}</div>)}

      {tab === "plan" && (
        <div className="space-y-4">
          {r.recommendations.length === 0 ? <p className="text-sm text-muted-foreground">No recommendations — every topic scored strongly.</p> : r.recommendations.map((rec) => (
            <Card key={rec.id}><CardHeader className="flex-row items-start justify-between space-y-0"><div><CardTitle>{rec.priority}. {rec.topic}</CardTitle><CardDescription>{rec.reason}</CardDescription></div><Badge variant={rec.priority <= 2 ? "destructive" : "warning"}>Priority {rec.priority}</Badge></CardHeader>
              <CardContent className="space-y-3 text-sm"><p>{rec.explanation}</p>
                <div><p className="font-medium">Practice questions</p><ul className="mt-1 list-disc space-y-1 pl-5 text-muted-foreground">{rec.practice_questions.map((q) => <li key={q}>{q}</li>)}</ul></div>
                <div><p className="font-medium">Revision tips</p><ul className="mt-1 list-disc space-y-1 pl-5 text-muted-foreground">{rec.revision_tips.map((q) => <li key={q}>{q}</li>)}</ul></div>
              </CardContent></Card>
          ))}
          <Link to="/learning" className="text-sm text-primary hover:underline">Track progress in your learning plan →</Link>
        </div>
      )}
    </div>
  );
}

function AnswerList({ title, items, empty }: { title: string; items: R["strong_answers"]; empty: string }) {
  return (
    <Card><CardHeader><CardTitle>{title}</CardTitle></CardHeader><CardContent className="space-y-2">
      {items.length === 0 ? <p className="text-sm text-muted-foreground">{empty}</p> : items.map((a) => (
        <div key={a.question_id} className="rounded-xl border p-3"><div className="flex justify-between gap-2"><p className="text-sm">{a.question}</p><span className={`font-semibold tabular-nums ${scoreTone(a.score)}`}>{a.score.toFixed(1)}</span></div><p className="mt-1 text-xs text-muted-foreground">{a.topic}</p></div>
      ))}
    </CardContent></Card>
  );
}

function QuestionCard({ q }: { q: Question }) {
  const e = q.answer?.evaluation;
  const sp = q.answer?.speech;
  const radar = e ? DIMS.map((d) => ({ dim: d.slice(0, 5), value: e[d] })) : [];
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center gap-2 text-xs"><Badge variant="secondary">Q{q.sequence}</Badge><Badge variant="outline">{q.topic}</Badge><Badge variant="outline">Difficulty {q.difficulty}</Badge><Badge variant="outline">{q.question_type.replace("_", " ")}</Badge></div>
        <CardTitle className="mt-2 text-base">{q.text}</CardTitle>
        <CardDescription>Why this question: {q.selection_reason}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {!q.answer ? <p className="text-sm text-muted-foreground">Not answered.</p> : <>
          <div className="rounded-xl bg-muted p-3 text-sm"><p className="mb-1 text-xs text-muted-foreground">Your answer ({q.answer.input_mode}{q.answer.transcript_confidence ? `, transcription confidence ${(q.answer.transcript_confidence * 100).toFixed(0)}%` : ""})</p>{q.answer.transcript}</div>
          {e && (
            <div className="grid gap-4 lg:grid-cols-[1fr_220px]">
              <div className="space-y-3">
                <div className="flex items-center gap-3"><span className={`text-3xl font-semibold tabular-nums ${scoreTone(e.score)}`}>{e.score.toFixed(1)}</span><span className="text-sm text-muted-foreground">/ 10 estimated · {e.verdict.replace("_", " ")}</span></div>
                <p className="text-sm">{e.feedback}</p>
                {e.evidence.length > 0 && <div className="space-y-1.5">{e.evidence.map((ev, i) => <p key={i} className="flex gap-2 text-sm"><Quote className="mt-0.5 size-4 shrink-0 text-primary" /><span><em>“{ev.quote}”</em> <span className="text-muted-foreground">— {ev.claim}</span></span></p>)}</div>}
                <div className="grid gap-3 sm:grid-cols-2">
                  {e.strengths.length > 0 && <div><p className="text-sm font-medium text-success">Strengths</p><ul className="list-disc pl-5 text-sm">{e.strengths.map((s) => <li key={s}>{s}</li>)}</ul></div>}
                  {e.weaknesses.length > 0 && <div><p className="text-sm font-medium text-warning">To improve</p><ul className="list-disc pl-5 text-sm">{e.weaknesses.map((s) => <li key={s}>{s}</li>)}</ul></div>}
                </div>
                {e.missing_concepts.length > 0 && <div className="flex flex-wrap gap-1.5">{e.missing_concepts.map((m) => <Badge key={m} variant="destructive">{m}</Badge>)}</div>}
                <p className="text-xs text-muted-foreground">Evaluated by {e.evaluator} · rubric v{e.rubric_version}</p>
              </div>
              <div className="h-52"><ResponsiveContainer><RadarChart data={radar}><PolarGrid stroke="hsl(var(--border))" /><PolarAngleAxis dataKey="dim" fontSize={10} stroke="hsl(var(--muted-foreground))" /><Radar dataKey="value" stroke="hsl(var(--primary))" fill="hsl(var(--primary))" fillOpacity={0.35} /></RadarChart></ResponsiveContainer></div>
            </div>
          )}
          {sp && q.answer.input_mode === "voice" && (
            <div className="grid gap-3 sm:grid-cols-4">
              <MetricBar label="Pace (wpm)" value={sp.words_per_minute} max={220} tone="bg-primary" />
              <MetricBar label="Fillers / 100 words" value={sp.filler_per_100_words} max={15} tone="bg-warning" />
              <MetricBar label="Pauses" value={sp.pause_count} max={15} tone="bg-primary" />
              <MetricBar label="Longest pause (s)" value={sp.longest_pause_seconds} max={10} tone="bg-primary" />
            </div>
          )}
        </>}
      </CardContent>
    </Card>
  );
}
