import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CircleCheck, CircleSlash, Clock, Download, MapPin, Printer } from "lucide-react";
import { API_BASE, call, client } from "@/api/client";
import { Lines } from "@/features/receivables/lines";
import { Button, buttonClass, CopyButton } from "@/ui";
import { PortalError, PortalLoading, PortalShell } from "./portal-shell";
import { StatusNote } from "./rate-result";

/** With the year, always: people keep an invoice for ten of them. */
const fmtDate = (day?: string | null) => (day ? new Date(`${day}T12:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : null);

/** Our invoice as the customer sees it. Never cost, profit or vendors. */
export function InvoicePortal() {
  const token = useParams().token ?? "";
  const query = useQuery({ queryKey: ["public", "invoice", token], queryFn: () => call(client.GET("/api/v1/public/invoice/{token}", { params: { path: { token } } })) });
  if (query.isPending) return <PortalLoading title="Your invoice" />;
  if (query.isError) return <PortalError error={query.error} retry={() => void query.refetch()} />;
  const i = query.data;
  const facts: [string, string | null | undefined][] = [["Date", fmtDate(i.issued_on)], ["To be paid by", fmtDate(i.due_on)], ["Your reference", i.reference], ["Shipment", i.job]];
  return (
    <PortalShell company={i.company} title={`${i.tax_pct > 0 && i.tax_number ? "Tax invoice" : "Invoice"} ${i.number}`} meta={(i.address || i.tax_number) && <span className="whitespace-pre-line text-sm">{[i.address, i.tax_number && `Tax no. ${i.tax_number}`].filter(Boolean).join("\n")}</span>}
      actions={i.pdf_url ? <a href={`${API_BASE}${i.pdf_url}&download=true`} className={buttonClass()}><Download className="size-4" aria-hidden />Download PDF</a> : <Button icon={<Printer className="size-4" />} onClick={() => window.print()}>Print or save as PDF</Button>}>
      {i.status === "paid" && <StatusNote good icon={<CircleCheck />} title="This invoice is paid">Thank you. There is nothing more to do.</StatusNote>}
      {i.status === "cancelled" && <StatusNote icon={<CircleSlash />} title="This invoice was cancelled">You do not have to pay it.</StatusNote>}
      {i.status === "open" && i.overdue && <StatusNote icon={<Clock />} title={`This was to be paid by ${fmtDate(i.due_on)}`}>If you have paid it already, thank you.</StatusNote>}
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_320px] print:block">
        <article className="sheet min-w-0 space-y-6 py-4 md:py-6 print:border-0 print:p-0">
          <div className="grid gap-6 sm:grid-cols-2">
            <div><p className="text-sm text-muted">For</p><p className="whitespace-pre-line">{i.bill_to}</p></div>
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 self-start [&_dt]:text-muted">{facts.filter(([, v]) => v).map(([k, v]) => <div key={k} className="contents"><dt>{k}</dt><dd className="break-words">{v}</dd></div>)}</dl>
          </div>
          <Lines bill={i} />
        </article>
        {i.status !== "cancelled" && <aside aria-label="How to pay" className="rounded-md bg-sunken p-5 print:mt-8 print:p-0">
          <h2 className="font-head text-lg">How to pay</h2>
          <p className="mt-2 whitespace-pre-line break-words">{i.payment_details}</p>
          <p className="mt-3 text-sm text-muted">Please mention {i.number}.</p>
          <div className="mt-4 flex flex-wrap gap-2 print:hidden"><CopyButton text={`${i.payment_details}\n${i.number}`}>Copy</CopyButton>{i.tracking_url && <a href={i.tracking_url} className={buttonClass("ghost", "sm")}><MapPin className="size-4" aria-hidden />The shipment</a>}</div>
          <p className="mt-4 text-sm text-muted print:hidden">Did somebody write to you that this account has changed? Call us before you pay.</p>
        </aside>}
      </div>
    </PortalShell>
  );
}
