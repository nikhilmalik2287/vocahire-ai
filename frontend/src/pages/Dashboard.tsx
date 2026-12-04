import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, BookOpen, History, Mic } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, PolarAngleAxis, PolarGrid, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import type { Dashboard as D, Progress } from "@/lib/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, EmptyState, ErrorState, Skeleton } from "@/components/ui/misc";
import { MetricBar, ScoreRing } from "@/components/ScoreRing";
import { CATEGORY_LABELS, fmtDate, fmtScore, scoreTone } from "@/lib/utils";

export const chartTooltip = { contentStyle: { background: "hsl(var(--card))", border: "1px solid hsl(var(--border))", borderRadius: 12, fontSize: 12 } };

export default function Dashboard() {
  const dash = useQuery({ queryKey: ["dashboard"], queryFn: () => api<D>("/api/analytics/dashboard") });
  const prog = useQuery({ queryKey: ["progress"], queryFn: () => api<Progress>("/api/analytics/progress") });

  if (dash.isLoading) return <div className="grid gap-4 md:grid-cols-3">{[...Array(6)].map((_, i) => <Skeleton key={i} className="h-40" />)}</div>;
  if (dash.isError || !dash.data) return <ErrorState message="Couldn't load your dashboard." onRetry={() => dash.refetch()} />;
  const d = dash.data;
  const first = d.user_name.split(" ")[0];
  const radar = Object.entries(d.dimension_averages).map(([k, v]) => ({ dim: k[0].toUpperCase() + k.slice(1), value: v ?? 0 }));
  const series = (prog.data?.series ?? []).map((p, i) => ({ name: `#${i + 1}`, overall: p.overall, technical: p.technical }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-3xl bg-gradient-to-r from-primary/20 via-primary/10 to-transparent p-6">
        <div>
          <h1 className="text-2xl font-semibold">Welcome back, {first}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {d.total_interviews === 0 ? "Run your first mock interview to see your scores here." : `You've completed ${d.total_interviews} interview${d.total_interviews === 1 ? "" : "s"}. Keep the streak going.`}
          </p>
        </div>
        <Link to="/interviews/new"><Button size="lg"><Mic /> Start new interview</Button></Link>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Card className="glow-card"><CardContent className="flex items-center justify-center gap-6 pt-5">
          <ScoreRing value={d.average_score} label="Average score" sub="AI estimate, 0–10" />
        </CardContent></Card>
        <Card><CardHeader><CardDescription>Interviews completed</CardDescription><CardTitle className="text-4xl">{d.total_interviews}</CardTitle></CardHeader>
          <CardContent><Link to="/interviews" className="inline-flex items-center gap-1 text-sm text-primary hover:underline"><History className="size-4" /> View history</Link></CardContent></Card>
        <Card><CardHeader><CardDescription>Speaking pace</CardDescription><CardTitle className="text-4xl">{d.communication.words_per_minute ? Math.round(d.communication.words_per_minute) : "—"}<span className="ml-1 text-base font-normal text-muted-foreground">wpm</span></CardTitle></CardHeader>
          <CardContent className="text-sm text-muted-foreground">{d.communication.voice_answers} voice answers measured</CardContent></Card>
        <Card><CardHeader><CardDescription>Filler words</CardDescription><CardTitle className="text-4xl">{fmtScore(d.communication.filler_per_100_words)}<span className="ml-1 text-base font-normal text-muted-foreground">/ 100 words</span></CardTitle></CardHeader>
          <CardContent className="text-sm text-muted-foreground">Avg answer {d.communication.avg_answer_seconds ? `${Math.round(d.communication.avg_answer_seconds)}s` : "—"}</CardContent></Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Progress over time</CardTitle><CardDescription>Overall and technical scores per completed interview</CardDescription></CardHeader>
          <CardContent className="h-64">
            {series.length < 1 ? <p className="grid h-full place-items-center text-sm text-muted-foreground">Complete an interview to see your progress chart.</p> : (
              <ResponsiveContainer>
                <LineChart data={series}><CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" /><XAxis dataKey="name" stroke="hsl(var(--muted-foreground))" fontSize={12} /><YAxis domain={[0, 10]} stroke="hsl(var(--muted-foreground))" fontSize={12} /><Tooltip {...chartTooltip} />
                  <Line type="monotone" dataKey="overall" stroke="hsl(var(--primary))" strokeWidth={2.5} dot />
                  <Line type="monotone" dataKey="technical" stroke="hsl(var(--warning))" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Answer quality profile</CardTitle><CardDescription>Average rubric scores</CardDescription></CardHeader>
          <CardContent className="h-64">
            {radar.every((r) => !r.value) ? <p className="grid h-full place-items-center text-sm text-muted-foreground">No scored answers yet.</p> : (
              <ResponsiveContainer><RadarChart data={radar}><PolarGrid stroke="hsl(var(--border))" /><PolarAngleAxis dataKey="dim" fontSize={11} stroke="hsl(var(--muted-foreground))" /><Radar dataKey="value" stroke="hsl(var(--primary))" fill="hsl(var(--primary))" fillOpacity={0.35} /></RadarChart></ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader><CardTitle>Technical skill performance</CardTitle><CardDescription>Average by topic</CardDescription></CardHeader>
          <CardContent className="space-y-3">
            {d.topic_performance.length === 0 ? <p className="text-sm text-muted-foreground">Topics appear after your first interview.</p> :
              d.topic_performance.slice(0, 7).map((t) => <MetricBar key={t.topic} label={t.topic} value={t.score} />)}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Recent interviews</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {d.recent_interviews.length === 0 ? <EmptyState icon={<Mic />} title="No interviews yet" description="Your interviews will be listed here." /> :
              d.recent_interviews.map((r) => (
                <Link key={r.id} to={r.status === "completed" ? `/interviews/${r.id}/report` : `/interviews/${r.id}/live`} className="flex items-center justify-between rounded-xl border p-3 hover:bg-accent">
                  <div><p className="text-sm font-medium">{r.job_role}</p><p className="text-xs text-muted-foreground">{CATEGORY_LABELS[r.category]} · {fmtDate(r.created_at)}</p></div>
                  {r.status === "completed" ? <span className={`text-lg font-semibold tabular-nums ${scoreTone(r.overall_score)}`}>{fmtScore(r.overall_score)}</span> : <Badge variant="secondary">{r.status.replace("_", " ")}</Badge>}
                </Link>
              ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Recommended practice</CardTitle><CardDescription>From your weakest topics</CardDescription></CardHeader>
          <CardContent className="space-y-2">
            {d.recommended_topics.length === 0 ? <p className="text-sm text-muted-foreground">Recommendations appear after a completed interview.</p> :
              d.recommended_topics.map((r) => (
                <div key={r.id} className="rounded-xl border p-3"><div className="flex items-center justify-between"><p className="text-sm font-medium">{r.topic}</p><Badge variant={r.priority <= 2 ? "destructive" : "warning"}>P{r.priority}</Badge></div><p className="mt-1 text-xs text-muted-foreground">{r.reason}</p></div>
              ))}
            <Link to="/learning" className="inline-flex items-center gap-1 pt-1 text-sm text-primary hover:underline"><BookOpen className="size-4" /> Open learning plan <ArrowRight className="size-3" /></Link>
          </CardContent>
        </Card>
      </div>
      {d.topic_performance.length > 0 && (
        <Card><CardHeader><CardTitle>Topic comparison</CardTitle></CardHeader><CardContent className="h-56">
          <ResponsiveContainer><BarChart data={d.topic_performance}><CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" /><XAxis dataKey="topic" fontSize={11} stroke="hsl(var(--muted-foreground))" /><YAxis domain={[0, 10]} fontSize={11} stroke="hsl(var(--muted-foreground))" /><Tooltip {...chartTooltip} /><Bar dataKey="score" fill="hsl(var(--primary))" radius={[6, 6, 0, 0]} /></BarChart></ResponsiveContainer>
        </CardContent></Card>
      )}
      <p className="text-center text-xs text-muted-foreground">All scores are AI-generated estimates to guide practice — not objective measurements or hiring decisions.</p>
    </div>
  );
}
