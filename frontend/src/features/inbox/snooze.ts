import { fmtDate } from "@/lib/format";

export interface SnoozeChoice { label: string; at: Date }

const at = (base: Date, days: number, hour: number) => new Date(base.getFullYear(), base.getMonth(), base.getDate() + days, hour);

/** Times that make sense from now: nothing in the past, nothing in the middle of the night. */
export function snoozeChoices(now = new Date()): SnoozeChoice[] {
  const hour = now.getHours();
  const choices: SnoozeChoice[] = [{ label: "In 2 hours", at: new Date(now.getTime() + 2 * 3600_000) }];
  if (hour < 14) choices.push({ label: "This afternoon", at: at(now, 0, 16) });
  choices.push({ label: "Tomorrow morning", at: at(now, 1, 8) });
  const toMonday = (8 - now.getDay()) % 7 || 7;
  if (toMonday > 1 && toMonday < 7) choices.push({ label: "Monday morning", at: at(now, toMonday, 8) });
  choices.push({ label: "In a week", at: at(now, 7, 8) });
  return choices;
}

export function fmtSnooze(date: Date, now = new Date()): string {
  const time = date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  if (date.toDateString() === now.toDateString()) return time;
  const near = date.getTime() - now.getTime() < 6 * 86400_000;
  return `${near ? date.toLocaleDateString("en-GB", { weekday: "short" }) : fmtDate(date.toISOString(), now)} ${time}`;
}

/** For <input type="datetime-local">, which has no time zone. */
export function toLocalInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}
