import { Link } from "react-router-dom";
import { cn } from "@/lib/cn";

/** Two kinds of invoices, one place: what vendors want from us, and what customers owe us. */
export function InvoiceSwitch({ value }: { value: "vendors" | "customers" }) {
  return (
    <nav aria-label="Whose invoices" className="flex gap-6 text-lg">
      {([["vendors", "From vendors", "/invoices"], ["customers", "To customers", "/invoices/customers"]] as const).map(([key, label, to]) => (
        <Link key={key} to={to} aria-current={key === value ? "page" : undefined} className={cn("rounded-sm border-b py-1", key === value ? "border-ink" : "border-transparent text-muted hover:text-ink")}>{label}</Link>
      ))}
    </nav>
  );
}
