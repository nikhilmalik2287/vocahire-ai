import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PageHeader, ThemeToggle, usePublicConfig } from "@/components/AppLayout";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label, Select, Textarea } from "@/components/ui/form";
import { Alert } from "@/components/ui/misc";

export default function Settings() {
  const { user, reload, logout } = useAuth();
  const cfg = usePublicConfig();
  const nav = useNavigate();
  const [p, setP] = useState({ full_name: "", headline: "", target_role: "", experience_level: "", years_experience: "", bio: "", retention_days: 365 });
  const [msg, setMsg] = useState<{ kind: "info" | "error"; text: string } | null>(null);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!user) return;
    const pr = user.profile;
    setP({ full_name: user.full_name, headline: pr?.headline ?? "", target_role: pr?.target_role ?? "", experience_level: pr?.experience_level ?? "",
      years_experience: pr?.years_experience?.toString() ?? "", bio: pr?.bio ?? "", retention_days: pr?.retention_days ?? 365 });
  }, [user]);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api("/api/users/me", { method: "PATCH", json: { ...p, experience_level: p.experience_level || null, years_experience: p.years_experience ? Number(p.years_experience) : null } });
      await reload();
      setMsg({ kind: "info", text: "Profile saved." });
    } catch (err) { setMsg({ kind: "error", text: (err as ApiError).message }); } finally { setBusy(false); }
  };
  const changePw = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api("/api/auth/change-password", { method: "POST", json: pw });
      logout(); nav("/login");
    } catch (err) { setMsg({ kind: "error", text: (err as ApiError).message }); }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title="Profile and settings" />
      {msg && <Alert kind={msg.kind} title={msg.text} />}
      <Card><CardHeader><CardTitle>Profile</CardTitle><CardDescription>Used to tailor your interviews.</CardDescription></CardHeader><CardContent>
        <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5"><Label htmlFor="n">Full name</Label><Input id="n" value={p.full_name} onChange={(e) => setP({ ...p, full_name: e.target.value })} required /></div>
          <div className="space-y-1.5"><Label htmlFor="em">Email</Label><Input id="em" value={user?.email ?? ""} disabled /></div>
          <div className="space-y-1.5"><Label htmlFor="tr">Target role</Label><Input id="tr" value={p.target_role} onChange={(e) => setP({ ...p, target_role: e.target.value })} /></div>
          <div className="space-y-1.5"><Label htmlFor="lv">Experience level</Label><Select id="lv" value={p.experience_level} onChange={(e) => setP({ ...p, experience_level: e.target.value })}><option value="">—</option>{["intern", "junior", "mid", "senior", "lead"].map((l) => <option key={l} value={l}>{l}</option>)}</Select></div>
          <div className="space-y-1.5"><Label htmlFor="yx">Years of experience</Label><Input id="yx" type="number" min={0} max={60} value={p.years_experience} onChange={(e) => setP({ ...p, years_experience: e.target.value })} /></div>
          <div className="space-y-1.5"><Label htmlFor="hl">Headline</Label><Input id="hl" value={p.headline} onChange={(e) => setP({ ...p, headline: e.target.value })} /></div>
          <div className="space-y-1.5 sm:col-span-2"><Label htmlFor="bio">Bio</Label><Textarea id="bio" maxLength={2000} value={p.bio} onChange={(e) => setP({ ...p, bio: e.target.value })} /></div>
          <div className="sm:col-span-2"><Button type="submit" loading={busy}>Save profile</Button></div>
        </form>
      </CardContent></Card>
      <Card><CardHeader><CardTitle>Appearance</CardTitle></CardHeader><CardContent className="flex items-center justify-between"><span className="text-sm">Dark / light theme</span><ThemeToggle className="border" /></CardContent></Card>
      <Card><CardHeader><CardTitle>Privacy and data</CardTitle><CardDescription>{cfg.data?.privacy.note}</CardDescription></CardHeader><CardContent className="space-y-4">
        <div className="flex flex-wrap items-center gap-3"><Label htmlFor="ret">Automatically delete interviews and resumes after</Label>
          <Select id="ret" className="w-40" value={p.retention_days} onChange={(e) => setP({ ...p, retention_days: Number(e.target.value) })}>{[30, 90, 180, 365, 730].map((d) => <option key={d} value={d}>{d} days</option>)}</Select>
          <Button variant="outline" size="sm" onClick={save}>Save</Button></div>
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
          <li>Raw answer audio is never stored.</li><li>Resume PDFs are discarded after text extraction.</li>
          <li>Your data is never used for anything except your own interview practice.</li>
          <li>{cfg.data?.demo_mode ? "Demo mode: no data leaves this server." : `Answers are sent to the AI provider (${cfg.data?.llm ?? "Groq"}) for transcription and evaluation.`}</li>
        </ul>
      </CardContent></Card>
      <Card><CardHeader><CardTitle>Change password</CardTitle><CardDescription>Signs you out on every device.</CardDescription></CardHeader><CardContent>
        <form onSubmit={changePw} className="grid gap-3 sm:grid-cols-3">
          <Input type="password" placeholder="Current password" autoComplete="current-password" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
          <Input type="password" placeholder="New password" autoComplete="new-password" minLength={8} required value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
          <Button type="submit" variant="outline">Update password</Button>
        </form>
      </CardContent></Card>
      <Card className="border-destructive/40"><CardHeader><CardTitle className="text-destructive">Delete account</CardTitle><CardDescription>Permanently deletes your account, resumes, interviews, transcripts and reports. This cannot be undone.</CardDescription></CardHeader><CardContent>
        <Button variant="destructive" onClick={async () => { if (prompt('Type DELETE to permanently delete your account') === "DELETE") { await api("/api/users/me", { method: "DELETE" }); logout(); nav("/"); } }}>Delete my account</Button>
      </CardContent></Card>
    </div>
  );
}
