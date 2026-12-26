import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ApiError, call, client, type S } from "@/api/client";
import { fmtMoney } from "@/lib/format";
import { Button, Dialog, Field, Panel, Textarea } from "@/ui";
import { chargeSuggestions, startingLines } from "@/features/quotes/charges";
import { draftFrom, emptyDraft, type OfferDraft, OfferFields, offerProblem, toOffer } from "@/features/quotes/offer-fields";
import { sumLines } from "@/features/quotes/money";

type Request = S["PublicRateRequest"];
const REASONS = ["No space on these dates", "We don't serve this route", "We can't handle this cargo", "Not enough notice"];
const GOODS_REASONS = ["Out of stock", "We don't sell these", "Quantity too small", "Can't deliver there"];

const read = (key: string): OfferDraft | null => {
  try { return JSON.parse(sessionStorage.getItem(key) ?? "null") as OfferDraft | null; } catch { return null; }
};

export function RateForm({ request, token, onSaved, onCancel, onClosed }: { request: Request; token: string; onSaved: (next: Request) => void; onCancel?: () => void; onClosed: () => void }) {
  const store = `fp-rate-${token}`;
  const basis = { kind: request.kind, items: request.items, mode: request.cargo.mode ?? null };
  const [draft, setDraft] = useState<OfferDraft>(() => read(store) ?? (request.my_offer ? draftFrom(request.my_offer) : emptyDraft(request.currency, startingLines(basis))));
  const [problem, setProblem] = useState<string | null>(null);
  const [declining, setDeclining] = useState(false);
  const change = (patch: Partial<OfferDraft>) => {
    const next = { ...draft, ...patch };
    setDraft(next);
    setProblem(null);
    try { sessionStorage.setItem(store, JSON.stringify(next)); } catch { /* private mode: the form still works */ }
  };
  const failed = (e: Error) => { setProblem(e.message); if (e instanceof ApiError && e.status === 409) onClosed(); };
  const saved = (next: Request) => { sessionStorage.removeItem(store); onSaved(next); };
  const send = useMutation({ mutationFn: () => call(client.POST("/api/v1/public/rate/{token}/offer", { params: { path: { token } }, body: toOffer(draft) })), onSuccess: saved, onError: failed });
  const submit = () => {
    const wrong = offerProblem(draft);
    setProblem(wrong);
    if (!wrong) send.mutate();
  };
  const total = sumLines(draft.lines);
  const supply = request.kind === "supply";

  return (
    <Panel title={request.my_offer ? "Change your rate" : supply ? "Your price" : "Your rate"}
      actions={!onCancel && <Button size="sm" onClick={() => setDeclining(true)}>I can't quote this one</Button>}>
      <form noValidate onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <OfferFields draft={draft} onChange={change} suggestions={chargeSuggestions(basis)} supply={supply} />
        {/* On a phone the send button stays under the thumb however long the form gets. */}
        <div className="sticky bottom-0 -mx-4 -mb-4 mt-5 border-t border-line bg-panel px-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-3">
          {problem && <p role="alert" className="mb-2 text-sm font-medium text-over">{problem}</p>}
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" variant="primary" size="lg" loading={send.isPending} className="flex-1 sm:flex-none sm:px-8">
              {request.my_offer ? "Send the new rate" : supply ? "Send my price" : "Send my rate"}{total > 0 && <span className="num font-normal opacity-85">{fmtMoney(total, draft.currency)}</span>}
            </Button>
            {onCancel && <Button size="lg" variant="ghost" onClick={() => { sessionStorage.removeItem(store); onCancel(); }}>Cancel</Button>}
          </div>
        </div>
      </form>
      {declining && <DeclineDialog token={token} reasons={supply ? GOODS_REASONS : REASONS} onClose={() => setDeclining(false)} onSaved={saved} />}
    </Panel>
  );
}

function DeclineDialog({ token, reasons, onClose, onSaved }: { token: string; reasons: string[]; onClose: () => void; onSaved: (next: Request) => void }) {
  const [reason, setReason] = useState("");
  const decline = useMutation({ mutationFn: () => call(client.POST("/api/v1/public/rate/{token}/decline", { params: { path: { token } }, body: { reason: reason.trim() } })), onSuccess: onSaved });
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()} size="sm" title="Can't quote this one?" description="A reason helps us send you better requests. We stop reminding you either way."
      footer={<><Button variant="ghost" onClick={onClose}>Back</Button><Button variant="primary" loading={decline.isPending} onClick={() => decline.mutate()}>Tell them</Button></>}>
      <div className="flex flex-col gap-2">
        {reasons.map((r) => <Button key={r} aria-pressed={reason === r} className={`h-11 justify-start ${reason === r ? "border-action bg-action-soft text-action" : ""}`} onClick={() => setReason(reason === r ? "" : r)}>{r}</Button>)}
      </div>
      <Field label="Something else" optional className="mt-3"><Textarea rows={2} maxLength={255} value={reasons.includes(reason) ? "" : reason} onChange={(e) => setReason(e.target.value)} /></Field>
      {decline.isError && <p role="alert" className="mt-2 text-sm text-over">{decline.error.message}</p>}
    </Dialog>
  );
}
