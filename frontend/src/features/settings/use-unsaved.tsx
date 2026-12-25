import { useContext, useEffect, useRef, useState } from "react";
import { UNSAFE_NavigationContext } from "react-router-dom";
import { Confirm } from "@/ui";

type Navigator = Pick<React.ContextType<typeof UNSAFE_NavigationContext>["navigator"], "push" | "replace">;

/**
 * Holds every way off the page until `ask` lets it go: links, shortcuts, the back button and closing the tab.
 * React Router's own blocker needs its data router, which this app does not use.
 */
function hold(navigator: Navigator, ask: (go: () => void) => void): () => void {
  const { push, replace } = navigator;
  const here = (window.history.state as { idx?: number } | null)?.idx ?? 0;
  let returning = false;
  navigator.push = (...args) => ask(() => push(...args));
  navigator.replace = (...args) => ask(() => replace(...args));
  const onPop = (e: PopStateEvent) => {
    const delta = ((e.state as { idx?: number } | null)?.idx ?? 0) - here;
    if (returning || delta) e.stopImmediatePropagation();
    if (returning) returning = false;
    else if (delta) {
      returning = true;
      window.history.go(-delta);
      ask(() => window.history.go(delta));
    }
  };
  const onClose = (e: BeforeUnloadEvent) => e.preventDefault();
  window.addEventListener("popstate", onPop, true);
  window.addEventListener("beforeunload", onClose);
  return () => {
    navigator.push = push;
    navigator.replace = replace;
    window.removeEventListener("popstate", onPop, true);
    window.removeEventListener("beforeunload", onClose);
  };
}

export function UnsavedGuard({ when }: { when: boolean }) {
  const { navigator } = useContext(UNSAFE_NavigationContext);
  const [open, setOpen] = useState(false);
  const go = useRef<(() => void) | null>(null);
  const release = useRef<(() => void) | null>(null);
  useEffect(() => {
    if (!when) return;
    release.current = hold(navigator, (next) => { go.current = next; setOpen(true); });
    return () => { release.current?.(); release.current = null; };
  }, [when, navigator]);
  const leave = () => {
    release.current?.();
    release.current = null;
    setOpen(false);
    go.current?.();
  };
  return <Confirm open={open} onOpenChange={setOpen} title="Leave without saving?" action="Leave" onConfirm={leave}>The changes on this page have not been saved.</Confirm>;
}
