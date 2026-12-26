/** What carriers send, and what becomes of it. Pick one and see. Made-up names and prices. */
import { useState } from "react";
import { cn } from "@/lib/cn";
import { Segmented } from "@/ui";

type Kind = "excel" | "pdf" | "scan" | "edi";
const HEAD = ["POL", "POD", "20'", "40' HC"];
const ROWS = [["Shanghai", "Jeddah", "1,050", "1,850"], ["Shanghai", "Dammam", "1,150", "1,990"], ["Ningbo", "Jeddah", "1,080", "1,890"]];
const SAID: Record<Kind, { title: string; text: string }> = {
  excel: { title: "Merged cells, codes for ports, surcharges on another tab", text: "Read as it is, with no template to fill in. Each price remembers its cell." },
  pdf: { title: "A PDF has no cells, only text on a page", text: "The table is put back together from where each figure stands. Each price remembers its page and line." },
  scan: { title: "Crooked, grey, and half legible", text: "Read three times on the server, without AI. A figure only counts when two readings agree. Anything else waits for you." },
  edi: { title: "A bill made for machines", text: "X12 210 and 310, and EDIFACT INVOIC. A file with forty bills becomes forty bills, each on its own shipment, each checked." },
};

function Paper({ kind }: { kind: Kind }) {
  if (kind === "edi") return <pre className="scroll-thin overflow-x-auto rounded-md bg-sunken p-6 font-ref text-sm leading-7 text-muted" aria-label="Part of an EDI file">{"ST*310*0001~\nB3**GL-9001*GULF7788***20261201*265000~\nC3*USD~\nN7*MSKU*1234565~\nL1*1***185000****400~\nL1*2***80000****THC~\nSE*7*0001~"}</pre>;
  return (
    <div className={cn("rounded-sm bg-panel p-5 transition-transform duration-500 motion-reduce:transition-none md:p-7", kind === "scan" ? "rotate-[-1.6deg] opacity-80 shadow-pop grayscale" : "shadow-relief")}>
      <p className={cn("mb-4 text-sm text-muted", kind === "excel" && "font-ref")}>{kind === "excel" ? "Gulf Line Q1.xlsx" : "GULF LINE SHIPPING. Rates in USD"}</p>
      <table className={cn("num w-full text-sm [&_td]:py-2 [&_th]:py-2 [&_th]:text-left [&_th]:font-medium [&_:is(td,th)]:px-2", kind !== "pdf" && "[&_:is(td,th)]:border [&_:is(td,th)]:border-line")}>
        <thead><tr>{HEAD.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{ROWS.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className={cn(kind === "scan" && i === 1 && j === 3 && "blur-[2px]")}>{j === 0 && i === 1 ? "" : c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

function Result({ kind }: { kind: Kind }) {
  const rows = kind === "edi"
    ? [["Ocean freight", "USD 1,850", "As agreed"], ["Terminal handling", "USD 800", "USD 200 too much"]]
    : ROWS.map((r, i) => [`${r[0]} to ${r[1]}`, `USD ${r[3]}`, kind === "excel" ? `Cell D${i + 5}` : `Page 1, line ${i + 5}`]);
  return (
    <ul className="divide-y divide-line">
      {rows.map(([what, price, where], i) => {
        const check = kind === "scan" && i === 1, wrong = kind === "edi" && i === 1;
        return (
          <li key={what} className={cn("flex flex-wrap items-baseline gap-x-5 gap-y-1 py-4", check && "-mx-4 rounded-md bg-flag-soft px-4")}>
            <span className="min-w-0 flex-1 basis-40 font-medium">{what}</span>
            <span className={cn("num font-head text-xl", wrong && "text-over")}>{price}</span>
            <span className={cn("num basis-full text-sm", check ? "text-flag-text" : wrong ? "text-over" : "text-muted")}>{check ? "Hard to read. Is it right?" : where}</span>
          </li>
        );
      })}
    </ul>
  );
}

export function Sheets() {
  const [kind, setKind] = useState<Kind>("scan");
  return (
    <div>
      <Segmented label="What the carrier sent" value={kind} onChange={setKind} options={[{ value: "excel", label: "Excel" }, { value: "pdf", label: "PDF" }, { value: "scan", label: "A bad scan" }, { value: "edi", label: "EDI bill" }]} />
      <div className="mt-8 grid items-center gap-x-16 gap-y-10 md:min-h-[400px] lg:grid-cols-2">
        <Paper kind={kind} />
        <div aria-live="polite"><h3 className="max-w-[24ch] text-2xl">{SAID[kind].title}</h3><p className="mt-2 max-w-[48ch] text-muted">{SAID[kind].text}</p><div className="mt-5"><Result kind={kind} /></div></div>
      </div>
      <p className="mt-6 text-sm text-muted">An example. The company and prices are made up.</p>
    </div>
  );
}
