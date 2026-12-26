/** The website. What it does, what it will not do, what it costs. Every claim here is something the app does today. */
import { useEffect, useLayoutEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import type { S } from "@/api/client";
import { Logo } from "@/app/shell";
import { NAME } from "@/lib/brand";
import { plural } from "@/lib/format";
import { setSite } from "@/lib/theme";
import { Button, buttonClass, Dialog, Fold } from "@/ui";
import { freeMonths, IntervalPick, PlanCard, usePlans, type Interval } from "./plans";
import { Connects } from "./connects";
import { Telegraph } from "./crew";
import { Everything } from "./everything";
import { Game } from "./game";
import { Quay } from "./quay";
import { Scene } from "./scene";
import { Voyage } from "./voyage";

const NOTHING_FOR_SALE: S["PublicPlans"] = { currency: "USD", trial_days: 0, signup_open: false, contact_email: null, plans: [] };

export function Landing() {
  const plans = usePlans();
  useLayoutEffect(() => { setSite(true); return () => setSite(false); }, []);
  const [all, setAll] = useState(false);
  const [interval, setInterval] = useState<Interval>("month");
  useEffect(() => { document.title = `${NAME}, for freight forwarders`; return () => { document.title = NAME; }; }, []);
  // On a private install there is nothing to sell: go to the door.
  const open = plans.data && (plans.data.signup_open || plans.data.contact_email);
  if (!__WEBSITE__ && !open && (plans.isError || plans.data)) return <Navigate to="/sign-in" replace />;
  if (!__WEBSITE__ && !plans.data) return <div className="min-h-dvh" />;
  // Our own website shows without a backend too: no prices then, and no door that leads nowhere.
  const door = Boolean(plans.data);
  const p = open ? plans.data! : NOTHING_FOR_SALE;
  const mail = p.contact_email ? `mailto:${p.contact_email}` : undefined;
  const start = ({ size = "lg", className, plan = "team" }: { size?: "md" | "lg"; className?: string; plan?: string } = {}) => p.signup_open
    ? <Link to={`/sign-up?plan=${plan}&pay=${interval}`} className={buttonClass("primary", size, className)}>Try it free{size === "lg" && <ArrowRight className="size-4" aria-hidden />}</Link>
    : mail ? <a href={mail} className={buttonClass("primary", size, className)}>Write to us</a>
    : door ? <Link to="/sign-in" className={buttonClass("primary", size, className)}>Sign in</Link>
    : size === "lg" ? <a href="#help" className={buttonClass("primary", size, className)}>See how it helps</a> : null;
  const wrap = "mx-auto w-full max-w-[1180px] px-5 md:px-10";
  const months = Math.min(...p.plans.map(freeMonths));
  return (
    <div className="min-h-dvh overflow-x-clip">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-panel focus:px-3 focus:py-2">Skip to content</a>
      <header className="sticky top-0 z-40 bg-ground/95">
        <div className={`${wrap} flex h-[72px] items-center gap-2 md:gap-6`}>
          <Logo className="mr-auto" />
          <nav aria-label="Page" className="hidden gap-6 text-muted lg:flex"><a href="#voyage" className="rounded-sm hover:text-ink">One job</a><a href="#help" className="rounded-sm hover:text-ink">How it helps</a><a href="#play" className="rounded-sm hover:text-ink">Play</a><a href="#crew" className="rounded-sm hover:text-ink">Who decides</a>{p.plans.length > 0 && <a href="#pricing" className="rounded-sm hover:text-ink">Pricing</a>}</nav>
          {(p.signup_open || mail) && <Link to="/sign-in" className={buttonClass("ghost", "md")}>Sign in</Link>}
          {start({ size: "md", className: p.signup_open || mail ? "max-sm:hidden" : undefined })}
        </div>
      </header>

      <main id="main">
        <section className="overflow-x-clip">
          <div className={`${wrap} pointer-events-none relative z-10 [&_a]:pointer-events-auto pt-12 md:pt-20`}>
            <h1 className="text-[44px] leading-[1.02] md:text-[clamp(46px,5.9vw,84px)]">Your inbox does <br className="max-md:hidden" />the freight work. <span className="text-muted">You say yes.</span></h1>
            <p className="mt-6 max-w-[46ch] text-lg text-muted md:mt-8 md:text-xl md:leading-8">{NAME} reads the email, the WhatsApp messages and the Excel sheet your forwarding desk runs on, and prepares what comes next. From the first hello to the paid invoice.</p>
            <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">{start()}{p.signup_open && <p className="text-muted">{p.trial_days} days, no card</p>}</div>
          </div>
          <Scene name="port" alt="A container ship at the quay under two cranes, made of white clay" sizes="(min-width: 768px) 100vw, 800px" focus={[0.46, 0.5]} controls="bottom-2 right-5 md:bottom-[9%] md:right-10" className="scene-top h-[400px] md:-mt-[11vw] md:aspect-[2400/1240] md:h-auto" />
        </section>

        <section className={`${wrap} py-24 md:py-44`}>
          <p className="max-w-[24ch] font-head text-[34px] leading-[1.12] md:text-[clamp(42px,4.5vw,64px)] md:leading-[1.06]">A purser is the officer on a ship who looks after the papers and the money. <span className="text-muted">This one looks after yours.</span></p>
        </section>

        <section id="voyage" aria-labelledby="voyage-title" className={`${wrap} scroll-mt-20 pb-24 md:pb-40`}>
          <h2 id="voyage-title" className="max-w-[14ch] text-[34px] leading-[1.08] md:text-[60px]">One job, from hello to paid</h2>
          <p className="mb-8 mt-4 max-w-[44ch] text-lg text-muted md:mb-10">Other tools help with a piece of it. Here nothing is typed twice, because it never leaves the ship.</p>
          <Voyage />
        </section>

        <section id="help" aria-labelledby="help-title" className={`${wrap} scroll-mt-20 pb-24 md:pb-40`}>
          <h2 id="help-title" className="max-w-[14ch] text-[34px] leading-[1.08] md:text-[60px]">What is on your desk today?</h2>
          <p className="mb-10 mt-4 text-lg text-muted md:mb-14">Pick a box. The crane does the rest.</p>
          <Quay />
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

        <section id="crew" aria-labelledby="crew-title" className={`${wrap} scroll-mt-20 py-24 md:py-40`}>
          <h2 id="crew-title" className="max-w-[15ch] text-[34px] leading-[1.08] md:text-[60px]">You are the captain. How fast?</h2>
          <p className="mb-12 mt-4 max-w-[44ch] text-lg text-muted md:mb-16">Eighteen agents, one lever here, one for each in the app. Pull it.</p>
          <Telegraph />
        </section>

        <section id="connects" aria-labelledby="connects-title" className={`${wrap} scroll-mt-20 pb-24 md:pb-40`}>
          <h2 id="connects-title" className="mb-10 max-w-[12ch] md:mb-14 text-[34px] leading-[1.08] md:text-[60px]">What do you work with?</h2>
          <Connects />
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
            <Fold title="Do we have to change how we work?"><p className="max-w-[64ch] text-muted">No. You connect the mailbox you use now, your WhatsApp Business number if you have one, and bring in the Excel sheet you keep your jobs in. Customers and vendors keep writing to the same address and number, and never need an account.</p></Fold>
            <Fold title="Which mailboxes work?"><p className="max-w-[64ch] text-muted">Gmail, and any other mailbox that allows IMAP and SMTP. Not sure about yours? Try it during the trial. Nothing in your mailbox is moved or deleted.</p></Fold>
            <Fold title="Does it replace our transport system?"><p className="max-w-[64ch] text-muted">No, it works beside it. CargoWise can send shipments here and gets steps and dates back. SAP S/4HANA gets the vendor bills you approved. Any other system can use the API, and every change can be sent to it.</p></Fold>
            <Fold title="Does it do our accounting?"><p className="max-w-[64ch] text-muted">No. It makes the invoices to your customers, reminds them, and checks what vendors bill you. Your books stay where they are: they can fetch every invoice from here and report back what is paid. It does not file e-invoices with a tax authority.</p></Fold>
            <Fold title="What do we need for WhatsApp?"><p className="max-w-[64ch] text-muted">A number on WhatsApp Business, set up at Meta, who charge for some messages. They also decide the rules: you can write freely for 24 hours after somebody wrote to you, and with an approved template after that.</p></Fold>
            <Fold title="How sure is it about a scanned rate sheet?"><p className="max-w-[64ch] text-muted">As sure as it says. A clean office scan usually reads in full. On a bad one, more rows wait for you to check, and until you do they are not used for a quote or a bill.</p></Fold>
            <Fold title="Is the tracking live?"><p className="max-w-[64ch] text-muted">The shipping lines you connect are asked every few hours, and report departures, arrivals and new dates. The position on a map is worked out from those dates. It is not a satellite signal.</p></Fold>
            <Fold title="Can an agent do something expensive?"><p className="max-w-[64ch] text-muted">No agent can send a price, a rate request, an invoice or a dispute without a person. None can book or pay. In SAP a bill arrives parked unless you choose otherwise.</p></Fold>
            <Fold title="What happens to our data?"><p className="max-w-[64ch] text-muted">Every company's data is kept apart, and your mailbox password is stored encrypted. Text from your mail is sent to an AI service to be read when AI is switched on. Card details are typed on Stripe's page and never reach us.</p></Fold>
            <Fold title="How do we stop?"><p className="max-w-[64ch] text-muted">Under Settings, Plan, with one button. It runs until the end of what you paid for, and after that you can still look things up.</p></Fold>
          </div>
          <Button className="mt-8" onClick={() => setAll(true)}>The full list, for the thorough</Button>
          <Dialog open={all} onOpenChange={setAll} size="lg" title="Everything in it"><Everything /></Dialog>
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
      <footer className="border-t border-line"><div className={`${wrap} flex flex-wrap items-center gap-x-8 gap-y-3 py-8 text-sm text-muted`}><Logo className="mr-auto text-ink" />{door && <Link to="/sign-in" className="rounded-sm hover:text-ink">Sign in</Link>}{mail && <a href={mail} className="rounded-sm hover:text-ink">{p.contact_email}</a>}<Button variant="ghost" size="sm" onClick={() => window.scrollTo({ top: 0 })}>Back to top</Button></div></footer>
    </div>
  );
}
