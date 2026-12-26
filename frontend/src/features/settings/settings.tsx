import type { ReactNode } from "react";
import { Link, Navigate, NavLink, useParams } from "react-router-dom";
import { Building2, Cable, ChevronLeft, ChevronRight, CreditCard, Mail, Tags, TextQuote, UserRound, Users, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/cn";
import { PageHeader } from "@/ui";
import { AccountSettings } from "./account";
import { BillingSettings } from "./billing";
import { CompanySettings } from "./company";
import { ConnectionSettings } from "./connections";
import { LabelSettings } from "./labels";
import { MailboxSettings } from "./mailbox";
import { TeamSettings } from "./team";
import { TemplateSettings } from "./templates";

const SECTIONS: { id: string; label: string; about: string; icon: LucideIcon; page: ReactNode }[] = [
  { id: "company", label: "Company", about: "Signature, markup, response times, exchange rates", icon: Building2, page: <CompanySettings /> },
  { id: "mailbox", label: "Mailbox", about: "The address mail comes in to and goes out from", icon: Mail, page: <MailboxSettings /> },
  { id: "connections", label: "Connections", about: "Shipping lines, your TMS or ERP, Slack and WhatsApp", icon: Cable, page: <ConnectionSettings /> },
  { id: "team", label: "Team", about: "Who can sign in and what they can do", icon: Users, page: <TeamSettings /> },
  { id: "billing", label: "Plan", about: "What you use, what it costs, invoices", icon: CreditCard, page: <BillingSettings /> },
  { id: "labels", label: "Labels", about: "How conversations are sorted", icon: Tags, page: <LabelSettings /> },
  { id: "templates", label: "Reply templates", about: "Text you send again and again", icon: TextQuote, page: <TemplateSettings /> },
  { id: "account", label: "My account", about: "Password, appearance, shortcuts", icon: UserRound, page: <AccountSettings /> },
];

export function SettingsPage() {
  const { section } = useParams();
  // A phone starts at the list; wider screens show the list and the first section together.
  const current = SECTIONS.find((s) => s.id === (section ?? "company"));
  if (!current) return <Navigate to="/settings" replace />;
  return (
    <>
      <PageHeader title={<><span className={cn(section && "hidden md:inline")}>Settings</span>{section && <Link to="/settings" className="-ml-1 inline-flex h-9 items-center gap-1 text-lg md:hidden"><ChevronLeft className="size-5" aria-hidden />Settings</Link>}</>} />
      <div className="mx-auto grid w-full max-w-[1120px] md:grid-cols-[180px_minmax(0,1fr)] md:gap-14 md:px-10 md:pb-24 md:pt-2">
        <nav aria-label="Settings" className={cn("md:sticky md:top-6 md:block md:self-start", section && "hidden")}>
          <ul className="divide-y divide-line border-b border-line md:space-y-0.5 md:divide-y-0 md:border-0 md:bg-transparent">
            {SECTIONS.map((s) => (
              <li key={s.id}>
                <NavLink to={`/settings/${s.id}`} aria-current={s === current ? "page" : undefined}
                  className={cn("flex min-h-16 items-center gap-3 px-5 focus-visible:ring-inset focus-visible:ring-offset-0 md:min-h-9 md:rounded md:px-0", s === current ? "md:text-ink" : "md:text-muted md:hover:text-ink")}>
                  <s.icon className="size-[18px] shrink-0 text-muted md:hidden" aria-hidden />
                  <span className="min-w-0 flex-1"><span className="block text-md md:text-base">{s.label}</span><span className="block text-sm text-muted md:hidden">{s.about}</span></span>
                  <ChevronRight className="size-4 text-muted md:hidden" aria-hidden />
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div key={current.id} className={cn("min-w-0 px-5 pb-8 md:block md:p-0", !section && "hidden")}>{current.page}</div>
      </div>
    </>
  );
}
