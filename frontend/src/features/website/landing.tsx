/** The website. What it does, what it will not do, what it costs. Every claim here is something the app does today. */
import { useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import type { S } from "@/api/client";
import { Logo } from "@/app/shell";
import { NAME } from "@/lib/brand";
import { plural } from "@/lib/format";
import { Button, buttonClass, Fold } from "@/ui";
import { freeMonths, IntervalPick, PlanCard, usePlans, type Interval } from "./plans";
import { Connects } from "./connects";
import { Crew, CREW_SIZE } from "./crew";
import { Everything } from "./everything";
import { Scene } from "./scene";
import { Sheets } from "./sheets";
import { Story } from "./story";

const WORDS: Record<number, string> = { 14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen" };
const NEVER: [string, string][] = [
  ["Send a price by itself", "Quotes, rate requests and disputes always wait for a person, whatever you set."],
  ["Let AI do the sums", "AI may read an email. Rates, margins and bill checks are worked out by plain code, and show where each figure came from."],
  ["Hide what it is unsure of", "What software read and nobody confirmed is marked, with the words it came from."],
];

const NOTHING_FOR_SALE: S["PublicPlans"] = { currency: "USD", trial_days: 0, signup_open: false, contact_email: null, plans: [] };

export function Landing() {
  const plans = usePlans();
  const [interval, setInterval] = useState<Interval>("month");
  useEffect(() => { document.title = `${NAME}, for freight forwarders`; return () => { document.title = NAME; }; }, []);
  // On a private install there is nothing to sell: go to the door.
  const open = plans.data && (plans.data.signup_open || plans.data.contact_email);
  if (!__PREVIEW__ && !open && (plans.isError || plans.data)) return <Navigate to="/sign-in" replace />;
  if (!__PREVIEW__ && !plans.data) return <div className="min-h-dvh" />;
  // The preview of a branch often has no backend that knows the plans. It shows the page all the same, without prices.
  const p = open ? plans.data! : NOTHING_FOR_SALE;
  const mail = p.contact_email ? `mailto:${p.contact_email}` : undefined;
  const start = ({ size = "lg", className, plan = "team" }: { size?: "md" | "lg"; className?: string; plan?: string } = {}) => p.signup_open
    ? <Link to={`/sign-up?plan=${plan}&pay=${interval}`} className={buttonClass("primary", size, className)}>Try it free{size === "lg" && <ArrowRight className="size-4" aria-hidden />}</Link>
    : mail ? <a href={mail} className={buttonClass("primary", size, className)}>Write to us</a>
    : <Link to="/sign-in" className={buttonClass("primary", size, className)}>Sign in</Link>;
  const wrap = "mx-auto w-full max-w-[1180px] px-5 md:px-10";
  const months = Math.min(...p.plans.map(freeMonths));
  return (
    <div className="min-h-dvh overflow-x-clip">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-panel focus:px-3 focus:py-2">Skip to content</a>
      <header className="sticky top-0 z-40 bg-ground/95">
        <div className={`${wrap} flex h-[72px] items-center gap-2 md:gap-6`}>
          <Logo className="mr-auto" />
          <nav aria-label="Page" className="hidden gap-6 text-muted lg:flex"><a href="#how" className="rounded-sm hover:text-ink">How it works</a><a href="#connects" className="rounded-sm hover:text-ink">Connections</a><a href="#everything" className="rounded-sm hover:text-ink">Features</a>{p.plans.length > 0 && <a href="#pricing" className="rounded-sm hover:text-ink">Pricing</a>}</nav>
          {(p.signup_open || mail) && <Link to="/sign-in" className={buttonClass("ghost", "md")}>Sign in</Link>}
          {start({ size: "md", className: p.signup_open || mail ? "max-sm:hidden" : undefined })}
        </div>
      </header>

      <main id="main">
        <section className="overflow-x-clip">
          <div className={`${wrap} pointer-events-none relative z-10 [&_a]:pointer-events-auto pt-12 md:pt-20`}>
            <h1 className="text-[44px] leading-[1.02] md:text-[clamp(46px,5.9vw,84px)]">Your inbox does <br className="max-md:hidden" />the freight work. <span className="text-muted">You say yes.</span></h1>
            <p className="mt-6 max-w-[46ch] text-lg text-muted md:mt-8 md:text-xl md:leading-8">{NAME} reads the mail your forwarding desk gets and prepares what comes next: the quote, the shipment, the plan B, the check of the carrier's bill.</p>
            <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">{start()}{p.signup_open && <p className="text-muted">{p.trial_days} days, no card</p>}</div>
          </div>
          <Scene name="port" alt="A container ship at the quay under two cranes, made of white clay" sizes="(min-width: 768px) 100vw, 800px" focus={[0.46, 0.5]} controls="bottom-2 right-5 md:bottom-[9%] md:right-10" className="scene-top h-[400px] md:-mt-[11vw] md:aspect-[2400/1240] md:h-auto" />
        </section>

        <section className={`${wrap} py-24 md:py-40`}>
          <p className="max-w-[24ch] font-head text-[34px] leading-[1.12] md:text-[clamp(42px,4.5vw,64px)] md:leading-[1.06]">A purser is the officer on a ship who looks after the papers and the money. <span className="text-muted">This one looks after yours.</span></p>
        </section>

        <section id="how" aria-labelledby="how-title" className={`${wrap} scroll-mt-20 pb-24 md:pb-40`}>
          <h2 id="how-title" className="mb-10 max-w-[16ch] text-[34px] leading-[1.1] md:mb-16 md:text-[52px]">From the first email to the checked bill</h2>
          <Story />
        </section>

        <section className={`${wrap} grid items-center gap-x-10 gap-y-2 pb-24 md:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)] md:pb-40`}>
          <Scene name="stack" alt="A stack of white containers with a single red one coming out of it" sizes="(min-width: 768px) 60vw, 100vw" controls="bottom-0 right-0" className="scene-round -mx-5 aspect-[1440/1260] md:-ml-[8vw] md:mr-0" />
          <div>
            <h2 className="max-w-[12ch] text-[34px] leading-[1.1] md:text-[52px]">It finds the one that is wrong</h2>
            <p className="mt-5 max-w-[44ch] text-lg text-muted">Each line of a carrier's bill is held against the price you agreed. The one that is off comes forward, with the cell of the rate sheet it should have matched.</p>
          </div>
        </section>

        <section aria-labelledby="sheets-title" className={`${wrap} pb-24 md:pb-40`}>
          <h2 id="sheets-title" className="max-w-[18ch] text-[34px] leading-[1.1] md:text-[52px]">Send it whatever the carrier sent you</h2>
          <p className="mb-8 mt-4 max-w-[52ch] text-lg text-muted">Every carrier has its own idea of a rate sheet. None of them has to change it.</p>
          <Sheets />
        </section>

        <section id="crew" aria-labelledby="crew-title" className={`${wrap} scroll-mt-20 pb-24 md:pb-40`}>
          <h2 id="crew-title" className="max-w-[18ch] text-[34px] leading-[1.1] md:text-[52px]">A crew of {WORDS[CREW_SIZE] ?? CREW_SIZE}, and you are the captain</h2>
          <p className="mb-12 mt-4 max-w-[52ch] text-lg text-muted md:mb-16">Each does one job and shows why it did it. You decide how far each may go, or switch it off.</p>
          <Crew />
        </section>

        <section className="bg-ink text-ground">
          <div className={`${wrap} py-20 md:py-32`}>
            <h2 className="max-w-[14ch] text-[34px] leading-[1.1] md:text-[52px]">Three things it will never do</h2>
            <ul className="mt-10 grid gap-x-10 gap-y-8 md:mt-20 md:grid-cols-3">{NEVER.map(([title, text]) => <li key={title} className="border-t border-ground/25 pt-5"><h3 className="text-xl">{title}</h3><p className="mt-2 max-w-[44ch] text-ground/75">{text}</p></li>)}</ul>
          </div>
        </section>

        <section id="connects" aria-labelledby="connects-title" className={`${wrap} scroll-mt-20 py-24 md:py-36`}>
          <h2 id="connects-title" className="max-w-[16ch] text-[34px] leading-[1.1] md:text-[52px]">It talks to what you already have</h2>
          <p className="mt-4 max-w-[52ch] text-lg text-muted">Built in, set up under Settings with your own keys. Nothing else to buy or run in between.</p>
          <div className="mt-12 md:mt-16"><Connects /></div>
          <p className="mt-8 text-sm text-muted">Names belong to their owners, who are not partners of ours. The CargoWise and SAP connections are new: try them against your test system first.</p>
        </section>

        <section id="everything" aria-labelledby="everything-title" className={`${wrap} scroll-mt-20 pb-12 md:pb-24`}>
          <h2 id="everything-title" className="mb-10 max-w-[14ch] md:mb-16 text-[34px] leading-[1.1] md:text-[52px]">Everything in it</h2>
          <Everything />
        </section>

        {p.plans.length > 0 && <section id="pricing" className={`${wrap} scroll-mt-20 pb-24 md:pb-36`}>
          <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
            <div><h2 className="text-[34px] leading-[1.1] md:text-[52px]">One price for the company</h2><p className="mt-4 max-w-[52ch] text-lg text-muted">Not per person. Colleagues who only look are free.</p></div>
            <div className="flex items-center gap-3"><IntervalPick value={interval} onChange={setInterval} />{months > 0 && <span className="text-sm text-muted">{plural(months, "month")} free by the year</span>}</div>
          </div>
          <div className="mt-10 grid gap-5 md:grid-cols-2">
            {p.plans.map((x) => <PlanCard key={x.key} plan={x} interval={interval} currency={p.currency} lifted={x.key === "team"}>{start({ plan: x.key, className: "w-full" })}</PlanCard>)}
          </div>
          <p className="mt-6 text-muted">{p.signup_open && `Every trial has everything in ${p.plans.at(-1)?.name}. When it ends you choose, and nothing you made is lost. `}Prices without tax.{mail && <> More people, or your own server? <a href={mail} className="link text-ink">Write to us</a>.</>}</p>
        </section>}

        <section className={`${wrap} pb-24 md:pb-36`} aria-label="Questions">
          <h2 className="mb-6 text-[28px] md:text-[34px]">Before you ask</h2>
          <div className="border-t border-line">
            <Fold title="Do we have to change how we work?"><p className="max-w-[64ch] text-muted">No. You connect the mailbox you use now. Customers and vendors keep writing to the same address and never need an account.</p></Fold>
            <Fold title="Which mailboxes work?"><p className="max-w-[64ch] text-muted">Any that allow IMAP and SMTP with a password or app password, such as Gmail. Signing in with Microsoft 365 is not there yet.</p></Fold>
            <Fold title="Does it replace our transport system?"><p className="max-w-[64ch] text-muted">No, it works beside it. CargoWise can send shipments here and gets steps and dates back. SAP S/4HANA gets the vendor bills you approved. Any other system can use the API, and every change can be sent to it.</p></Fold>
            <Fold title="How sure is it about a scanned rate sheet?"><p className="max-w-[64ch] text-muted">As sure as it says. A clean office scan usually reads in full. On a bad one, more rows wait for you to check, and until you do they are not used for a quote or a bill.</p></Fold>
            <Fold title="Is the tracking live?"><p className="max-w-[64ch] text-muted">The shipping lines you connect are asked every few hours, and report departures, arrivals and new dates. The position on a map is worked out from those dates. It is not a satellite signal.</p></Fold>
            <Fold title="Can an agent do something expensive?"><p className="max-w-[64ch] text-muted">No agent can send a price, a rate request or a dispute without a person. None can book or pay. In SAP a bill arrives parked unless you choose otherwise.</p></Fold>
            <Fold title="What happens to our data?"><p className="max-w-[64ch] text-muted">Every company's data is kept apart, and your mailbox password is stored encrypted. Text from your mail is sent to an AI service to be read when AI is switched on. Card details are typed on Stripe's page and never reach us.</p></Fold>
            <Fold title="How do we stop?"><p className="max-w-[64ch] text-muted">Under Settings, Plan, with one button. It runs until the end of what you paid for, and after that you can still look things up.</p></Fold>
          </div>
        </section>

        <section className="overflow-x-clip">
          <div className={`${wrap} pointer-events-none relative z-10 [&_a]:pointer-events-auto pt-6 md:pt-16`}>
            <h2 className="max-w-[16ch] text-[38px] leading-[1.06] md:text-[clamp(52px,5.6vw,80px)]">Start with last month's carrier bills</h2>
            <p className="mt-5 max-w-[46ch] text-lg text-muted">Add a rate sheet, a scan will do, and a few invoices. See whether they match what you agreed.</p>
            <div className="mt-8">{start()}</div>
          </div>
          <Scene name="away" alt="A loaded container ship leaving, with its wake behind it" sizes="(min-width: 768px) 100vw, 800px" focus={[0.62, 0.5]} controls="bottom-2 right-5 md:bottom-[9%] md:right-10" className="scene-top h-[320px] md:-mt-[13vw] md:aspect-[2400/1000] md:h-auto" />
        </section>
      </main>
      <footer className="border-t border-line"><div className={`${wrap} flex flex-wrap items-center gap-x-8 gap-y-3 py-8 text-sm text-muted`}><Logo className="mr-auto text-ink" /><Link to="/sign-in" className="rounded-sm hover:text-ink">Sign in</Link>{mail && <a href={mail} className="rounded-sm hover:text-ink">{p.contact_email}</a>}<Button variant="ghost" size="sm" onClick={() => window.scrollTo({ top: 0 })}>Back to top</Button></div></footer>
    </div>
  );
}
