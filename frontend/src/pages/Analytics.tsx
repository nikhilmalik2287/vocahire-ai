import { useQuery } from "@tanstack/react-query";
import { BarChart3, TrendingDown, TrendingUp } from "lucide-react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import type { Progress } from "@/lib/types";
import { PageHeader } from "@/components/AppLayout";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorState, Loading } from "@/components/ui/misc";
import { CATEGORY_LABELS, cn, fmtDate } from "@/lib/utils";
import { chartTooltip } from "./Dashboard";

export default function Analytics() {
  const p = useQuery({ queryKey: ["progress"], queryFn: () => api<Progress>("/api/analytics/progress") });
  if (p.isLoading) return <Loading />;
  if (p.isError || !p.data) return <ErrorState message="Couldn't load analytics." onRetry={() => p.refetch()} />;
  const data = p.data.series.map((s, i) => ({ ...s, label: `#${i + 1} ${fmtDate(s.date)}` }));
  return (
    <div className="space-y-6">
      <PageHeader title="Performance analytics" description="How your estimated scores and delivery change across interviews." />
      {data.length === 0 ? <EmptyState icon={<BarChart3 />} title="No completed interviews yet" description="Analytics appear once you finish an interview." /> : <>
        {p.data.trend !== null && (
          <Card><CardContent className="flex items-center gap-3 pt-5">
            {p.data.trend >= 0 ? <TrendingUp className="size-6 text-success" /> : <TrendingDown className="size-6 text-destructive" />}
            <p className="text-sm">Your last three interviews average <strong className={cn(p.data.trend >= 0 ? "text-success" : "text-destructive")}>{p.data.trend >= 0 ? "+" : ""}{p.data.trend.toFixed(1)}</strong> points compared with your first three.</p>
          </CardContent></Card>
        )}
        <Card><CardHeader><CardTitle>Score trends</CardTitle><CardDescription>Estimated 0–10 rubric scores per interview</CardDescription></CardHeader><CardContent className="h-80">
          <ResponsiveContainer><LineChart data={data}><CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" /><XAxis dataKey="label" fontSize={11} stroke="hsl(var(--muted-foreground))" /><YAxis domain={[0, 10]} fontSize={11} stroke="hsl(var(--muted-foreground))" /><Tooltip {...chartTooltip} /><Legend />
            <Line dataKey="overall" name="Overall" stroke="hsl(var(--primary))" strokeWidth={2.5} />
            <Line dataKey="technical" name="Technical" stroke="hsl(var(--warning))" />
            <Line dataKey="conceptual" name="Conceptual" stroke="hsl(200 90% 55%)" />
            <Line dataKey="problem_solving" name="Problem-solving" stroke="hsl(var(--success))" />
          </LineChart></ResponsiveContainer>
        </CardContent></Card>
        <div className="grid gap-4 lg:grid-cols-2">
          <Card><CardHeader><CardTitle>Delivery trends</CardTitle><CardDescription>Pace (wpm) and filler words per 100 words</CardDescription></CardHeader><CardContent className="h-64">
            <ResponsiveContainer><LineChart data={data}><CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" /><XAxis dataKey="label" fontSize={11} stroke="hsl(var(--muted-foreground))" /><YAxis yAxisId="l" fontSize={11} stroke="hsl(var(--muted-foreground))" /><YAxis yAxisId="r" orientation="right" fontSize={11} stroke="hsl(var(--muted-foreground))" /><Tooltip {...chartTooltip} /><Legend />
              <Line yAxisId="l" dataKey="wpm" name="WPM" stroke="hsl(var(--primary))" connectNulls />
              <Line yAxisId="r" dataKey="fillers_per_100" name="Fillers/100w" stroke="hsl(var(--warning))" connectNulls />
            </LineChart></ResponsiveContainer>
          </CardContent></Card>
          <Card><CardHeader><CardTitle>Topic improvement</CardTitle><CardDescription>Topics practised at least twice</CardDescription></CardHeader><CardContent className="space-y-2">
            {p.data.topic_improvement.length === 0 ? <p className="text-sm text-muted-foreground">Practise a topic twice to see its change.</p> : p.data.topic_improvement.map((t) => (
              <div key={t.topic} className="flex items-center justify-between rounded-xl border p-3 text-sm"><span>{t.topic}</span><span className="tabular-nums text-muted-foreground">{t.first.toFixed(1)} → {t.latest.toFixed(1)} <strong className={t.change >= 0 ? "text-success" : "text-destructive"}>({t.change >= 0 ? "+" : ""}{t.change.toFixed(1)})</strong></span></div>
            ))}
          </CardContent></Card>
        </div>
        <Card><CardHeader><CardTitle>All interviews</CardTitle></CardHeader><CardContent className="overflow-x-auto">
          <table className="w-full text-sm"><thead className="text-left text-muted-foreground"><tr><th className="py-2">Date</th><th>Role</th><th>Category</th><th className="text-right">Overall</th><th className="text-right">WPM</th></tr></thead>
            <tbody>{p.data.series.slice().reverse().map((s) => <tr key={s.session_id} className="border-t"><td className="py-2">{fmtDate(s.date)}</td><td>{s.job_role}</td><td>{CATEGORY_LABELS[s.category]}</td><td className="text-right tabular-nums">{s.overall?.toFixed(1) ?? "—"}</td><td className="text-right tabular-nums">{s.wpm ? Math.round(s.wpm) : "—"}</td></tr>)}</tbody></table>
        </CardContent></Card>
      </>}
    </div>
  );
}
