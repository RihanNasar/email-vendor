/** The website. What it does, what it will not do, what it costs. Every claim here is something the app does today. */
import { useEffect, useLayoutEffect, useState, type ReactNode } from "react";
import { Link, Navigate } from "react-router-dom";
import { ArrowRight, Phone } from "lucide-react";
import type { S } from "@/api/client";
import { Logo } from "@/app/shell";
import { cn } from "@/lib/cn";
import { NAME } from "@/lib/brand";
import { plural } from "@/lib/format";
import { setSite } from "@/lib/theme";
import { buttonClass } from "@/ui";
import { freeMonths, IntervalPick, PlanCard, usePlans, type Interval } from "./plans";
import { Connects } from "./connects";
import { Telegraph } from "./crew";
import { Everything } from "./everything";
import { Game } from "./game";
import { Day } from "./day";
import { Ask } from "./faq";
import { Head, type Place } from "./halyard";
import { PROBLEMS, Quay, sendFor } from "./quay";
import { Scene } from "./scene";
import { Voyage } from "./voyage";

/** Each of these is counted, not claimed. */
const FACTS = [["18", "agents, and you set how far each may go"], ["5", "kinds of rate sheet: Excel, CSV, PDF, scan, photo"], ["4 hours", "between questions to the shipping line about your cargo"], ["0", "prices sent without your yes"]] as const;
const NOTHING_FOR_SALE: S["PublicPlans"] = { currency: "USD", trial_days: 0, signup_open: false, contact_email: null, contact_phone: null, plans: [] };

export function Landing() {
  const plans = usePlans();
  useLayoutEffect(() => { setSite(true); return () => setSite(false); }, []);
  const [interval, setInterval] = useState<Interval>("month");
  useEffect(() => { document.title = `${NAME}, for freight forwarders`; return () => { document.title = NAME; }; }, []);
  // On a private install there is nothing to sell: go to the door.
  const open = plans.data && (plans.data.signup_open || plans.data.contact_email || plans.data.contact_phone);
  if (!__WEBSITE__ && !open && (plans.isError || plans.data)) return <Navigate to="/sign-in" replace />;
  if (!__WEBSITE__ && !plans.data) return <div className="min-h-dvh" />;
  // Our own website shows without a backend too: no prices then, and no door that leads nowhere.
  const door = Boolean(plans.data);
  const p = open ? plans.data! : NOTHING_FOR_SALE;
  const mail = p.contact_email ? `mailto:${p.contact_email}` : undefined;
  const call = p.contact_phone ? `tel:${p.contact_phone.replace(/[^+\d]/g, "")}` : undefined;
  const start = ({ size = "lg", className, plan = "team" }: { size?: "md" | "lg"; className?: string; plan?: string } = {}) => p.signup_open
    ? <Link to={`/sign-up?plan=${plan}&pay=${interval}`} className={buttonClass("primary", size, className)}>Try it free{size === "lg" && <ArrowRight className="size-4" aria-hidden />}</Link>
    : call ? <a href="#talk" className={buttonClass("primary", size, className)}>Talk to us</a>
    : mail ? <a href={mail} className={buttonClass("primary", size, className)}>Write to us</a>
    : door ? <Link to="/sign-in" className={buttonClass("primary", size, className)}>Sign in</Link>
    : size === "lg" ? <a href="#help" className={buttonClass("primary", size, className)}>See how it helps</a> : null;
  const places: Place[] = [
    { id: "day", label: "Your day", short: "Turn the clock" }, { id: "features", label: "Features", short: "Seven areas" }, { id: "play", label: "Play", short: "Find the mistake" }, { id: "crew", label: "Who decides", short: "Pull the lever" },
    { id: "connects", label: "Connections", short: "What you use" }, ...(p.plans.length ? [{ id: "pricing", label: "Pricing", short: "Three plans" }] : []), { id: "ask", label: "Questions", short: "Pull a tag" },
  ];
  const wrap = "mx-auto w-full max-w-[1320px] px-5 md:px-10";
  const months = Math.min(...p.plans.map(freeMonths));
  return (
    <div id="top" className="min-h-dvh overflow-x-clip">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-panel focus:px-3 focus:py-2">Skip to content</a>
      <Head places={places} phone={<div className="flex flex-wrap items-center gap-3">{start()}{call && <a href={call} className="num rounded-sm px-2 py-2 text-lg">{p.contact_phone}</a>}</div>}>
        {call && <a href={call} title={p.contact_phone ?? undefined} className="ring-up num hidden h-10 items-center whitespace-nowrap rounded-full px-3 text-muted hover:text-ink sm:flex"><Phone className="size-4 shrink-0" aria-hidden /><span><span>{p.contact_phone}</span></span></a>}
        {door && <Link to="/sign-in" className={buttonClass("ghost", "md")}>Sign in</Link>}
        {(p.signup_open || call || mail) && <span data-port="talk" className="max-sm:hidden">{start({ size: "md" })}</span>}
      </Head>

      <main id="main">
        <section className="overflow-x-clip">
          <div className={`${wrap} pointer-events-none relative z-10 [&_a]:pointer-events-auto pt-12 md:pt-20`}>
            <h1 className="text-[44px] leading-[1.02] md:text-[clamp(46px,5.9vw,84px)]">Your inbox does <br className="max-md:hidden" />the freight work. <span className="text-muted">You say yes.</span></h1>
            <p className="mt-6 max-w-[46ch] text-lg text-muted md:mt-8 md:text-xl md:leading-8">{NAME} reads the email, the WhatsApp messages and the Excel sheet your forwarding desk runs on, and prepares what comes next. From the first hello to the paid invoice.</p>
            <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">{start()}{p.signup_open && <p className="text-muted">{p.trial_days} days, no card</p>}</div>
          </div>
          <Scene name="port" alt="A container ship at the quay under two cranes, made of white clay" sizes="(min-width: 768px) 100vw, 800px" focus={[0.46, 0.5]} controls="bottom-2 right-5 md:bottom-[9%] md:right-10" className="scene-top h-[400px] md:-mt-[11vw] md:aspect-[2400/1240] md:h-auto" />
        </section>

        <section aria-label="In short" className={`${wrap} relative z-10 -mt-2 md:-mt-10`}>
          <dl className="grid grid-cols-2 overflow-hidden rounded-lg bg-panel shadow-relief lg:grid-cols-4">
            {FACTS.map(([big, text], i) => <div key={big} className={cn("flex flex-col-reverse justify-end p-5 md:p-8", i % 2 && "border-l border-line", i > 1 && "max-lg:border-t", i === 2 && "lg:border-l", "border-line")}><dt className="mt-1 text-muted">{text}</dt><dd className="font-head text-[30px] leading-none md:text-[44px]">{big}</dd></div>)}
          </dl>
        </section>

        <section id="day" aria-labelledby="day-title" className={`${wrap} scroll-mt-20 py-20 md:py-32`}>
          <div className="mb-10 grid items-end gap-x-12 gap-y-5 md:mb-14 md:grid-cols-2">
            <h2 id="day-title" className="text-[34px] leading-[1.08] md:text-[60px]">Your day, with a purser on board</h2>
            <p className="max-w-[46ch] text-lg text-muted">On a ship, the purser is the officer who looks after the papers and the money. This one looks after yours. Turn the clock and watch.</p>
          </div>
          <Day />
        </section>

        <section id="voyage" aria-labelledby="voyage-title" className={`${wrap} scroll-mt-20 pb-20 md:pb-32`}>
          <h2 id="voyage-title" className="max-w-[14ch] text-[34px] leading-[1.08] md:text-[60px]">One job, from hello to paid</h2>
          <p className="mb-8 mt-4 max-w-[44ch] text-lg text-muted md:mb-10">Other tools help with a piece of it. Here nothing is typed twice, because it never leaves the ship.</p>
          <Voyage />
        </section>

        <section id="help" aria-labelledby="help-title" className={`${wrap} scroll-mt-20 pb-20 md:pb-32`}>
          <h2 id="help-title" className="max-w-[14ch] text-[34px] leading-[1.08] md:text-[60px]">What is on your desk today?</h2>
          <p className="mb-10 mt-4 text-lg text-muted md:mb-14">Pick a box. The crane does the rest.</p>
          <Quay />
        </section>

        <section id="features" aria-labelledby="features-title" className={`${wrap} scroll-mt-20 pb-20 md:pb-32`}>
          <h2 id="features-title" className="mb-10 max-w-[16ch] md:mb-14 text-[34px] leading-[1.08] md:text-[60px]">Everything on board</h2>
          <Everything />
        </section>

        <section id="play" aria-labelledby="play-title" className="scroll-mt-20 pb-6 md:pb-12">
          <div className={wrap}>
            <div className="mb-10 grid items-center gap-x-10 gap-y-4 md:mb-14 md:grid-cols-[minmax(0,1fr)_minmax(0,0.8fr)]">
              <div><h2 id="play-title" className="max-w-[12ch] text-[34px] leading-[1.08] md:text-[60px]">Find the one that is wrong</h2><p className="mt-4 max-w-[40ch] text-lg text-muted">Carrier bills have one, now and then. Be the purser for a minute.</p></div>
              <Scene name="stack" alt="A stack of white containers with a single red one coming out of it" sizes="(min-width: 768px) 45vw, 100vw" controls="bottom-0 right-0" className="scene-round aspect-[1440/1100]" />
            </div>
            <Game />
          </div>
        </section>

        <section id="crew" aria-labelledby="crew-title" className={`${wrap} scroll-mt-20 py-20 md:py-28`}>
          <h2 id="crew-title" className="max-w-[15ch] text-[34px] leading-[1.08] md:text-[60px]">You are the captain. How fast?</h2>
          <p className="mb-12 mt-4 max-w-[44ch] text-lg text-muted md:mb-16">Eighteen agents, one lever here, one for each in the app. Pull it.</p>
          <Telegraph />
        </section>

        <section id="connects" aria-labelledby="connects-title" className={`${wrap} scroll-mt-20 pb-20 md:pb-32`}>
          <h2 id="connects-title" className="mb-10 max-w-[12ch] md:mb-14 text-[34px] leading-[1.08] md:text-[60px]">What do you work with?</h2>
          <Connects />
        </section>

        {p.plans.length > 0 && <section id="pricing" className={`${wrap} scroll-mt-20 pb-20 md:pb-32`}>
          <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
            <div><h2 className="text-[34px] leading-[1.1] md:text-[52px]">Three plans, one price each</h2><p className="mt-4 max-w-[52ch] text-lg text-muted">Choose the one that fits your desk today. Change it whenever you like.</p></div>
            <div className="flex items-center gap-3"><IntervalPick value={interval} onChange={setInterval} />{months > 0 && <span className="text-sm text-muted">{plural(months, "month")} free by the year</span>}</div>
          </div>
          <div className="mt-10 grid gap-5 lg:grid-cols-3">
            {p.plans.map((x) => <PlanCard key={x.key} plan={x} interval={interval} currency={p.currency} lifted>{start({ plan: x.key, className: "w-full" })}</PlanCard>)}
          </div>
          <p className="mt-6 text-muted">{p.signup_open && `Every trial has everything in ${p.plans.find((x) => x.key === "team")?.name}. When it ends you choose, and nothing you made is lost. `}Prices without tax.{(call || mail) && <> Something else, or your own server? <a href="#talk" className="link text-ink">Talk to us</a>.</>}</p>
        </section>}

        <section id="ask" aria-labelledby="ask-title" className={`${wrap} scroll-mt-20 pb-20 md:pb-28`}>
          <h2 id="ask-title" className="text-[34px] leading-[1.08] md:text-[60px]">Before you ask</h2>
          <p className="mb-10 mt-4 text-lg text-muted md:mb-14">Pull a tag. The answer comes out of the machine.</p>
          <Ask />
        </section>

        {(call || mail) && <section id="talk" aria-labelledby="talk-title" className={`${wrap} scroll-mt-24 pb-14 md:pb-20`}>
          <div className="grid items-end gap-x-12 gap-y-8 rounded-lg bg-ink p-7 text-ground md:grid-cols-[minmax(0,1fr)_auto] md:p-12">
            <div><h2 id="talk-title" className="text-[30px] leading-[1.1] md:text-[46px]">Talk to a person</h2><p className="mt-3 max-w-[48ch] text-lg text-ground/70">Ask about prices or your own setup. Or bring last month's carrier bills, and we look at them together.</p></div>
            <div className="flex flex-col gap-3">
              {call && <a href={call} className="num flex min-h-14 items-center gap-3 whitespace-nowrap rounded-full bg-panel px-5 font-head text-lg sm:px-7 text-ink transition-colors hover:bg-sunken md:text-2xl"><Phone className="size-5" aria-hidden />{p.contact_phone}</a>}
              {mail && <a href={mail} className="link self-center">{p.contact_email}</a>}
            </div>
          </div>
        </section>}

        <section className="overflow-x-clip">
          <div className={`${wrap} pointer-events-none relative z-10 [&_a]:pointer-events-auto pt-6 md:pt-16`}>
            <h2 className="max-w-[16ch] text-[38px] leading-[1.06] md:text-[clamp(52px,5.6vw,80px)]">Start with last month's carrier bills</h2>
            <p className="mt-5 max-w-[46ch] text-lg text-muted">Add a rate sheet, a scan will do, and a few invoices. See whether they match what you agreed.</p>
            <div className="mt-8">{start()}</div>
          </div>
          <Scene name="away" alt="A loaded container ship leaving, with its wake behind it" sizes="(min-width: 768px) 100vw, 800px" focus={[0.62, 0.5]} controls="bottom-2 right-5 md:bottom-[9%] md:right-10" className="scene-top h-[320px] md:-mt-[13vw] md:aspect-[2400/1000] md:h-auto" />
        </section>
      </main>
      <footer className="border-t border-line bg-panel">
        <div className={`${wrap} grid gap-x-10 gap-y-10 py-12 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_1fr]`}>
          <div><Logo className="text-[24px]" /><p className="mt-4 max-w-[30ch] text-muted">Quotes, shipments, bills and email for freight forwarders. You say yes.</p></div>
          <Column title="Look around">{places.map((x) => <a key={x.id} href={`#${x.id}`}>{x.label}</a>)}</Column>
          <Column title="On your desk">{PROBLEMS.map((x, n) => <button key={x.box} type="button" className="text-left" onClick={() => sendFor(n)}>{x.box}</button>)}</Column>
          <Column title="Reach us">{call && <a href={call} className="num">{p.contact_phone}</a>}{mail && <a href={mail}>{p.contact_email}</a>}{door && <Link to="/sign-in">Sign in</Link>}{p.signup_open && <Link to="/sign-up">Try it free</Link>}<a href="#top">Back to top</a></Column>
        </div>
      </footer>
    </div>
  );
}

const Column = ({ title, children }: { title: string; children: ReactNode }) => (
  <div><h2 className="text-md">{title}</h2><div className="mt-3 flex flex-col items-start gap-2 text-muted [&>*]:rounded-sm hover:[&>*]:text-ink">{children}</div></div>
);
