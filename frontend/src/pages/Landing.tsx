import { Link } from "react-router-dom";
import { ArrowRight, BarChart3, Brain, FileText, Gauge, Lock, Mic, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/AppLayout";
import { useAuth } from "@/lib/auth";

const FEATURES = [
  { icon: Mic, title: "Natural voice interviews", body: "Speak your answers. Ava listens, transcribes with Whisper and replies out loud, one question at a time." },
  { icon: Gauge, title: "Adaptive difficulty", body: "Strong answers unlock harder questions; weak ones trigger simpler diagnostic follow-ups. Every choice is explained." },
  { icon: FileText, title: "Resume-aware", body: "Upload your PDF resume and get questions anchored in your own projects and skills — never invented ones." },
  { icon: Brain, title: "Evidence-based scoring", body: "Seven rubric dimensions, each backed by quotes from what you actually said. Scores are clearly labelled estimates." },
  { icon: BarChart3, title: "Delivery analytics", body: "Pace, pauses, filler words and audio quality — measured, not guessed. No accent penalties, no personality judgements." },
  { icon: Sparkles, title: "Personal learning plan", body: "Weak topics become a prioritised plan with explanations and practice questions, tracked across interviews." },
];

export default function Landing() {
  const { user } = useAuth();
  return (
    <div className="min-h-screen">
      <header className="container flex h-16 items-center justify-between">
        <div className="flex items-center gap-2 font-semibold text-primary"><Logo className="size-8" /> VocaHire AI</div>
        <div className="flex items-center gap-2">
          <ThemeToggle />
          {user ? <Link to="/dashboard"><Button>Open dashboard</Button></Link> : (
            <>
              <Link to="/login" className="px-3 text-sm hover:text-primary">Sign in</Link>
              <Link to="/register"><Button>Get started</Button></Link>
            </>
          )}
        </div>
      </header>
      <section className="container grid items-center gap-10 py-16 lg:grid-cols-2 lg:py-24">
        <div>
          <span className="rounded-full bg-primary/15 px-3 py-1 text-xs font-medium text-primary">AI interview practice, by voice</span>
          <h1 className="mt-5 text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">
            Practise the interview <span className="text-primary">before</span> the interview.
          </h1>
          <p className="mt-5 max-w-xl text-lg text-muted-foreground">
            VocaHire AI runs realistic technical, HR and behavioral interviews by voice, adapts to your answers, and shows you
            exactly what to improve — with evidence from your own words.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to={user ? "/interviews/new" : "/register"}><Button size="lg">Start a mock interview <ArrowRight /></Button></Link>
            <Link to="/login"><Button size="lg" variant="outline">I have an account</Button></Link>
          </div>
          <p className="mt-6 flex items-center gap-2 text-xs text-muted-foreground"><Lock className="size-3.5" /> Audio is processed in memory and never stored. Delete your data any time.</p>
        </div>
        <div className="glow-card rounded-3xl bg-card p-6">
          <div className="flex items-center justify-between text-sm"><span className="font-medium">Interview for ML Engineer</span><span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs text-emerald-500">Listening</span></div>
          <div className="my-8 grid place-items-center">
            <div className="grid size-28 place-items-center rounded-full bg-[radial-gradient(circle_at_30%_25%,hsl(268_95%_80%),hsl(262_83%_55%)_45%,hsl(268_80%_28%))] text-3xl font-semibold text-white shadow-2xl">A</div>
          </div>
          <p className="rounded-2xl bg-muted p-4 text-sm">“Your model has 99% training accuracy but 70% validation accuracy. Walk me through how you would fix it.”</p>
          <div className="mt-4 grid grid-cols-3 gap-3 text-center text-xs">
            {[["Difficulty", "3 / 5"], ["Pace", "142 wpm"], ["Topic", "Overfitting"]].map(([k, v]) => (
              <div key={k} className="rounded-xl border p-2"><p className="text-muted-foreground">{k}</p><p className="font-medium">{v}</p></div>
            ))}
          </div>
        </div>
      </section>
      <section className="container grid gap-4 pb-20 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map(({ icon: Icon, title, body }) => (
          <div key={title} className="rounded-2xl border bg-card p-6">
            <Icon className="size-6 text-primary" aria-hidden />
            <h3 className="mt-3 font-semibold">{title}</h3>
            <p className="mt-1.5 text-sm text-muted-foreground">{body}</p>
          </div>
        ))}
      </section>
      <footer className="border-t py-6 text-center text-xs text-muted-foreground">VocaHire AI · Scores are AI estimates for practice, not hiring decisions.</footer>
    </div>
  );
}
