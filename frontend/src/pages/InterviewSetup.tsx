import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Brain, Code2, Gauge, Handshake, Layers, Network, Sparkles, Users } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { ResumeSummary, Session } from "@/lib/types";
import { PageHeader } from "@/components/AppLayout";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label, Select, Textarea } from "@/components/ui/form";
import { Alert } from "@/components/ui/misc";
import { cn } from "@/lib/utils";

const CATEGORIES = [
  { value: "technical", label: "Technical", icon: Code2, hint: "CS fundamentals, APIs, databases" },
  { value: "software_engineering", label: "Software engineering", icon: Layers, hint: "Design, testing, scaling" },
  { value: "ai_ml", label: "AI / ML", icon: Brain, hint: "Models, training, evaluation" },
  { value: "dsa", label: "DSA", icon: Network, hint: "Algorithms and data structures" },
  { value: "hr", label: "HR", icon: Handshake, hint: "Motivation, strengths, fit" },
  { value: "behavioral", label: "Behavioral", icon: Users, hint: "STAR stories: conflict, failure" },
  { value: "custom", label: "Custom", icon: Sparkles, hint: "Describe your own focus" },
];
const DIFF = ["Foundational", "Basic", "Applied", "Advanced", "Expert"];

export default function InterviewSetup() {
  const nav = useNavigate();
  const [params] = useSearchParams();
  const resumes = useQuery({ queryKey: ["resumes"], queryFn: () => api<ResumeSummary[]>("/api/resumes") });
  const [f, setF] = useState({
    job_role: "", experience_level: "junior", category: "technical", difficulty_mode: "adaptive", start_difficulty: 2,
    duration_minutes: 15, resume_id: params.get("resume") ?? "", programming_language: "", custom_focus: "",
  });
  const create = useMutation({
    mutationFn: () => api<Session>("/api/interviews", { method: "POST", json: {
      ...f, resume_id: f.resume_id || null, programming_language: f.programming_language || null, custom_focus: f.custom_focus || null,
    } }),
    onSuccess: (s) => nav(`/interviews/${s.id}/live`),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate(); };
  const set = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => setF((x) => ({ ...x, [k]: v }));
  const technical = !["hr", "behavioral"].includes(f.category);

  return (
    <form onSubmit={submit} className="mx-auto max-w-4xl">
      <PageHeader title="Configure your interview" description="Tell Ava what you're preparing for. You can change everything next time." />
      {create.isError && <Alert className="mb-4" kind="error" title={(create.error as ApiError).message} />}
      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>Interview type</CardTitle></CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-2" role="radiogroup" aria-label="Interview category">
              {CATEGORIES.map(({ value, label, icon: Icon, hint }) => (
                <button type="button" key={value} role="radio" aria-checked={f.category === value} onClick={() => set("category", value)}
                  className={cn("flex items-start gap-3 rounded-xl border p-3 text-left transition-colors hover:bg-accent", f.category === value && "border-primary bg-primary/10")}>
                  <Icon className="mt-0.5 size-5 text-primary" aria-hidden />
                  <span><span className="block text-sm font-medium">{label}</span><span className="text-xs text-muted-foreground">{hint}</span></span>
                </button>
              ))}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Role and experience</CardTitle></CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5 sm:col-span-2"><Label htmlFor="role">Job role</Label><Input id="role" required minLength={2} maxLength={120} placeholder="e.g. Machine Learning Engineer" value={f.job_role} onChange={(e) => set("job_role", e.target.value)} /></div>
              <div className="space-y-1.5"><Label htmlFor="lvl">Experience level</Label>
                <Select id="lvl" value={f.experience_level} onChange={(e) => set("experience_level", e.target.value)}>
                  {["intern", "junior", "mid", "senior", "lead"].map((l) => <option key={l} value={l}>{l[0].toUpperCase() + l.slice(1)}</option>)}
                </Select></div>
              {technical && <div className="space-y-1.5"><Label htmlFor="lang">Programming language (optional)</Label><Input id="lang" placeholder="Python, Java…" maxLength={40} value={f.programming_language} onChange={(e) => set("programming_language", e.target.value)} /></div>}
              <div className="space-y-1.5 sm:col-span-2"><Label htmlFor="resume">Resume (optional)</Label>
                <Select id="resume" value={f.resume_id} onChange={(e) => set("resume_id", e.target.value)}>
                  <option value="">No resume — general questions</option>
                  {resumes.data?.map((r) => <option key={r.id} value={r.id}>{r.filename}</option>)}
                </Select></div>
              {f.category === "custom" && <div className="space-y-1.5 sm:col-span-2"><Label htmlFor="focus">What should the interview focus on?</Label><Textarea id="focus" maxLength={1000} placeholder="e.g. Kafka, event-driven systems and data pipelines" value={f.custom_focus} onChange={(e) => set("custom_focus", e.target.value)} /></div>}
            </CardContent>
          </Card>
        </div>
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle className="flex items-center gap-2"><Gauge className="size-4 text-primary" /> Difficulty</CardTitle><CardDescription>Adaptive raises or lowers difficulty from your answers.</CardDescription></CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-2">
                {(["adaptive", "fixed"] as const).map((m) => (
                  <button type="button" key={m} onClick={() => set("difficulty_mode", m)} aria-pressed={f.difficulty_mode === m}
                    className={cn("rounded-xl border py-2 text-sm capitalize", f.difficulty_mode === m && "border-primary bg-primary/10 font-medium")}>{m}</button>
                ))}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="diff">{f.difficulty_mode === "adaptive" ? "Starting level" : "Level"}: {f.start_difficulty} · {DIFF[f.start_difficulty - 1]}</Label>
                <input id="diff" type="range" min={1} max={5} value={f.start_difficulty} onChange={(e) => set("start_difficulty", Number(e.target.value))} className="w-full accent-[hsl(var(--primary))]" />
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Duration</CardTitle></CardHeader>
            <CardContent className="grid grid-cols-4 gap-2">
              {[10, 15, 20, 30].map((m) => (
                <button type="button" key={m} onClick={() => set("duration_minutes", m)} aria-pressed={f.duration_minutes === m}
                  className={cn("rounded-xl border py-2 text-sm", f.duration_minutes === m && "border-primary bg-primary/10 font-medium")}>{m}m</button>
              ))}
            </CardContent>
          </Card>
          <Button type="submit" size="lg" className="w-full" loading={create.isPending} disabled={f.job_role.trim().length < 2}>Continue to interview</Button>
        </div>
      </div>
    </form>
  );
}
