/** Reading mail text: quoted history, links, and finding the words a value was read from. */
import { readAddress } from "@/lib/address";

const REPLY_HEADERS = [
  /^\s*On\b.{4,200}\bwrote:\s*$/i,
  /^\s*-{2,}\s*(Original Message|Forwarded message|Original Appointment)\s*-{2,}\s*$/i,
  /^\s*_{10,}\s*$/,
];

/** Splits what the sender typed from the history their mail program added under it. */
export function splitQuoted(text: string): { own: string; quoted: string } {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  let cut = -1;
  for (let i = 0; i < lines.length && cut < 0; i++) {
    // "On Monday ... wrote:" is often wrapped over two lines.
    const joined = i + 1 < lines.length ? `${lines[i]} ${lines[i + 1]}` : lines[i];
    if (REPLY_HEADERS.some((r) => r.test(lines[i]) || (/^\s*On\b/i.test(lines[i]) && r.test(joined)))) cut = i;
    else if (/^\s*From:\s/i.test(lines[i]) && lines.slice(i + 1, i + 6).some((l) => /^\s*(Sent|Date|To):\s/i.test(l))) cut = i;
  }
  if (cut < 0) {
    let start = lines.length;
    while (start > 0 && (/^\s*>/.test(lines[start - 1]) || !lines[start - 1].trim())) start--;
    if (lines.slice(start).some((l) => /^\s*>/.test(l))) cut = start;
  }
  const own = cut < 0 ? text : lines.slice(0, cut).join("\n");
  // A bare forward has nothing above the history, so there is nothing to fold it under.
  if (cut < 0 || !own.trim()) return { own: text.trim(), quoted: "" };
  return { own: own.trim(), quoted: lines.slice(cut).join("\n").trim() };
}

export interface Piece { text: string; href?: string }

const LINK = /\bhttps?:\/\/[^\s<>"']+|\bwww\.[^\s<>"']+|[^\s@<>(),;:"']+@[^\s@<>(),;:"']+\.[a-z]{2,}/gi;

/** Text cut into plain pieces and links. */
export function linkify(text: string): Piece[] {
  const pieces: Piece[] = [];
  let at = 0;
  for (const match of text.matchAll(LINK)) {
    let found = match[0].replace(/[.,;:!?\]}]+$/, "");
    if (found.endsWith(")") && !found.includes("(")) found = found.replace(/\)+$/, "");
    if (match.index > at) pieces.push({ text: text.slice(at, match.index) });
    const href = /^https?:/i.test(found) ? found : found.includes("@") && !/^www\./i.test(found) ? `mailto:${found}` : `https://${found}`;
    pieces.push({ text: found, href });
    at = match.index + found.length;
  }
  if (at < text.length) pieces.push({ text: text.slice(at) });
  return pieces;
}

/** Matches the evidence whatever the line breaks and spacing in the message are. */
export function evidencePattern(evidence: string): RegExp | null {
  const words = evidence.trim().split(/\s+/).filter(Boolean);
  if (!words.length || evidence.trim().length < 2) return null;
  return new RegExp(words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("[\\s\\u00a0>]+"), "i");
}

export function findEvidence(text: string, evidence: string): [start: number, end: number] | null {
  const match = evidencePattern(evidence)?.exec(text);
  return match ? [match.index, match.index + match[0].length] : null;
}

const EMAIL = /^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$/;
export const isEmail = (value: string) => EMAIL.test(value) && value.length <= 255;

/** "Layla <layla@x.com>, ops@y.com" pasted into an address field. */
export function parseAddresses(text: string): string[] {
  return text
    .split(/[,;\n\t]+/)
    .map((part) => readAddress(/<([^<>]+)>/.exec(part)?.[1] ?? part))
    .flatMap((part) => (isEmail(part) ? [part] : part.split(/\s+/)))
    .filter(Boolean);
}

/** Everyone else on a message, for replying to all. `ours` are addresses we have sent from. */
export function othersOn(message: { from_email: string; to_emails: string[]; cc_emails: string[] }, ours: Set<string>): string[] {
  const seen = new Set([...ours, message.from_email.toLowerCase()]);
  // Until we have sent something we cannot tell which "to" address is ours, so only copy the cc line.
  const pool = ours.size ? [...message.to_emails, ...message.cc_emails] : message.cc_emails;
  return pool.filter((address) => {
    const key = address.toLowerCase();
    if (seen.has(key) || !isEmail(address)) return false;
    seen.add(key);
    return true;
  });
}
