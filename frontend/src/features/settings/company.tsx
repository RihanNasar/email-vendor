import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { call, client, type S } from "@/api/client";
import { useAction, useCan } from "@/api/hooks";
import { CURRENCIES } from "@/lib/labels";
import { ErrorState, Input, Panel, Select, SkeletonRows, Textarea } from "@/ui";
import { fromRates, rateErrors, Rates, rebase, toRates, type RateRow } from "./rates";
import { Group, Locked, OWNER_ONLY, Row, SaveBar, Section, UnitInput } from "./parts";

type Company = Required<S["CompanySettings"]>;
const NUMBERS = {
  default_markup_pct: { min: 0, max: 500 },
  quote_valid_days: { min: 1, max: 365, whole: true },
  reply_target_hours: { min: 0.1, max: 720 },
  rate_request_hours: { min: 0.1, max: 720 },
  undo_seconds: { min: 0, max: 300, whole: true },
  invoice_tolerance_pct: { min: 0, max: 100 },
  tax_pct: { min: 0, max: 100 },
  payment_terms_days: { min: 0, max: 365, whole: true },
} as const;
type NumberKey = keyof typeof NUMBERS;
const KEYS = Object.keys(NUMBERS) as NumberKey[];

/** Numbers are kept as typed until they are saved. */
const TEXTS = ["company_name", "signature_name", "signature_title", "phone", "base_currency", "address", "tax_number", "tax_label", "payment_details", "invoice_prefix"] as const;
interface Draft { text: Pick<Company, (typeof TEXTS)[number]>; numbers: Record<NumberKey, string>; rates: RateRow[]; checked: string | null }

const toDraft = (c: Company): Draft => ({
  text: Object.fromEntries(TEXTS.map((k) => [k, c[k]])) as Draft["text"],
  numbers: Object.fromEntries(KEYS.map((k) => [k, String(c[k])])) as Draft["numbers"],
  rates: fromRates(c.exchange_rates),
  checked: c.exchange_rates_checked_on,
});

const parse = (text: string) => (text.trim() ? Number(text.replace(",", ".")) : NaN);

function numberError(key: NumberKey, text: string): string | undefined {
  const { min, max, ...rest } = NUMBERS[key];
  const n = parse(text);
  if (!(n >= min && n <= max)) return `Enter a number from ${min} to ${max}`;
  return "whole" in rest && !Number.isInteger(n) ? "Enter a whole number" : undefined;
}

export function CompanySettings() {
  const query = useQuery({ queryKey: ["settings", "company"], queryFn: () => call(client.GET("/api/v1/settings/company")), refetchOnWindowFocus: false });
  return (
    <Section title="Company" intro="Used in the emails you send, the prices you quote and what counts as late.">
      {query.isPending ? <Panel flush><SkeletonRows rows={7} /></Panel> : query.isError ? <Panel><ErrorState error={query.error} retry={() => void query.refetch()} /></Panel> : <CompanyForm saved={query.data as Company} />}
    </Section>
  );
}

function CompanyForm({ saved }: { saved: Company }) {
  const owner = useCan("manage");
  const [start, setStart] = useState(() => toDraft(saved));
  const [draft, setDraft] = useState(start);
  const [tried, setTried] = useState(false);
  const dirty = JSON.stringify(draft) !== JSON.stringify(start);
  const base = draft.text.base_currency;

  const errors = Object.fromEntries(KEYS.map((k) => [k, numberError(k, draft.numbers[k])])) as Record<NumberKey, string | undefined>;
  const badRates = rateErrors(draft.rates, base);
  const save = useAction({
    run: () => call(client.PUT("/api/v1/settings/company", {
      body: { ...draft.text, tax_label: draft.text.tax_label.trim() || "VAT", invoice_prefix: draft.text.invoice_prefix.trim().toUpperCase() || "INV", ...(Object.fromEntries(KEYS.map((k) => [k, parse(draft.numbers[k])])) as Record<NumberKey, number>), exchange_rates: toRates(draft.rates), exchange_rates_checked_on: draft.checked },
    })),
    refresh: [["settings", "company"]],
    success: "Saved",
    onDone: (result) => { const next = toDraft(result as Company); setStart(next); setDraft(next); setTried(false); },
  });

  const text = (key: keyof Draft["text"]) => ({ value: draft.text[key], onChange: (e: { target: { value: string } }) => setDraft((d) => ({ ...d, text: { ...d.text, [key]: e.target.value } })) });
  const number = (key: NumberKey) => ({ value: draft.numbers[key], onChange: (e: { target: { value: string } }) => setDraft((d) => ({ ...d, numbers: { ...d.numbers, [key]: e.target.value } })) });
  const problem = (key: NumberKey) => (tried ? errors[key] : undefined);

  return (
    <form noValidate onSubmit={(e) => {
      e.preventDefault();
      setTried(true);
      if (!Object.values(errors).some(Boolean) && !badRates.some(Boolean)) return save.mutate();
      const form = e.currentTarget;
      window.setTimeout(() => form.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
    }}>
      {!owner && <Locked>{OWNER_ONLY}</Locked>}
      <fieldset disabled={!owner} className="min-w-0">
        <Panel flush>
          <Group title="Who you are">
            <Row label="Company name" hint="Shown on quotes, tracking pages and vendor links"><Input autoComplete="organization" {...text("company_name")} /></Row>
            <Row label="Name in the signature" hint="Automatic emails are signed with this"><Input {...text("signature_name")} /></Row>
            <Row label="Title in the signature"><Input placeholder="Freight desk" {...text("signature_title")} /></Row>
            <Row label="Phone"><Input type="tel" {...text("phone")} /></Row>
          </Group>
          <Group title="Quotes and bills">
            <Row label="Standard markup" hint="Added to the vendor's price. A customer can have their own." error={problem("default_markup_pct")}><UnitInput unit="%" {...number("default_markup_pct")} /></Row>
            <Row label="Quotes are valid for" error={problem("quote_valid_days")}><UnitInput unit="days" {...number("quote_valid_days")} /></Row>
            <Row label="Ignore bill differences under" hint="Vendor bills this close to the agreed price are not flagged" error={problem("invoice_tolerance_pct")}><UnitInput unit="%" {...number("invoice_tolerance_pct")} /></Row>
          </Group>
          <Group title="Invoices to customers" intro="Printed on the invoices you send. One that went out keeps what it said.">
            <Row label="Address"><Textarea rows={3} maxLength={500} {...text("address")} /></Row>
            <Row label="Where customers pay" hint="Bank, account name, IBAN, SWIFT"><Textarea rows={4} maxLength={1000} {...text("payment_details")} /></Row>
            <Row label="Your tax number"><Input maxLength={50} {...text("tax_number")} /></Row>
            <Row label="What the tax is called" hint="VAT, GST"><Input maxLength={20} className="w-36" {...text("tax_label")} /></Row>
            <Row label="Usual tax" hint="Freight abroad is often 0. You can change it on each invoice." error={problem("tax_pct")}><UnitInput unit="%" {...number("tax_pct")} /></Row>
            <Row label="Time to pay" hint="A customer can have their own" error={problem("payment_terms_days")}><UnitInput unit="days" {...number("payment_terms_days")} /></Row>
            <Row label="Numbers start with" hint="INV gives INV-1001"><Input maxLength={10} className="w-36 font-ref uppercase" {...text("invoice_prefix")} /></Row>
          </Group>
          <Group title="Time">
            <Row label="Answer customers within" hint="The desk counts down to this and marks what is late" error={problem("reply_target_hours")}><UnitInput unit="hours" {...number("reply_target_hours")} /></Row>
            <Row label="Give vendors this long to answer" hint="After that, a rate request can be chased" error={problem("rate_request_hours")}><UnitInput unit="hours" {...number("rate_request_hours")} /></Row>
            <Row label="Undo a sent email for" hint="Mail waits this long before it leaves. 0 sends at once." error={problem("undo_seconds")}><UnitInput unit="seconds" {...number("undo_seconds")} /></Row>
          </Group>
          <Group title="Money" intro="Offers in other currencies are compared in your own currency with these rates.">
            <Row label="Your currency" hint="Changing it works the rates below out again">
              <Select className="w-36" value={base} onChange={(e) => { const next = e.target.value; setDraft((d) => ({ ...d, text: { ...d.text, base_currency: next }, rates: rebase(d.rates, d.text.base_currency, next) })); }}>
                {[...new Set([base, ...CURRENCIES])].map((c) => <option key={c}>{c}</option>)}
              </Select>
            </Row>
            <Rates base={base} rows={draft.rates} errors={tried ? badRates : []} checked={draft.checked} readOnly={!owner} onChange={(rates) => setDraft((d) => ({ ...d, rates }))} onChecked={(checked) => setDraft((d) => ({ ...d, checked }))} />
          </Group>
        </Panel>
      </fieldset>
      <SaveBar dirty={dirty} saving={save.isPending} onDiscard={() => { setDraft(start); setTried(false); }} />
    </form>
  );
}
