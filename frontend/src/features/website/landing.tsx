/** The website. What it does, what it will not do, what it costs. Every claim here is something the app does today. */
import { useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { Logo } from "@/app/shell";
import { NAME } from "@/lib/brand";
import { plural } from "@/lib/format";
import { Button, buttonClass, Fold } from "@/ui";
import { freeMonths, IntervalPick, PlanCard, usePlans, type Interval } from "./plans";
import { Scene } from "./scene";
import { Story } from "./story";

const INSIDE: [string, string][] = [
  ["An inbox that knows freight", "Mail is sorted by what it is about, with a deadline for each reply and a warning when a message looks like payment fraud, such as a carrier's address with one letter changed."],
  ["Contract rates from the carrier's own file", "Upload the Excel or CSV as it is. Merged cells, box sizes across, weight breaks: it is read by rules, and whatever was not understood is listed. You approve a sheet before it counts."],
  ["Vendors who answer without an account", "Each one gets a private link to send a price, follow their jobs and send an invoice. Those who only write email are read too."],
  ["Cut-offs that do not slip", "Shipping instructions, verified weight and the gate-in date are read from the booking email and show up before they pass."],
  ["Demurrage you see coming", "A clock counts the free days on every container and warns you before the charges start."],
  ["Customers who stop asking where it is", "They hear when cargo leaves, arrives or is delayed, and have a page to follow it. Positions there are worked out from dates, not tracked live."],
  ["Reports in plain numbers", "How fast you quote, how much you win and why you lose, and which vendors answer, deliver and bill correctly."],
];
const NEVER: [string, string][] = [
  ["Send a price by itself", "Quotes, rate requests and disputes always wait for a person, whatever you set."],
  ["Let AI do the sums", "AI may read an email. Rates, margins and bill checks are worked out by plain code, and show where each figure came from."],
  ["Hide what it is unsure of", "What software read and nobody confirmed is marked, with the words it came from."],
];

export function Landing() {
  const plans = usePlans();
  const [interval, setInterval] = useState<Interval>("month");
  useEffect(() => { document.title = `${NAME}, for freight forwarders`; return () => { document.title = NAME; }; }, []);
  // On a private install there is nothing to sell: go to the door.
  if (plans.isError || (plans.data && !plans.data.signup_open && !plans.data.contact_email)) return <Navigate to="/sign-in" replace />;
  if (!plans.data) return <div className="min-h-dvh" />;
  const p = plans.data;
  const mail = p.contact_email ? `mailto:${p.contact_email}` : undefined;
  const start = ({ size = "lg", className, plan = "team" }: { size?: "md" | "lg"; className?: string; plan?: string } = {}) => p.signup_open
    ? <Link to={`/sign-up?plan=${plan}&pay=${interval}`} className={buttonClass("primary", size, className)}>Try it free{size === "lg" && <ArrowRight className="size-4" aria-hidden />}</Link>
    : <a href={mail} className={buttonClass("primary", size, className)}>Write to us</a>;
  const wrap = "mx-auto w-full max-w-[1180px] px-5 md:px-10";
  const months = Math.min(...p.plans.map(freeMonths));
  return (
    <div className="min-h-dvh overflow-x-clip">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-panel focus:px-3 focus:py-2">Skip to content</a>
      <header className="sticky top-0 z-40 bg-ground/95">
        <div className={`${wrap} flex h-[72px] items-center gap-2 md:gap-6`}>
          <Logo className="mr-auto" />
          <nav aria-label="Page" className="hidden gap-6 text-muted md:flex"><a href="#how" className="rounded-sm hover:text-ink">How it works</a><a href="#pricing" className="rounded-sm hover:text-ink">Pricing</a></nav>
          <Link to="/sign-in" className={buttonClass("ghost", "md")}>Sign in</Link>
          {start({ size: "md", className: "max-sm:hidden" })}
        </div>
      </header>

      <main id="main">
        <section className="overflow-x-clip">
          <div className={`${wrap} pointer-events-none relative z-10 [&_a]:pointer-events-auto pt-12 md:pt-20`}>
            <h1 className="text-[44px] leading-[1.02] md:text-[clamp(46px,5.9vw,84px)]">Your inbox does <br className="max-md:hidden" />the freight work. <span className="text-muted">You say yes.</span></h1>
            <p className="mt-6 max-w-[46ch] text-lg text-muted md:mt-8 md:text-xl md:leading-8">{NAME} reads the mail your forwarding desk gets and prepares what comes next: the quote, the shipment, the check of the carrier's bill.</p>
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

        <section className="bg-ink text-ground">
          <div className={`${wrap} py-20 md:py-32`}>
            <h2 className="max-w-[14ch] text-[34px] leading-[1.1] md:text-[52px]">Three things it will never do</h2>
            <ul className="mt-10 grid gap-x-10 gap-y-8 md:mt-20 md:grid-cols-3">{NEVER.map(([title, text]) => <li key={title} className="border-t border-ground/25 pt-5"><h3 className="text-xl">{title}</h3><p className="mt-2 max-w-[44ch] text-ground/75">{text}</p></li>)}</ul>
          </div>
        </section>

        <section className={`${wrap} grid gap-x-16 gap-y-8 py-24 md:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] md:py-36`}>
          <h2 className="max-w-[12ch] text-[34px] leading-[1.1] md:text-[52px]">What is inside</h2>
          <div className="border-t border-line">{INSIDE.map(([title, text]) => <Fold key={title} title={title}><p className="max-w-[60ch] text-muted">{text}</p></Fold>)}</div>
        </section>

        <section id="pricing" className={`${wrap} scroll-mt-20 pb-24 md:pb-36`}>
          <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-5">
            <div><h2 className="text-[34px] leading-[1.1] md:text-[52px]">One price for the company</h2><p className="mt-4 max-w-[52ch] text-lg text-muted">Not per person. Colleagues who only look are free.</p></div>
            <div className="flex items-center gap-3"><IntervalPick value={interval} onChange={setInterval} />{months > 0 && <span className="text-sm text-muted">{plural(months, "month")} free by the year</span>}</div>
          </div>
          <div className="mt-10 grid gap-5 md:grid-cols-2">
            {p.plans.map((x) => <PlanCard key={x.key} plan={x} interval={interval} currency={p.currency} lifted={x.key === "team"}>{start({ plan: x.key, className: "w-full" })}</PlanCard>)}
          </div>
          <p className="mt-6 text-muted">{p.signup_open && `Every trial has everything in ${p.plans.at(-1)?.name}. When it ends you choose, and nothing you made is lost. `}Prices without tax.{mail && <> More people, or your own server? <a href={mail} className="link text-ink">Write to us</a>.</>}</p>
        </section>

        <section className={`${wrap} pb-24 md:pb-36`} aria-label="Questions">
          <h2 className="mb-6 text-[28px] md:text-[34px]">Before you ask</h2>
          <div className="border-t border-line">
            <Fold title="Do we have to change how we work?"><p className="max-w-[64ch] text-muted">No. You connect the mailbox you use now. Customers and vendors keep writing to the same address and never need an account.</p></Fold>
            <Fold title="Which mailboxes work?"><p className="max-w-[64ch] text-muted">Any that allow IMAP and SMTP with a password or app password, such as Gmail. Signing in with Microsoft 365 is not there yet.</p></Fold>
            <Fold title="Does it replace our transport system?"><p className="max-w-[64ch] text-muted">No, and it does not write into other systems by itself yet. You can copy all details of a shipment in one go and paste them where you need them.</p></Fold>
            <Fold title="What happens to our data?"><p className="max-w-[64ch] text-muted">Every company's data is kept apart, and your mailbox password is stored encrypted. Text from your mail is sent to an AI service to be read when AI is switched on. Card details are typed on Stripe's page and never reach us.</p></Fold>
            <Fold title="How do we stop?"><p className="max-w-[64ch] text-muted">Under Settings, Plan, with one button. It runs until the end of what you paid for, and after that you can still look things up.</p></Fold>
          </div>
        </section>

        <section className="overflow-x-clip">
          <div className={`${wrap} pointer-events-none relative z-10 [&_a]:pointer-events-auto pt-6 md:pt-16`}>
            <h2 className="max-w-[16ch] text-[38px] leading-[1.06] md:text-[clamp(52px,5.6vw,80px)]">Start with last month's carrier bills</h2>
            <p className="mt-5 max-w-[46ch] text-lg text-muted">Add a rate sheet and a few invoices, and see whether they match what you agreed.</p>
            <div className="mt-8">{start()}</div>
          </div>
          <Scene name="away" alt="A loaded container ship leaving, with its wake behind it" sizes="(min-width: 768px) 100vw, 800px" focus={[0.62, 0.5]} controls="bottom-2 right-5 md:bottom-[9%] md:right-10" className="scene-top h-[320px] md:-mt-[13vw] md:aspect-[2400/1000] md:h-auto" />
        </section>
      </main>
      <footer className="border-t border-line"><div className={`${wrap} flex flex-wrap items-center gap-x-8 gap-y-3 py-8 text-sm text-muted`}><Logo className="mr-auto text-ink" /><Link to="/sign-in" className="rounded-sm hover:text-ink">Sign in</Link>{mail && <a href={mail} className="rounded-sm hover:text-ink">{p.contact_email}</a>}<Button variant="ghost" size="sm" onClick={() => window.scrollTo({ top: 0 })}>Back to top</Button></div></footer>
    </div>
  );
}
