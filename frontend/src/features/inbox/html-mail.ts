/**
 * Mail HTML is written by strangers. It is cleaned here, then shown in a frame that cannot run scripts,
 * submit forms, move the page, or load anything the policy below does not name.
 */
import DOMPurify from "dompurify";
import { API_BASE, fileUrl, type S } from "@/api/client";
import { evidencePattern } from "./text";

export interface PreparedMail { srcDoc: string; blockedImages: number }

const QUOTES = [".gmail_quote", "blockquote[type=cite]", "#divRplyFwdMsg", "#appendonsend", ".yahoo_quoted", ".moz-cite-prefix"];
const SAFE_LINK = /^(https?:|mailto:|tel:)/i;
const REMOTE_URL = /url\(\s*(['"]?)\s*(?:https?:)?\/\//i;

const BLANK = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";

const STYLE = `
  html{background:#fff;color-scheme:light}
  html,body{height:auto!important;min-height:0!important;margin:0!important;padding:0!important}
  html{overflow:auto hidden!important}
  body{overflow:visible!important}
  body{font:14px/1.55 "IBM Plex Sans Variable",system-ui,sans-serif;color:#13211f;overflow-wrap:break-word}
  #mail{display:flow-root;padding:12px 14px}
  img{max-width:100%}
  img:not(.fp-off){height:auto}
  img.fp-off{background:#edf1ef}
  a{color:#0b5f59}
  pre{white-space:pre-wrap}
  details.fp-quoted{margin-top:12px}
  details.fp-quoted>summary{display:inline-block;cursor:pointer;color:#526262;font-size:13px;padding:4px 8px;border:1px solid #d6ddda;border-radius:3px;list-style:none}
  details.fp-quoted[open]>summary{margin-bottom:10px}
  mark.fp{background:#ffe58a;color:inherit;outline:2px solid #ffe58a}
`;

const tiny = (img: Element) => ["width", "height"].some((a) => { const n = parseInt(img.getAttribute(a) ?? "", 10); return n >= 0 && n <= 2; });

function foldHistory(doc: Document) {
  const start = QUOTES.map((q) => doc.body.querySelector(q)).find(Boolean);
  if (!start) return;
  // Only fold when something the sender typed stays visible above it.
  const before = doc.createRange();
  before.setStart(doc.body, 0);
  before.setEndBefore(start);
  if (!before.toString().trim()) return;
  const details = doc.createElement("details");
  details.className = "fp-quoted";
  const summary = doc.createElement("summary");
  summary.textContent = "Earlier messages";
  const siblings: Node[] = [];
  for (let n: Node | null = start; n; n = n.nextSibling) siblings.push(n);
  start.before(details);
  details.append(summary, ...siblings);
}

export function prepareMail(html: string, files: S["FileOut"][], showRemote: boolean): PreparedMail {
  const clean = DOMPurify.sanitize(html, {
    USE_PROFILES: { html: true },
    FORCE_BODY: true, // keeps a leading <style>
    FORBID_TAGS: ["form", "input", "button", "select", "textarea", "dialog", "video", "audio", "source", "track", "link", "meta", "base"],
    FORBID_ATTR: ["srcset", "autofocus"],
  });
  const doc = new DOMParser().parseFromString(clean, "text/html");
  const byCid = new Map(files.filter((f) => f.content_id).map((f) => [f.content_id!.replace(/^<|>$/g, "").toLowerCase(), f]));
  let blockedImages = 0;

  for (const img of doc.querySelectorAll("img")) {
    const src = (img.getAttribute("src") ?? "").trim();
    if (/^cid:/i.test(src)) {
      let cid = src.slice(4);
      try { cid = decodeURIComponent(cid); } catch { /* keep it as written */ }
      const file = byCid.get(cid.toLowerCase());
      const url = file && fileUrl(file);
      if (url) img.setAttribute("src", new URL(url, location.origin).href);
      else img.remove();
    } else if (/^data:image\//i.test(src)) continue;
    else if (/^(https?:)?\/\//i.test(src)) {
      if (tiny(img)) img.remove(); // read trackers are never worth loading
      else if (!showRemote) {
        blockedImages++;
        img.setAttribute("src", BLANK); // keeps its size, so the layout holds until images are shown
        img.classList.add("fp-off");
      } else img.setAttribute("referrerpolicy", "no-referrer");
    } else img.remove();
  }
  if (!showRemote) {
    for (const el of doc.querySelectorAll("[background]")) { blockedImages++; el.removeAttribute("background"); }
    for (const el of doc.querySelectorAll("[style]")) if (REMOTE_URL.test(el.getAttribute("style") ?? "")) blockedImages++;
  }
  for (const a of doc.querySelectorAll("a, area")) {
    const href = (a.getAttribute("href") ?? "").trim();
    if (!SAFE_LINK.test(href)) { a.removeAttribute("href"); continue; }
    a.setAttribute("target", "_blank");
    a.setAttribute("rel", "noopener noreferrer nofollow");
    a.setAttribute("title", href); // where it really goes, whatever the link text says
  }
  foldHistory(doc);

  const files_ = new URL(API_BASE || "/", location.origin).origin;
  const images = showRemote ? `data: ${files_} https: http:` : `data: ${files_}`;
  const policy = `default-src 'none'; img-src ${images}; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'`;
  return {
    blockedImages,
    srcDoc: `<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${policy}"><meta name="referrer" content="no-referrer"><style>${STYLE}</style></head><body><div id="mail">${doc.body.innerHTML}</div></body></html>`,
  };
}

/** Text of an HTML mail, for deciding which message some evidence came from. */
export const htmlText = (html: string) =>
  new DOMParser().parseFromString(DOMPurify.sanitize(html, { FORBID_TAGS: ["style"] }), "text/html").body.textContent ?? "";

/** Marks the evidence inside the frame, even when it runs across several elements. Returns the first mark. */
export function markEvidence(doc: Document, evidence: string | null): HTMLElement | null {
  for (const old of doc.querySelectorAll("mark.fp")) { const parent = old.parentNode; old.replaceWith(...old.childNodes); parent?.normalize(); }
  const root = doc.getElementById("mail");
  const pattern = evidence ? evidencePattern(evidence) : null;
  if (!root || !pattern) return null;

  const nodes: { node: Text; from: number }[] = [];
  let text = "";
  const walker = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode as Text;
    if (node.parentElement?.closest("style")) continue;
    nodes.push({ node, from: text.length });
    text += node.data + " "; // table cells sit next to each other without a space
  }
  const match = pattern.exec(text);
  if (!match) return null;
  const end = match.index + match[0].length;
  let first: HTMLElement | null = null;
  for (const { node, from } of nodes) {
    const a = Math.max(match.index - from, 0);
    const b = Math.min(end - from, node.data.length);
    if (a >= b) continue;
    const range = doc.createRange();
    range.setStart(node, a);
    range.setEnd(node, b);
    const mark = doc.createElement("mark");
    mark.className = "fp";
    range.surroundContents(mark);
    first ??= mark;
  }
  const folded = first?.closest("details");
  if (folded) folded.open = true;
  return first;
}
