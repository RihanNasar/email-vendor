import { useEffect, useRef } from "react";

/** Single-key shortcuts can be switched off in Settings (WCAG 2.1.4). */
const KEY = "fp-shortcuts";
export const shortcutsOn = () => localStorage.getItem(KEY) !== "off";
export const setShortcuts = (on: boolean) => localStorage.setItem(KEY, on ? "on" : "off");

const typing = (el: EventTarget | null) =>
  el instanceof HTMLElement && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName));

/**
 * useShortcuts({ e: done, j: next, "shift+x": range })
 * Ignored while typing, with a modifier held, or while a dialog or menu is open.
 */
export function useShortcuts(map: Record<string, (() => void) | undefined>, enabled = true) {
  const latest = useRef(map);
  useEffect(() => { latest.current = map; });
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      if (!shortcutsOn() || e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || typing(e.target)) return;
      if (document.querySelector('[role="dialog"], [role="menu"]')) return;
      const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
      const run = latest.current[e.shiftKey && /^[a-z]$/.test(key) ? `shift+${key}` : key];
      if (run) { e.preventDefault(); run(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enabled]);
}
