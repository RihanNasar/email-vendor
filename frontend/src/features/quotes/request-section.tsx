import { useState } from "react";
import { CheckCheck, MailQuestion, Plus } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useAction } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { plural } from "@/lib/format";
import { QUOTE_KIND } from "@/lib/labels";
import { Button, Menu, MenuItem, Panel, Select, TrustBox, trustOf } from "@/ui";
import { DraftDialog } from "./draft-dialog";
import { FieldCell } from "./field-cell";
import { type CargoName, fieldLabel, fieldText, fieldType, patchFor, rawValue, visibleFields } from "./fields";
import { type Quote, usePatchQuote, useQuoteAction } from "./hooks";
import { cleanItems, emptyItem, ItemsEditor } from "./items-editor";
import { fieldWord, listWords, uncheckedFields } from "./next-step";

/** `aside` is the short form that stands beside the offers once the request itself is settled. */
export function RequestSection({ quote, editable, aside }: { quote: Quote; editable: boolean; aside?: boolean }) {
  const [added, setAdded] = useState<CargoName | null>(null);
  const [draft, setDraft] = useState<S["OutboxOut"] | null>(null);
  const patch = usePatchQuote(quote.id);
  const confirm = useQuoteAction<string[]>(quote.id, (fields, path) => call(client.POST("/api/v1/quotes/{quote_id}/confirm", { params: { path }, body: { fields } })),
    { success: (_, fields) => (fields.length ? undefined : "All values confirmed") });
  const ask = useAction<void, S["OutboxOut"]>({
    run: () => call(client.POST("/api/v1/quotes/{quote_id}/ask-missing", { params: { path: { quote_id: quote.id } } })),
    refresh: [keys.outbox, keys.quotes], onDone: setDraft,
  });
  const { shown, hidden, missing } = visibleFields(quote, added ? [added] : []);
  const unchecked = uncheckedFields(quote);
  const words = quote.missing.map(fieldWord);
  const contact = (field: "contact_name" | "contact_email") => (text: string) => patch.mutateAsync({ [field]: text.trim() || null });

  return (
    <Panel title="Request" className={aside ? "!border-t-0 !bg-transparent" : undefined} actions={
      <>
        {editable && unchecked.length > 0 && <Button size="sm" icon={<CheckCheck className="size-4" />} loading={confirm.isPending && !confirm.variables?.length} onClick={() => confirm.mutate([])}>Confirm all {unchecked.length}</Button>}
        {editable
          ? <Select aria-label="Kind of request" value={quote.kind} onChange={(e) => patch.mutate({ kind: e.target.value as Quote["kind"] })} className="w-28 [&>select]:h-8 [&>select]:text-sm">
              {Object.entries(QUOTE_KIND).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
          : <span className="text-sm text-muted">{QUOTE_KIND[quote.kind]}</span>}
      </>
    }>
      {editable && (quote.missing.length > 0 || unchecked.length > 0) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line pb-3">
          <p className="min-w-0 flex-1 basis-64 text-sm">
            {quote.missing.length > 0 && <><strong className="font-semibold">{plural(quote.missing.length, "detail")} missing:</strong> {listWords(words, 6)}. </>}
            {unchecked.length > 0 && <span className="text-muted">Dashed values were read by AI. Click one to see where it came from.</span>}
          </p>
          {quote.missing.length > 0 && <Button size="sm" icon={<MailQuestion className="size-4" />} loading={ask.isPending} disabled={!quote.contact_email} onClick={() => ask.mutate()}>{quote.contact_email ? "Ask the customer" : "Add their email to ask"}</Button>}
        </div>
      )}
      {quote.kind === "supply" && <Items quote={quote} editable={editable} onConfirm={() => confirm.mutate(["items"])} />}
      <div className={cn("grid grid-cols-2 gap-x-5 gap-y-3", !aside && "@xl:grid-cols-3 @4xl:grid-cols-4")}>
        {shown.map((name) => {
          const long = fieldType(name) === "long";
          return (
            // The key brings the box back to rest when the server's value changes under it.
            <FieldCell key={`${name}:${rawValue(quote, name)}`} className={long ? "col-span-full" : undefined}
              label={fieldLabel(name)} type={fieldType(name)} text={fieldText(quote, name)} raw={rawValue(quote, name)} currency={quote.cargo_currency}
              meta={quote.field_meta[name]} missing={missing.has(name)} disabled={!editable} startOpen={added === name} onClose={added === name ? () => setAdded(null) : undefined}
              onSave={(text, currency) => { const body = patchFor(name, text); return body ? patch.mutateAsync(name === "cargo_value" && body.cargo_value != null ? { ...body, cargo_currency: currency } : body) : false; }}
              onConfirm={() => confirm.mutateAsync(name === "cargo_value" && quote.field_meta.cargo_currency ? [name, "cargo_currency"] : [name])} />
          );
        })}
      </div>
      {editable && hidden.length > 0 && (
        <div className="mt-2">
          <Menu align="start" trigger={<Button size="sm" variant="ghost" className="-ml-2" icon={<Plus className="size-4" />}>Add a detail</Button>}>
            {hidden.map((n) => <MenuItem key={n} onSelect={() => window.setTimeout(() => setAdded(n), 0)}>{fieldLabel(n)}</MenuItem>)}
          </Menu>
        </div>
      )}
      <div className={cn("mt-3 grid gap-x-5 gap-y-3 border-t border-line pt-3", !aside && "sm:grid-cols-2")}>
        <FieldCell key={`name:${quote.contact_name}`} label="Contact" text={quote.contact_name ?? ""} raw={quote.contact_name ?? ""} meta={quote.field_meta.contact_name} disabled={!editable} missing={missing.has("contact_name")} onSave={contact("contact_name")} onConfirm={() => confirm.mutateAsync(["contact_name"])} />
        <FieldCell key={`email:${quote.contact_email}`} label="Contact email" type="email" text={quote.contact_email ?? ""} raw={quote.contact_email ?? ""} meta={quote.field_meta.contact_email} disabled={!editable} missing={missing.has("contact_email")} onSave={contact("contact_email")} onConfirm={() => confirm.mutateAsync(["contact_email"])} />
      </div>
      {draft && <DraftDialog draft={draft} onClose={() => setDraft(null)} />}
    </Panel>
  );
}

function Items({ quote, editable, onConfirm }: { quote: Quote; editable: boolean; onConfirm: () => void }) {
  const [items, setItems] = useState<S["SupplyItem"][] | null>(null);
  const save = usePatchQuote(quote.id);
  const trust = trustOf(quote.field_meta.items);
  if (items)
    return (
      <div className="mb-4 border-b border-line pb-4">
        <ItemsEditor items={items} onChange={setItems} />
        <div className="mt-3 flex gap-2">
          <Button loading={save.isPending} onClick={() => save.mutate({ items: cleanItems(items) }, { onSuccess: () => setItems(null) })}>Save items</Button>
          <Button variant="ghost" onClick={() => setItems(null)}>Cancel</Button>
        </div>
      </div>
    );
  if (!quote.items.length)
    return (
      <button type="button" disabled={!editable} onClick={() => setItems([emptyItem])} className="mb-4 flex min-h-11 w-full items-center justify-between rounded-sm border border-flag bg-flag-soft px-3 text-left font-medium text-flag-text">
        No items yet{editable && <span className="text-sm font-normal underline underline-offset-2">Add items</span>}
      </button>
    );
  return (
    <div className="mb-4">
      <div className="scroll-thin overflow-x-auto">
        <table className="data-table">
          <thead><tr><th scope="col" className="!pl-0">Item</th><th scope="col">Part no.</th><th scope="col" className="!pr-0 !text-right">Quantity</th></tr></thead>
          <tbody>
            {quote.items.map((item, i) => (
              <tr key={i}>
                <td className="!pl-0"><TrustBox trust={trust} title={quote.field_meta.items?.evidence ? `From the email: “${quote.field_meta.items.evidence}”` : undefined} className="[&>span]:whitespace-normal">{item.description}</TrustBox></td>
                <td className="font-ref text-[12.5px] text-muted">{item.sku || "Not given"}</td>
                <td className="num whitespace-nowrap !pr-0 text-right">{item.quantity.toLocaleString("en-US")} {item.unit}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable && (
        <div className="mt-2 flex gap-2">
          <Button size="sm" onClick={() => setItems(quote.items)}>Edit items</Button>
          {trust !== "verified" && <Button size="sm" variant="ghost" onClick={onConfirm}>These are right</Button>}
        </div>
      )}
    </div>
  );
}
