import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const CATEGORY_LABELS: Record<string, string> = {
  technical: "Technical",
  hr: "HR",
  behavioral: "Behavioral",
  ai_ml: "AI / ML",
  software_engineering: "Software engineering",
  dsa: "DSA",
  custom: "Custom",
};

export function fmtScore(v: number | null | undefined, digits = 1): string {
  return v === null || v === undefined ? "—" : v.toFixed(digits);
}

export function fmtDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function fmtClock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export function scoreTone(v: number | null | undefined): string {
  if (v === null || v === undefined) return "text-muted-foreground";
  if (v >= 7.5) return "text-success";
  if (v >= 4.5) return "text-warning";
  return "text-destructive";
}

export function newTurnId(): string {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}
