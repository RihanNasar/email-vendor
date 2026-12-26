import { Link } from "react-router-dom";
import { ArrowRight, Check } from "lucide-react";
import type { S } from "@/api/client";
import { usePartners } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { buttonClass } from "@/ui";

interface Step { key: string; title: string; text: string; done: boolean; action: string; to: string; blocked?: string }

export function useSetup(me: S["MeOut"]): { steps: Step[]; ready: boolean } {
  const vendors = usePartners({ limit: 1 });
  const owner = me.permissions.includes("manage");
  const ownerOnly = owner ? undefined : "An owner or admin does this one.";
  const { company } = me;
  const steps: Step[] = [
    {
      key: "try", title: "Try it with a real request", done: me.has_data && !vendors.data?.total,
      text: "Paste a WhatsApp message, call notes or an email. It is read into a quote you can check.", action: "Paste a request", to: "/quotes?new=1",
    },
    {
      key: "mailbox", title: "Connect the mailbox", done: me.mailbox_connected, blocked: ownerOnly,
      text: "Requests, rates and documents sort themselves from the mail you already get. Nothing is sent without your say.", action: "Connect mailbox", to: "/settings/mailbox",
    },
    {
      key: "sheet", title: "Bring in the jobs you have now", done: me.has_shipments, blocked: me.permissions.includes("shipments") ? undefined : "Someone from operations does this one.",
      text: "Choose the Excel sheet you keep them in, as it is. You see what is read before anything is saved.", action: "Read the job sheet", to: "/shipments?sheet=1",
    },
    {
      key: "vendors", title: "Add your vendors", done: (vendors.data?.total ?? 0) > 0,
      text: "Carriers, truckers, brokers, suppliers. Import them from a CSV file or type in the first few.", action: "Add vendors", to: "/vendors",
    },
    {
      key: "company", title: "Check company details and exchange rates", done: Boolean(company.signature_name && company.exchange_rates_checked_on), blocked: ownerOnly,
      text: `Your name goes on every quote, and rates in other currencies are compared in ${company.base_currency}.`, action: "Open company settings", to: "/settings/company",
    },
  ];
  return { steps, ready: !vendors.isPending };
}

export function SetupSteps({ steps }: { steps: Step[] }) {
  const next = steps.find((s) => !s.done && !s.blocked);
  return (
    <ol className="divide-y divide-line sheet">
      {steps.map((step) => (
        <li key={step.key} className="flex flex-wrap items-start gap-x-4 gap-y-3 py-4 sm:flex-nowrap sm:items-center ">
          <span aria-hidden className={cn("mt-0.5 grid size-7 shrink-0 place-items-center rounded-sm border-2 sm:mt-0", step.done ? "border-clear bg-clear-soft text-clear" : step === next ? "border-action" : "border-edge/50")}>
            {step.done && <Check className="size-[18px]" strokeWidth={3} />}
          </span>
          <div className="min-w-0 flex-1 basis-56">
            <p className={cn("text-md font-medium", step.done && "text-muted")}>{step.title}{step.done && <span className="sr-only"> (done)</span>}</p>
            <p className="text-muted">{step.done ? "Done" : (step.blocked ?? step.text)}</p>
          </div>
          {!step.done && !step.blocked && (
            <Link to={step.to} className={buttonClass(step === next ? "primary" : "secondary", "md", "max-md:h-11 max-sm:ml-11")}>{step.action}{step === next && <ArrowRight className="size-4" aria-hidden />}</Link>
          )}
        </li>
      ))}
    </ol>
  );
}
