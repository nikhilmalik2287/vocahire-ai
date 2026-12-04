import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, CheckCircle2, Mic } from "lucide-react";
import { api } from "@/lib/api";
import type { Recommendation } from "@/lib/types";
import { PageHeader } from "@/components/AppLayout";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge, EmptyState, ErrorState, Loading } from "@/components/ui/misc";
import { Select } from "@/components/ui/form";
import { fmtDate } from "@/lib/utils";

export default function Learning() {
  const qc = useQueryClient();
  const recs = useQuery({ queryKey: ["learning"], queryFn: () => api<Recommendation[]>("/api/learning") });
  const update = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => api(`/api/learning/${id}`, { method: "PATCH", json: { status } }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["learning"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  if (recs.isLoading) return <Loading />;
  if (recs.isError) return <ErrorState message="Couldn't load your learning plan." onRetry={() => recs.refetch()} />;
  const list = recs.data!;
  const done = list.filter((r) => r.status === "done").length;
  return (
    <div className="space-y-6">
      <PageHeader title="Learning plan" description="Built from the topics and concepts you found hardest. Mark items as you study them."
        actions={<Link to="/interviews/new"><Button><Mic /> Follow-up mock interview</Button></Link>} />
      {list.length === 0 ? <EmptyState icon={<BookOpen />} title="Nothing to study yet" description="Complete an interview and your personalised plan appears here." /> : <>
        <p className="text-sm text-muted-foreground"><CheckCircle2 className="mr-1 inline size-4 text-success" />{done} of {list.length} items done</p>
        <div className="grid gap-4 lg:grid-cols-2">
          {list.map((r) => (
            <Card key={r.id} className={r.status === "done" ? "opacity-60" : ""}>
              <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
                <div><CardTitle>{r.topic}</CardTitle><CardDescription>{r.reason}{r.created_at ? ` · ${fmtDate(r.created_at)}` : ""}</CardDescription></div>
                <Badge variant={r.priority <= 2 ? "destructive" : "warning"}>P{r.priority}</Badge>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <p>{r.explanation}</p>
                <details><summary className="cursor-pointer font-medium">Practice questions ({r.practice_questions.length})</summary><ul className="mt-2 list-disc space-y-1 pl-5 text-muted-foreground">{r.practice_questions.map((q) => <li key={q}>{q}</li>)}</ul></details>
                <details><summary className="cursor-pointer font-medium">Revision tips</summary><ul className="mt-2 list-disc space-y-1 pl-5 text-muted-foreground">{r.revision_tips.map((q) => <li key={q}>{q}</li>)}</ul></details>
                <div className="flex items-center gap-2"><span className="text-muted-foreground">Status</span>
                  <Select aria-label={`Status for ${r.topic}`} className="h-8 w-40" value={r.status} onChange={(e) => update.mutate({ id: r.id, status: e.target.value })}>
                    <option value="pending">To do</option><option value="in_progress">In progress</option><option value="done">Done</option>
                  </Select></div>
              </CardContent>
            </Card>
          ))}
        </div>
      </>}
    </div>
  );
}
