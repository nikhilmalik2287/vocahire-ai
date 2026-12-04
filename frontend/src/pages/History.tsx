import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { History as HistoryIcon, Mic, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import type { Session } from "@/lib/types";
import { PageHeader } from "@/components/AppLayout";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, EmptyState, ErrorState, Loading } from "@/components/ui/misc";
import { CATEGORY_LABELS, fmtDate, fmtScore, scoreTone } from "@/lib/utils";

const STATUS: Record<string, "success" | "warning" | "secondary" | "outline"> = { completed: "success", in_progress: "warning", paused: "warning", created: "secondary", abandoned: "outline" };

export default function History() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["interviews"], queryFn: () => api<Session[]>("/api/interviews") });
  const del = useMutation({ mutationFn: (id: string) => api(`/api/interviews/${id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries() });
  return (
    <div>
      <PageHeader title="Interview history" description="Revisit transcripts, feedback and reports." actions={<Link to="/interviews/new"><Button><Mic /> New interview</Button></Link>} />
      {list.isLoading ? <Loading /> : list.isError ? <ErrorState message="Couldn't load interviews." onRetry={() => list.refetch()} /> :
        list.data!.length === 0 ? <EmptyState icon={<HistoryIcon />} title="No interviews yet" description="Start your first mock interview to build your history." action={<Link to="/interviews/new"><Button>Start interview</Button></Link>} /> : (
          <Card className="divide-y overflow-hidden">
            {list.data!.map((s) => {
              const href = s.status === "completed" ? `/interviews/${s.id}/report` : s.status === "abandoned" ? null : `/interviews/${s.id}/live`;
              return (
                <div key={s.id} className="flex flex-wrap items-center gap-4 p-4">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">{s.config.job_role}</p>
                    <p className="text-xs text-muted-foreground">{CATEGORY_LABELS[s.config.category]} · {s.config.experience_level} · {fmtDate(s.created_at)} · {s.question_count} questions{s.provider_mode === "demo" ? " · demo" : ""}</p>
                  </div>
                  <Badge variant={STATUS[s.status]}>{s.status.replace("_", " ")}</Badge>
                  <span className={`w-12 text-right text-lg font-semibold tabular-nums ${scoreTone(s.overall_score)}`}>{fmtScore(s.overall_score)}</span>
                  {href ? <Link to={href}><Button size="sm" variant="outline">{s.status === "completed" ? "Report" : "Continue"}</Button></Link> : <span className="w-[74px]" />}
                  <Button size="icon" variant="ghost" aria-label="Delete interview" onClick={() => { if (confirm("Delete this interview, its transcript and report permanently?")) del.mutate(s.id); }}><Trash2 /></Button>
                </div>
              );
            })}
          </Card>
        )}
    </div>
  );
}
