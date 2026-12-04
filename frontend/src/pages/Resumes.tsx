import { useRef, useState, type DragEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Briefcase, FileText, FolderGit2, GraduationCap, Mic, Trash2, Upload } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { Resume, ResumeSummary } from "@/lib/types";
import { PageHeader, usePublicConfig } from "@/components/AppLayout";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert, Badge, EmptyState, ErrorState, Loading } from "@/components/ui/misc";
import { cn, fmtDate } from "@/lib/utils";

export default function Resumes() {
  const qc = useQueryClient();
  const cfg = usePublicConfig();
  const list = useQuery({ queryKey: ["resumes"], queryFn: () => api<ResumeSummary[]>("/api/resumes") });
  const [selected, setSelected] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const maxMb = cfg.data?.max_resume_mb ?? 5;

  const upload = useMutation({
    mutationFn: (file: File) => {
      if (!file.name.toLowerCase().endsWith(".pdf")) throw new ApiError(415, "Please choose a PDF file.");
      if (file.size > maxMb * 1024 * 1024) throw new ApiError(413, `The file is larger than ${maxMb} MB.`);
      const fd = new FormData();
      fd.append("file", file);
      return api<Resume>("/api/resumes/upload", { method: "POST", body: fd });
    },
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["resumes"] }); setSelected(r.id); },
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/api/resumes/${id}`, { method: "DELETE" }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["resumes"] }); setSelected(null); },
  });
  const onDrop = (e: DragEvent) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f) upload.mutate(f); };
  const current = selected ?? list.data?.[0]?.id ?? null;

  return (
    <div>
      <PageHeader title="Resume intelligence" description="Upload a PDF resume to get questions grounded in your own skills and projects." />
      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <div className="space-y-4">
          <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={onDrop}
            className={cn("rounded-2xl border-2 border-dashed p-6 text-center transition-colors", drag ? "border-primary bg-primary/10" : "border-border")}>
            <Upload className="mx-auto size-8 text-primary" aria-hidden />
            <p className="mt-2 text-sm font-medium">Drop your resume here</p>
            <p className="text-xs text-muted-foreground">PDF only · up to {maxMb} MB · text-based (not scanned)</p>
            <input ref={input} type="file" accept="application/pdf,.pdf" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ""; }} />
            <Button className="mt-4" onClick={() => input.current?.click()} loading={upload.isPending}>{upload.isPending ? "Analysing…" : "Choose PDF"}</Button>
          </div>
          {upload.isError && <Alert kind="error" title={(upload.error as Error).message} />}
          <p className="text-xs text-muted-foreground">The PDF is read once and discarded. Only the extracted text and structure are saved, and you can delete them any time.</p>
          {list.isLoading ? <Loading /> : list.isError ? <ErrorState message="Couldn't load resumes." onRetry={() => list.refetch()} /> :
            list.data!.length === 0 ? <EmptyState icon={<FileText />} title="No resumes yet" description="Upload one to personalise your interviews." /> :
            <div className="space-y-2">
              {list.data!.map((r) => (
                <button key={r.id} onClick={() => setSelected(r.id)} className={cn("flex w-full items-center gap-3 rounded-xl border p-3 text-left hover:bg-accent", current === r.id && "border-primary bg-primary/5")}>
                  <FileText className="size-5 text-primary" aria-hidden />
                  <div className="min-w-0 flex-1"><p className="truncate text-sm font-medium">{r.filename}</p><p className="text-xs text-muted-foreground">{fmtDate(r.created_at)} · {r.skill_count} skills</p></div>
                </button>
              ))}
            </div>}
        </div>
        {current ? <ResumeDetail id={current} onDelete={() => remove.mutate(current)} deleting={remove.isPending} /> :
          <Card className="grid min-h-[300px] place-items-center"><p className="text-sm text-muted-foreground">Upload a resume to see its analysis.</p></Card>}
      </div>
    </div>
  );
}

const ENTRY_ICON = { education: GraduationCap, experience: Briefcase, project: FolderGit2 };

function ResumeDetail({ id, onDelete, deleting }: { id: string; onDelete: () => void; deleting: boolean }) {
  const r = useQuery({ queryKey: ["resume", id], queryFn: () => api<Resume>(`/api/resumes/${id}`) });
  const qs = useQuery({ queryKey: ["resume-q", id], queryFn: () => api<{ question: string; topic: string; based_on: string }[]>(`/api/resumes/${id}/questions`), enabled: !!r.data });
  if (r.isLoading) return <Loading label="Loading analysis…" />;
  if (r.isError || !r.data) return <ErrorState message="Couldn't load this resume." onRetry={() => r.refetch()} />;
  const d = r.data;
  const demo = d.extraction_method.includes("demo") || d.extraction_method.includes("fallback");
  const groups = (["experience", "project", "education"] as const).map((k) => ({ k, items: d.entries.filter((e) => e.kind === k) }));
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
          <div><CardTitle>{d.structured_profile.headline || d.filename}</CardTitle><CardDescription>{d.page_count} page(s) · extracted by {d.extraction_method}</CardDescription></div>
          <div className="flex gap-2">
            <Link to={`/interviews/new?resume=${d.id}`}><Button size="sm"><Mic /> Interview with this resume</Button></Link>
            <Button size="sm" variant="outline" onClick={() => { if (confirm("Delete this resume and its extracted data?")) onDelete(); }} loading={deleting} aria-label="Delete resume"><Trash2 /></Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          {demo && <Alert kind="warning" title="Rule-based extraction">This resume was analysed without the AI model, so some sections may be missed.</Alert>}
          {d.summary && <p className="text-sm">{d.summary}</p>}
          {d.structured_profile.notes?.map((n) => <p key={n} className="text-xs text-muted-foreground">{n}</p>)}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Skills ({d.skills.length})</CardTitle><CardDescription>Only skills found in your resume text are kept.</CardDescription></CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {d.skills.length === 0 ? <p className="text-sm text-muted-foreground">No skills recognised.</p> : d.skills.map((s) => <Badge key={s.name} variant="secondary" title={s.evidence ?? undefined}>{s.name}</Badge>)}
        </CardContent>
      </Card>
      <div className="grid gap-4 md:grid-cols-3">
        {groups.map(({ k, items }) => {
          const Icon = ENTRY_ICON[k];
          return (
            <Card key={k}><CardHeader><CardTitle className="flex items-center gap-2 capitalize"><Icon className="size-4 text-primary" /> {k === "project" ? "Projects" : k}</CardTitle></CardHeader>
              <CardContent className="space-y-3">{items.length === 0 ? <p className="text-sm text-muted-foreground">None detected.</p> : items.map((e, i) => (
                <div key={i}><p className="text-sm font-medium">{e.title}</p><p className="text-xs text-muted-foreground">{[e.organization, e.period].filter(Boolean).join(" · ")}</p>{e.description && <p className="mt-1 text-xs">{e.description}</p>}</div>
              ))}</CardContent></Card>
          );
        })}
      </div>
      <Card>
        <CardHeader><CardTitle>Personalised questions</CardTitle><CardDescription>Generated from your resume — preview of what the interviewer may ask.</CardDescription></CardHeader>
        <CardContent className="space-y-2">
          {qs.isLoading ? <Loading label="Generating…" /> : qs.isError ? <p className="text-sm text-muted-foreground">Couldn't generate questions right now.</p> :
            qs.data?.map((q, i) => <div key={i} className="rounded-xl border p-3"><p className="text-sm">{q.question}</p><p className="mt-1 text-xs text-muted-foreground">Based on: {q.based_on}</p></div>)}
        </CardContent>
      </Card>
    </div>
  );
}
