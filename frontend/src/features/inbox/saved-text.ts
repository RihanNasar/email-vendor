/** Unsent text, kept per conversation until the tab closes. */
import { useEffect, useState } from "react";
import type { S } from "@/api/client";

export interface Unsent {
  body: string;
  note: string;
  to?: string[];
  cc: string[];
  bcc: string[];
  files: S["FileOut"][];
}

const EMPTY: Unsent = { body: "", note: "", cc: [], bcc: [], files: [] };
const keyFor = (id: number | "new") => `fp-unsent-${id}`;

function read(id: number | "new"): Unsent {
  try {
    return { ...EMPTY, ...(JSON.parse(sessionStorage.getItem(keyFor(id)) ?? "{}") as Partial<Unsent>) };
  } catch {
    return EMPTY;
  }
}

export const hasUnsent = (value: Unsent) => Boolean(value.body.trim() || value.note.trim() || value.files.length);

/** Key the component by id: the text is read once, when it mounts. */
export function useUnsent(id: number | "new") {
  const [value, setValue] = useState(() => read(id));
  useEffect(() => {
    try {
      if (hasUnsent(value) || value.to || value.cc.length || value.bcc.length) sessionStorage.setItem(keyFor(id), JSON.stringify(value));
      else sessionStorage.removeItem(keyFor(id));
    } catch { /* storage is full or blocked: the text is still on screen */ }
  }, [id, value]);
  const set = (patch: Partial<Unsent> | ((v: Unsent) => Partial<Unsent>)) => setValue((v) => ({ ...v, ...(typeof patch === "function" ? patch(v) : patch) }));
  return [value, set] as const;
}
