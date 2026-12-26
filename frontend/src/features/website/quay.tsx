/** "What is on your desk today?" Twelve boxes with a problem on each. The crane fetches the one you pick, and it opens. */
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { cn } from "@/lib/cn";
import { DeskBank, DeskBill, DeskDemurrage, DeskMail, DeskQuote, DeskTruck, DeskWhere } from "./desk";
import { DeskChat, DeskInvoice, DeskPaid, DeskSheet } from "./desk-more";
import { Sheets } from "./sheets";

interface Problem { box: string; answer: string; text: string; view: ReactNode }
export const PROBLEMS: Problem[] = [
  { box: "Quotes go out too late", answer: "The quote is ready when you sit down", text: "Your contract rates and every vendor's answer, side by side. Pick one and see the reply.", view: <DeskQuote /> },
  { box: "It's all buried in email", answer: "The mail fills in the form", text: "Touch a field to see which words it came from.", view: <DeskMail /> },
  { box: "The rest is on WhatsApp", answer: "One inbox, whatever they use", text: "Chats, voice notes and photos land next to your email. Let them type and see what is read.", view: <DeskChat /> },
  { box: "Our jobs live in Excel", answer: "Keep the sheet. It keeps up.", text: "Read as it is, whatever the columns are called. And only what somebody changed counts.", view: <DeskSheet /> },
  { box: "The rate sheet is a bad scan", answer: "Send it as it is", text: "Whatever the carrier has sent you. Try the bad one.", view: <Sheets /> },
  { box: "\"Where is my shipment?\"", answer: "They hear it before they ask", text: "Push the ship along, and watch what your customer gets.", view: <DeskWhere /> },
  { box: "The truck broke down", answer: "There is a plan B before the coffee is cold", text: "Choose who to ask. Nothing leaves before you approve it.", view: <DeskTruck /> },
  { box: "\"We changed our bank\"", answer: "It reads the address twice", text: "One of these two is not your carrier. Which one?", view: <DeskBank /> },
  { box: "Demurrage, again", answer: "You see the bill before it exists", text: "Let the days go by and see when it speaks up.", view: <DeskDemurrage /> },
  { box: "The carrier billed too much", answer: "Every line is held against your contract", text: "And the question to the carrier is already written.", view: <DeskBill /> },
  { box: "Did we ever invoice that?", answer: "The invoice is ready on delivery day", text: "From the price they accepted, plus what vendors charged on top. That part is what everybody forgets.", view: <DeskInvoice /> },
  { box: "They still have not paid", answer: "The reminder writes itself", text: "Let the days go by.", view: <DeskPaid /> },
];
const HANG = 40, wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Lets a link elsewhere on the page send for a box. */
export const sendFor = (i: number) => { document.getElementById("help")?.scrollIntoView(); window.dispatchEvent(new CustomEvent("purser-box", { detail: i })); };

export function Quay() {
  const yard = useRef<HTMLDivElement>(null), boxes = useRef<(HTMLButtonElement | null)[]>([]), run = useRef(0), begun = useRef(false);
  const [trolley, setTrolley] = useState(0.5), [cable, setCable] = useState(HANG), [lifted, setLifted] = useState<{ i: number; up: number } | null>(null), [open, setOpen] = useState<number | null>(null), [aim, setAim] = useState<number | null>(null);

  const fetch = useCallback(async (i: number, asked = false) => {
    const box = boxes.current[i], area = yard.current; if (!box || !area) return;
    begun.current = true;
    const mine = ++run.current, still = window.matchMedia("(prefers-reduced-motion: reduce)").matches, pace = still ? 0 : 1;
    const x = (box.offsetLeft + box.offsetWidth / 2) / area.offsetWidth, y = box.offsetTop;
    setAim(i); setLifted(null); setCable(HANG); await wait(320 * pace); if (mine !== run.current) return;
    setTrolley(x); await wait(520 * pace); if (mine !== run.current) return;
    setCable(y); await wait(480 * pace); if (mine !== run.current) return;
    setCable(HANG); setLifted({ i, up: y - HANG }); await wait(260 * pace); if (mine !== run.current) return;
    setOpen(i);
    // On a phone what was in the box lies below the fold.
    const inside = document.getElementById("opened");
    if (asked && inside && inside.getBoundingClientRect().top > window.innerHeight * 0.62) window.scrollTo({ top: window.scrollY + inside.getBoundingClientRect().top - 90, behavior: still ? "auto" : "smooth" });
  }, []);
  // The first one is fetched by itself, so nobody has to guess that this is a crane.
  useEffect(() => {
    const el = yard.current, runs = run; if (!el) return;
    const seen = new IntersectionObserver((all) => { if (all.some((e) => e.isIntersecting)) { seen.disconnect(); if (!begun.current) void fetch(0); } }, { threshold: 0.2 });
    seen.observe(el); return () => { seen.disconnect(); runs.current++; };
  }, [fetch]);
  useEffect(() => { const on = (e: Event) => void fetch((e as CustomEvent<number>).detail); window.addEventListener("purser-box", on); return () => window.removeEventListener("purser-box", on); }, [fetch]);
  // A lifted box follows when the window changes its size.
  useEffect(() => { const back = () => { if (lifted) { const b = boxes.current[lifted.i], a = yard.current; if (b && a) { setTrolley((b.offsetLeft + b.offsetWidth / 2) / a.offsetWidth); setLifted({ i: lifted.i, up: b.offsetTop - HANG }); } } }; window.addEventListener("resize", back); return () => window.removeEventListener("resize", back); }, [lifted]);

  const now = open == null ? null : PROBLEMS[open];
  return (
    <div>
      <div className="relative select-none">
        <div aria-hidden className="absolute inset-x-0 top-0 h-3 rounded-full bg-panel shadow-relief" />
        <div ref={yard} className="relative grid grid-cols-2 gap-x-2 gap-y-2 pt-[150px] md:grid-cols-4 md:gap-x-3">
          <div aria-hidden className="pointer-events-none absolute top-0 z-20 -translate-x-1/2 transition-[left] duration-500 ease-in-out" style={{ left: `${trolley * 100}%` }}>
            <div className="mx-auto h-5 w-14 rounded-md bg-ink" />
            <div className="mx-auto flex w-16 justify-between transition-[height] duration-[450ms] ease-in-out" style={{ height: cable - 26 }}><i className="w-px bg-ink/50" /><i className="w-px bg-ink/50" /></div>
            <div className="h-1.5 w-28 rounded-sm bg-ink md:w-36" />
          </div>
          {PROBLEMS.map((p, i) => {
            const up = lifted?.i === i ? lifted.up : 0;
            return (
              <button key={p.box} ref={(el) => { boxes.current[i] = el; }} type="button" aria-pressed={open === i} aria-controls="opened" onClick={() => void fetch(i, true)}
                className={cn("clay-box group relative h-[92px] rounded-[3px] px-4 text-left transition-[transform,box-shadow] duration-[450ms] ease-in-out md:h-[104px] md:px-5", up ? "z-10" : "hover:-translate-y-1", aim === i && "clay-box-on")}
                style={up ? { transform: `translateY(${-up}px)` } : undefined}>
                <span className="relative block max-w-[16ch] font-head text-[15px] leading-[1.2] md:text-lg md:leading-[1.2]">{p.box}</span>
              </button>
            );
          })}
        </div>
        <div aria-hidden className="mt-1 h-px bg-line" />
      </div>
      <div id="opened" aria-live="polite" className="min-h-[560px] pt-12 md:min-h-[520px] md:pt-16">
        {now && (
          <div key={now.box} className="unbox grid gap-x-16 gap-y-8 lg:grid-cols-[minmax(0,0.62fr)_minmax(0,1fr)]">
            <div><h3 className="max-w-[16ch] text-[28px] leading-[1.12] md:text-[38px]">{now.answer}</h3><p className="mt-4 max-w-[36ch] text-lg text-muted">{now.text}</p></div>
            <div className="min-w-0">{now.view}</div>
          </div>
        )}
      </div>
      <p className="mt-4 text-sm text-muted">Examples. The companies, addresses and prices are made up.</p>
    </div>
  );
}
