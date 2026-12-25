import { useSyncExternalStore } from "react";

export type Theme = "system" | "light" | "dark";
const KEY = "fp-theme";
const media = window.matchMedia("(prefers-color-scheme: dark)");
const listeners = new Set<() => void>();

const read = (): Theme => (localStorage.getItem(KEY) as Theme | null) ?? "system";
const apply = () => document.documentElement.classList.toggle("dark", read() === "dark" || (read() === "system" && media.matches));
media.addEventListener("change", apply);

export function setTheme(theme: Theme) {
  if (theme === "system") localStorage.removeItem(KEY);
  else localStorage.setItem(KEY, theme);
  apply();
  listeners.forEach((l) => l());
}

export const useTheme = () => useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, read);
