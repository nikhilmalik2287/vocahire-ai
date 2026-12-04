import { useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { BarChart3, BookOpen, FileText, History, LayoutDashboard, LogOut, Menu, Mic, Moon, Settings, Shield, Sun, X } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/lib/auth";
import { useTheme } from "@/lib/theme";
import { api } from "@/lib/api";
import type { PublicConfig } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Logo } from "./Logo";

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/interviews/new", label: "New interview", icon: Mic },
  { to: "/interviews", label: "History", icon: History, end: true },
  { to: "/resumes", label: "Resumes", icon: FileText },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/learning", label: "Learning plan", icon: BookOpen },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function usePublicConfig() {
  return useQuery({ queryKey: ["config"], queryFn: () => api<PublicConfig>("/api/config"), staleTime: 300_000 });
}

export function DemoBanner() {
  const { data } = usePublicConfig();
  if (!data?.demo_mode) return null;
  return (
    <div className="border-b border-warning/30 bg-warning/10 px-4 py-2 text-center text-xs">
      <strong>Demo mode:</strong> no Groq API key is configured, so questions come from a curated bank, scores are simple
      keyword estimates and transcription uses your browser. Add <code>GROQ_API_KEY</code> to enable real AI.
    </div>
  );
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const items = user?.role === "admin" ? [...NAV, { to: "/admin", label: "Admin", icon: Shield }] : NAV;
  return (
    <div className="sidebar-gradient flex h-full flex-col text-sidebar-foreground">
      <Link to="/dashboard" className="flex items-center gap-2 px-6 py-6" onClick={onNavigate}>
        <Logo className="size-8" /> <span className="text-lg font-semibold tracking-tight">VocaHire AI</span>
      </Link>
      <nav className="flex-1 space-y-1 px-3" aria-label="Main">
        {items.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} onClick={onNavigate}
            className={({ isActive }) => cn(
              "flex items-center gap-3 rounded-full px-4 py-2.5 text-sm transition-colors",
              isActive ? "bg-black/85 font-medium text-white shadow-lg" : "text-white/85 hover:bg-white/10",
            )}>
            <Icon className="size-[18px]" aria-hidden /> {label}
          </NavLink>
        ))}
      </nav>
      <div className="border-t border-white/15 p-3">
        <button onClick={() => { logout(); nav("/login"); }} className="flex w-full items-center gap-3 rounded-full px-4 py-2.5 text-sm text-white/85 hover:bg-white/10">
          <LogOut className="size-[18px]" aria-hidden /> Sign out
        </button>
      </div>
    </div>
  );
}

export function ThemeToggle({ className }: { className?: string }) {
  const [theme, toggle] = useTheme();
  return (
    <button onClick={toggle} className={cn("rounded-full p-2 hover:bg-accent", className)} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}>
      {theme === "dark" ? <Sun className="size-5" /> : <Moon className="size-5" />}
    </button>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  );
}

export function AppLayout() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const live = /^\/interviews\/[^/]+\/live/.test(loc.pathname);
  return (
    <div className="flex min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block">
        <Sidebar />
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-64"><Sidebar onNavigate={() => setOpen(false)} /></div>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <DemoBanner />
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b bg-background/80 px-4 backdrop-blur lg:px-8">
          <button className="rounded-lg p-2 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            {open ? <X /> : <Menu />}
          </button>
          <div className="flex-1" />
          <ThemeToggle />
          <Link to="/settings" className="flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm hover:bg-accent">
            <span className="grid size-7 place-items-center rounded-full bg-primary text-xs font-semibold text-primary-foreground">
              {user?.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase()}
            </span>
            <span className="hidden sm:inline">{user?.full_name}</span>
          </Link>
        </header>
        <main className={cn("flex-1 px-4 py-6 lg:px-8", live && "py-4")}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
