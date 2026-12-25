import { useState, useSyncExternalStore } from "react";

const wideScreen = window.matchMedia("(min-width: 1280px)");
const KEY = "fp-inbox-panel";

/** The details beside a conversation: a column when there is room, a drawer when there is not. */
export function usePanel(roomy = true) {
  const big = useSyncExternalStore((l) => { wideScreen.addEventListener("change", l); return () => wideScreen.removeEventListener("change", l); }, () => wideScreen.matches);
  const wide = roomy && big;
  const [shown, setShown] = useState(() => localStorage.getItem(KEY) !== "off");
  const [drawer, setDrawer] = useState(false);
  const toggle = () => {
    if (!wide) { setDrawer(true); return; }
    setShown(!shown);
    localStorage.setItem(KEY, shown ? "off" : "on");
  };
  return { wide, shown, drawer, toggle, closeDrawer: () => setDrawer(false) };
}
