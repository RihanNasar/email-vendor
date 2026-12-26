import { useContext, useEffect, useRef, useState } from "react";
import { UNSAFE_NavigationContext } from "react-router-dom";
import { Confirm } from "@/ui";

type Navigator = Pick<React.ContextType<typeof UNSAFE_NavigationContext>["navigator"], "push" | "replace">;

/**
 * Holds every way off the page until `ask` lets it go: links, shortcuts, the back button and closing the tab.
 * React Router's own blocker needs its data router, which this app does not use.
 *
 * Going back cannot be cancelled, so a second history entry for this same page sits on top while there is
 * something to lose. Back lands on the first one, the page stays as it is, and there is time to ask.
 */
function hold(navigator: Navigator, ask: (go: () => void) => void): () => void {
  const { push, replace } = navigator;
  const cover = () => {
    const state = window.history.state as { idx?: number; held?: boolean } | null;
    if (!state?.held) window.history.pushState({ ...state, idx: (state?.idx ?? 0) + 1, held: true }, "");
  };
  cover();
  // Replacing takes the extra entry away again.
  navigator.push = (...args) => ask(() => replace(...args));
  navigator.replace = (...args) => ask(() => replace(...args));
  const onPop = () => {
    cover();
    ask(() => window.history.go(-2));
  };
  const onClose = (e: BeforeUnloadEvent) => e.preventDefault();
  window.addEventListener("popstate", onPop);
  window.addEventListener("beforeunload", onClose);
  return () => {
    navigator.push = push;
    navigator.replace = replace;
    window.removeEventListener("popstate", onPop);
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
