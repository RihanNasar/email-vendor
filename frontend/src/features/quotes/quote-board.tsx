import { Link } from "react-router-dom";
import type { S } from "@/api/client";
import { fmtMoney } from "@/lib/format";
import { QUOTE_STAGE } from "@/lib/labels";
import { Avatar, Deadline, Ref, Route } from "@/ui";
import { answered, customerOf, MarginText, StepText } from "./quote-list";
import { nextStep } from "./next-step";

const STAGES: S["QuoteRow"]["stage"][] = ["new", "sourcing", "quoted", "won", "lost"];
const SHOWN = 25;

/** Cards move when the work is done (rates asked, price sent), so there is nothing to drag. */
export function QuoteBoard({ rows, base }: { rows: S["QuoteRow"][]; base: string }) {
  return (
    <div className="scroll-thin -mx-1 overflow-x-auto px-1 pb-2">
      <div className="grid min-w-[1060px] grid-cols-5 gap-3">
        {STAGES.map((stage) => {
          const cards = rows.filter((r) => r.stage === stage);
          return (
            <section key={stage} aria-label={QUOTE_STAGE[stage].label} className="min-w-0">
              <h2 className="flex items-baseline justify-between border-b-2 border-edge/60 pb-1.5 text-lg">{QUOTE_STAGE[stage].label}<span className="num font-sans text-sm font-medium text-muted">{cards.length}</span></h2>
              <ul className="mt-2 space-y-2">
                {cards.slice(0, SHOWN).map((row) => {
                  const open = stage !== "won" && stage !== "lost";
                  return (
                    <li key={row.id}>
                      <Link to={`/quotes/${row.id}`} className="block rounded border border-line bg-panel p-3 hover:border-edge">
                        <span className="flex items-center justify-between gap-2"><Ref className="text-xs text-muted">{row.ref}</Ref>{open && <Deadline at={row.due_at} />}</span>
                        <span className="mt-1 block truncate font-medium">{customerOf(row)}</span>
                        <span className="flex text-sm"><Route from={row.origin} to={row.destination} mode={row.mode} /></span>
                        {open && <StepText step={nextStep(row)} className="mt-2 [&>span:last-child]:whitespace-normal [&>span:last-child]:line-clamp-2 [&]:items-start [&>span:first-child:not(:last-child)]:mt-[5px]" />}
                        <span className="mt-2 flex items-center justify-between gap-2 border-t border-line pt-2 text-sm">
                          <span className="num min-w-0 truncate">
                            {row.sell_total != null ? <><span className="font-medium">{fmtMoney(row.sell_total, row.sell_currency)}</span> <MarginText sell={row.sell_total} cost={row.cost_total} /></>
                              : <span className="text-muted">{row.best_offer != null ? `Best ${fmtMoney(row.best_offer, base)}` : answered(row)}</span>}
                          </span>
                          {row.owner && <Avatar name={row.owner.name} size={20} />}
                        </span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
              {cards.length === 0 && <p className="px-1 py-3 text-sm text-muted">None</p>}
              {cards.length > SHOWN && <Link to={`/quotes?stage=${stage}`} className="mt-2 block py-2 text-center text-sm text-action hover:underline">{cards.length - SHOWN} more in the list</Link>}
            </section>
          );
        })}
      </div>
    </div>
  );
}
