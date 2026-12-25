/** Dates come from the API either as "2026-01-04" (a calendar day) or "2026-01-04T09:30:00Z" (a moment). */

const DAY = /^\d{4}-\d{2}-\d{2}$/;

export function toDate(value: string): Date {
  // new Date("2026-01-04") is midnight UTC, which is the day before in the Americas.
  if (DAY.test(value)) {
    const [y, m, d] = value.split("-").map(Number);
    return new Date(y, m - 1, d);
  }
  return new Date(value);
}

export function fmtDate(value?: string | null, now = new Date()): string {
  if (!value) return "";
  const date = toDate(value);
  return date.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: date.getFullYear() === now.getFullYear() ? undefined : "numeric",
  });
}

export function fmtDateTime(value?: string | null): string {
  if (!value) return "";
  return `${fmtDate(value)}, ${toDate(value).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`;
}

/** For lists: the time today, otherwise the day. */
export function fmtWhen(value?: string | null, now = new Date()): string {
  if (!value) return "";
  const date = toDate(value);
  if (date.toDateString() === now.toDateString())
    return date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return fmtDate(value, now);
}

export function fmtSpan(ms: number): string {
  const minutes = Math.round(Math.abs(ms) / 60000);
  if (minutes < 1) return "under a minute";
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return minutes % 60 && hours < 6 ? `${hours}h ${minutes % 60}m` : `${hours}h`;
  return `${Math.round(hours / 24)}d`;
}

export function fmtAgo(value?: string | null, now = Date.now()): string {
  if (!value) return "";
  const ms = now - toDate(value).getTime();
  return ms < 60000 ? "just now" : `${fmtSpan(ms)} ago`;
}

/** "42m left" or "18m over". Always words, so colour is never the only signal. */
export function timeLeft(value: string, now = Date.now()): { text: string; level: "over" | "soon" | "ok" } {
  const ms = toDate(value).getTime() - now;
  if (ms < 0) return { text: `${fmtSpan(ms)} over`, level: "over" };
  return { text: `${fmtSpan(ms)} left`, level: ms < 3600_000 ? "soon" : "ok" };
}

export function daysUntil(value: string, now = new Date()): number {
  const day = toDate(value);
  const a = Date.UTC(day.getFullYear(), day.getMonth(), day.getDate());
  const b = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((a - b) / 86400_000);
}

export function fmtMoney(amount?: number | null, currency = "USD", opts: { cents?: boolean } = {}): string {
  if (amount == null) return "";
  const cents = opts.cents ?? !Number.isInteger(Math.round(amount * 100) / 100);
  const n = amount.toLocaleString("en-US", { minimumFractionDigits: cents ? 2 : 0, maximumFractionDigits: cents ? 2 : 0 });
  return `${currency} ${n}`;
}

export function fmtNumber(value?: number | null, digits = 0): string {
  return value == null ? "" : value.toLocaleString("en-US", { maximumFractionDigits: digits });
}

export function fmtPct(value?: number | null): string {
  return value == null ? "" : `${Math.round(value)}%`;
}

export function fmtHours(value?: number | null): string {
  if (value == null) return "";
  if (value < 1) return `${Math.round(value * 60)} min`;
  return value < 48 ? `${Math.round(value * 10) / 10} h` : `${Math.round(value / 24)} days`;
}

export function fmtSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  return bytes < 1048576 ? `${Math.round(bytes / 1024)} KB` : `${(bytes / 1048576).toFixed(1)} MB`;
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
