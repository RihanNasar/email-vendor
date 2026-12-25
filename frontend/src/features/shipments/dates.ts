/** Calendar days as the API writes them: "2026-01-04", always in the reader's own time zone. */
import { toDate } from "@/lib/format";

export function isoDay(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

export const todayIso = () => isoDay(new Date());

export function addDays(day: string, days: number): string {
  const date = toDate(day);
  date.setDate(date.getDate() + days);
  return isoDay(date);
}

/** Days from a to b; negative when b is earlier. */
export function dayGap(a: string, b: string): number {
  const [x, y] = [toDate(a), toDate(b)];
  return Math.round((Date.UTC(y.getFullYear(), y.getMonth(), y.getDate()) - Date.UTC(x.getFullYear(), x.getMonth(), x.getDate())) / 86400_000);
}

/** When something happened, from a date field: now for today, otherwise the middle of that day. */
export const momentOn = (day: string) => (day === todayIso() ? new Date() : new Date(`${day}T12:00:00`)).toISOString();
