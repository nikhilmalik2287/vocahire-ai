import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/form";
import { Alert } from "@/components/ui/misc";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/AppLayout";
import { useAuth } from "@/lib/auth";
import { api, ApiError } from "@/lib/api";

function Shell({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="sidebar-gradient hidden flex-col justify-between p-10 text-white lg:flex">
        <Link to="/" className="flex items-center gap-2 text-lg font-semibold"><Logo className="size-8" /> VocaHire AI</Link>
        <div>
          <p className="text-3xl font-semibold leading-snug">“The best way to get calm in interviews is to have more of them.”</p>
          <p className="mt-3 text-white/75">Practise by voice with an interviewer that adapts to you.</p>
        </div>
        <p className="text-xs text-white/60">Scores are AI estimates for practice.</p>
      </div>
      <div className="relative flex items-center justify-center p-6">
        <ThemeToggle className="absolute right-4 top-4" />
        <div className="w-full max-w-sm">
          <h1 className="text-2xl font-semibold">{title}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>
          <div className="mt-6">{children}</div>
          {footer && <div className="mt-6 text-center text-sm text-muted-foreground">{footer}</div>}
        </div>
      </div>
    </div>
  );
}

export function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const loc = useLocation() as { state?: { from?: string } };
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      nav(loc.state?.from ?? "/dashboard", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign in failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Shell title="Welcome back" subtitle="Sign in to continue practising." footer={<>New here? <Link className="text-primary hover:underline" to="/register">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert kind="error" title={error} />}
        <div className="space-y-1.5"><Label htmlFor="email">Email</Label><Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div className="space-y-1.5">
          <div className="flex justify-between"><Label htmlFor="pw">Password</Label><Link to="/forgot-password" className="text-xs text-primary hover:underline">Forgot password?</Link></div>
          <Input id="pw" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        <Button type="submit" className="w-full" loading={busy}>Sign in</Button>
      </form>
    </Shell>
  );
}

export function Register() {
  const { register } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ full_name: "", email: "", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const weak = f.password.length > 0 && !(f.password.length >= 8 && /[A-Za-z]/.test(f.password) && /\d/.test(f.password));
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (weak) return;
    setBusy(true);
    setError(null);
    try {
      await register(f.full_name, f.email, f.password);
      nav("/dashboard", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Registration failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Shell title="Create your account" subtitle="Free to start. Your data stays yours." footer={<>Already registered? <Link className="text-primary hover:underline" to="/login">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        {error && <Alert kind="error" title={error} />}
        <div className="space-y-1.5"><Label htmlFor="name">Full name</Label><Input id="name" autoComplete="name" required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></div>
        <div className="space-y-1.5"><Label htmlFor="email">Email</Label><Input id="email" type="email" autoComplete="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></div>
        <div className="space-y-1.5">
          <Label htmlFor="pw">Password</Label>
          <Input id="pw" type="password" autoComplete="new-password" required value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} aria-describedby="pw-hint" />
          <p id="pw-hint" className={weak ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>At least 8 characters with a letter and a number.</p>
        </div>
        <Button type="submit" className="w-full" loading={busy} disabled={weak}>Create account</Button>
      </form>
    </Shell>
  );
}

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [done, setDone] = useState<string | null>(null);
  const [devToken, setDevToken] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await api<{ detail: string; dev_token?: string }>("/api/auth/password-reset/request", { method: "POST", json: { email } });
      setDone(r.detail);
      setDevToken(r.dev_token ?? null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Request failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Shell title="Reset your password" subtitle="We'll send a reset link to your email." footer={<Link className="text-primary hover:underline" to="/login">Back to sign in</Link>}>
      {done ? (
        <div className="space-y-3">
          <Alert kind="info" title={done} />
          {devToken && <Alert kind="warning" title="Development mode">No email service is configured. <Link className="text-primary underline" to={`/reset-password?token=${devToken}`}>Open the reset link</Link></Alert>}
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert kind="error" title={error} />}
          <div className="space-y-1.5"><Label htmlFor="email">Email</Label><Input id="email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
          <Button type="submit" className="w-full" loading={busy}>Send reset link</Button>
        </form>
      )}
    </Shell>
  );
}

export function ResetPassword() {
  const [params] = useSearchParams();
  const [pw, setPw] = useState("");
  const [ok, setOk] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/api/auth/password-reset/confirm", { method: "POST", json: { token: params.get("token"), new_password: pw } });
      setOk(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Reset failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Shell title="Choose a new password" subtitle="This signs you out on all devices.">
      {ok ? (
        <div className="space-y-4 text-center"><CheckCircle2 className="mx-auto size-10 text-success" /><p>Password updated.</p><Link to="/login"><Button className="w-full">Sign in</Button></Link></div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert kind="error" title={error} />}
          <div className="space-y-1.5"><Label htmlFor="pw">New password</Label><Input id="pw" type="password" autoComplete="new-password" minLength={8} required value={pw} onChange={(e) => setPw(e.target.value)} /></div>
          <Button type="submit" className="w-full" loading={busy}>Update password</Button>
        </form>
      )}
    </Shell>
  );
}
