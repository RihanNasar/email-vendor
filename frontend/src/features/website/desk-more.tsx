/** More boxes: WhatsApp, Excel, and the money customers owe. */
import { useState } from "react";
import { Check, Mic } from "lucide-react";
import { cn } from "@/lib/cn";
import { fmtMoney, plural } from "@/lib/format";
import { Card, Note } from "./desk";

const CHAT = ["hi", "need rate pls", "voice", "ready next week"] as const;
const READ = [["Request", 1], ["Shanghai to Jeddah", 2], ["1 x 40HC, tiles", 2], ["Ready 4 January", 3]] as const;
export function DeskChat() {
  const [n, setN] = useState(1), all = n === CHAT.length;
  return (
    <Card className="grid gap-8 sm:grid-cols-2">
      <div className="flex min-h-[230px] flex-col items-start gap-2">
        {CHAT.slice(0, n).map((x) => <p key={x} className="unbox max-w-full rounded-lg rounded-tl-sm bg-sunken px-3.5 py-2">{x === "voice" ? <><span className="flex items-center gap-2 text-sm text-muted"><Mic className="size-4" aria-hidden />Voice message, 0:09</span><span className="mt-1 block">One forty high cube, Shanghai to Jeddah, tiles.</span></> : x}</p>)}
        <button type="button" onClick={() => setN(all ? 1 : n + 1)} className="mt-auto h-10 rounded-full border border-line px-4 text-sm transition-colors hover:border-ink">{all ? "Once more" : "They keep typing"}</button>
      </div>
      <div className="divide-y divide-line self-start">{READ.map(([value, from]) => { const on = n > from; return <p key={value} className="flex items-center justify-between gap-3 py-2.5"><span className={cn("rounded-sm border border-dashed px-2 py-1 transition-all duration-300", on ? "border-edge" : "border-line text-transparent")}>{value}</span>{on && <Check className="size-4 text-muted" aria-hidden />}</p>; })}
        <p className="pt-3 text-sm text-muted" aria-live="polite">{all ? "One quote, started from four messages. Your answer goes back to the same chat, once you say yes." : "It waits until they have finished."}</p></div>
    </Card>
  );
}

const ROWS = [["J-501", "Najd Home", "12 Jan", "15 Jan"], ["J-502", "Bluepeak", "18 Jan", "18 Jan"], ["J-503", "Verde Foods", "20 Jan", "20 Jan"]] as const;
export function DeskSheet() {
  const [mine, setMine] = useState<string | null>(null);
  return (
    <Card>
      <table className="num w-full [&_td]:border-t [&_td]:border-line [&_td]:py-3 [&_th]:pb-2 [&_th]:text-left [&_th]:font-normal [&_th]:text-muted [&_:is(td,th)+:is(td,th)]:pl-4">
        <thead><tr><th scope="col">Job no</th><th scope="col">Client</th><th scope="col">ETA, your sheet</th><th scope="col">Here</th></tr></thead>
        <tbody>{ROWS.map(([no, who, old, now]) => { const typed = mine === no; return (
          <tr key={no}><td>{no}</td><td className="max-w-0 truncate max-sm:w-1/4">{who}</td>
            <td><button type="button" aria-pressed={typed} onClick={() => setMine(typed ? null : no)} className={cn("rounded-sm border px-2 py-1 transition-colors", typed ? "border-ink bg-ink text-ground" : "border-line hover:border-ink")}>{typed ? "30 Jan" : old}</button></td>
            <td className={cn("font-medium", typed && "underline decoration-2 underline-offset-4")}>{typed ? "30 Jan" : now}</td></tr>); })}</tbody>
      </table>
      <Note>{mine ? <>You changed one cell, so <b className="font-medium">one date</b> is taken over. The other two stay as they are.</> : <>The shipping line moved J-501 to 15 January. Your sheet still says 12. <span className="text-muted">Nobody typed that today, so it does not undo the newer date. Press a date to change it.</span></>}</Note>
    </Card>
  );
}

const EXTRA = [["Storage at the port", 180, "On Gulf Line's bill"], ["Demurrage, 2 days", 190, "Free time ended on 20 February"]] as const;
export function DeskInvoice() {
  const [on, setOn] = useState<string[]>([]), price = 4475, cost = 3850 + 370, total = price + EXTRA.filter(([x]) => on.includes(x)).reduce((a, [, n]) => a + n, 0);
  return (
    <Card>
      <p className="flex items-baseline justify-between gap-4 pb-3"><span>Freight, Shanghai to Jeddah</span><span className="num">{fmtMoney(price, "USD")}</span></p>
      <ul className="divide-y divide-line border-y border-line">{EXTRA.map(([what, n, why]) => { const yes = on.includes(what); return (
        <li key={what} className="flex items-center gap-4 py-3"><span className="min-w-0 flex-1"><span className="block font-medium">{what}, <span className="num">{fmtMoney(n, "USD")}</span></span><span className="block text-sm text-muted">{why}, not in your price</span></span>
          <button type="button" aria-pressed={yes} onClick={() => setOn((a) => (yes ? a.filter((x) => x !== what) : [...a, what]))} className={cn("h-10 min-w-28 rounded-full border px-4 text-sm transition-colors", yes ? "border-ink bg-ink text-ground" : "border-line hover:border-ink")}>{yes ? "Charged on" : "Charge it on"}</button></li>); })}</ul>
      <p className="flex items-baseline justify-between gap-4 pt-4"><span className="font-head text-xl">Invoice</span><span className="num font-head text-2xl md:text-[34px]">{fmtMoney(total, "USD")}</span></p>
      <Note>This job makes <b className="num font-medium">{fmtMoney(total - cost, "USD")}</b>. {on.length < 2 ? "Two extra costs came in after the quote. They would have been yours." : "Nothing is left on the table."}</Note>
    </Card>
  );
}

export function DeskPaid() {
  const [day, setDay] = useState(34), late = day - 30, sent = late < 3 ? 0 : Math.min(3, 1 + Math.floor((late - 3) / 7));
  return (
    <Card>
      <p className="text-sm text-muted">Invoice INV-1042, {fmtMoney(4845, "USD")}</p>
      <p className={cn("num font-head text-[44px] leading-none md:text-[64px]", late > 0 && "text-over")}>{late > 0 ? `${plural(late, "day")} late` : late === 0 ? "Due today" : `${plural(-late, "day")} to go`}</p>
      <input type="range" min={0} max={60} value={day} onChange={(e) => setDay(Number(e.target.value))} aria-label="Days since the invoice was sent" className="mt-6 h-11 w-full cursor-grab accent-ink active:cursor-grabbing" />
      <Note>{late < 3 ? "Sent on delivery day, with your bank details on it. You see when they open it." : <>{["", "“This may have slipped through, so a short reminder.”", "“We have not seen this payment yet.”", "The third and last one. After that it is time to call."][sent]} <span className="text-muted">Written for you. It waits for your yes, because you may know they paid yesterday.</span></>}</Note>
    </Card>
  );
}
