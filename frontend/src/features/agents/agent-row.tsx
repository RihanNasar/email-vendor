import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, TrendingUp } from "lucide-react";
import type { S } from "@/api/client";
import { cn } from "@/lib/cn";
import { fmtAgo, plural } from "@/lib/format";
import { Button, Input, Segmented } from "@/ui";
import { trackRecord } from "./track-record";

type Agent = S["AgentOut"];
const MODE: Record<Agent["mode"], string> = { off: "Off", ask: "Ask me first", auto: "On its own" };

export function AgentRow({ agent, owner, saving, onMode, onOptions }: { agent: Agent; owner: boolean; saving: boolean; onMode: (mode: Agent["mode"]) => void; onOptions: (options: Record<string, number>) => Promise<unknown> }) {
  const record = trackRecord(agent);
  const off = agent.mode === "off";
  return (
    <li className="px-4 py-4 md:px-5" aria-label={agent.name}>
      <div className="flex flex-col gap-3 md:flex-row md:items-start md:gap-6">
        <div className={cn("min-w-0 flex-1", off && "opacity-70")}>
          <h2 className="text-xl leading-6">{agent.name}</h2>
          <p className="mt-1 max-w-[62ch] text-muted">{agent.description}</p>
        </div>
        <div className="shrink-0">
          {owner
            ? <Segmented label={`How far ${agent.name} may go`} value={agent.mode} onChange={onMode} disabled={saving} options={agent.allowed_modes.map((m) => ({ value: m, label: MODE[m] }))} />
            : <span className="font-medium">{MODE[agent.mode]}</span>}
        </div>
      </div>

      {Object.keys(agent.options).length > 0 && !off && <Options key={JSON.stringify(agent.options)} agent={agent} owner={owner} saving={saving} onSave={onOptions} />}

      {(record.text || agent.pending > 0 || agent.last_activity) && (
        <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-sm">
          {agent.pending > 0 && <Link to="/approvals" className="inline-flex items-center gap-1 rounded-sm font-medium text-flag-text hover:underline">{plural(agent.pending, "draft")} waiting for you<ArrowRight className="size-3.5" aria-hidden /></Link>}
          {record.text && <span>{record.text}</span>}
          {agent.last_activity && <span className="text-muted">Last active {fmtAgo(agent.last_activity.created_at)}</span>}
        </div>
      )}
      {record.promote && owner && (
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded border border-clear/40 bg-clear-soft px-3 py-2.5">
          <TrendingUp className="size-4 shrink-0 text-clear" aria-hidden />
          <p className="min-w-0 flex-1 basis-52">It has earned some trust. Let it send these without asking?</p>
          <Button size="sm" disabled={saving} onClick={() => onMode("auto")}>Let it send on its own</Button>
        </div>
      )}
    </li>
  );
}

function Options({ agent, owner, saving, onSave }: { agent: Agent; owner: boolean; saving: boolean; onSave: (options: Record<string, number>) => Promise<unknown> }) {
  const [text, setText] = useState(() => Object.fromEntries(Object.entries(agent.options).map(([k, v]) => [k, String(v)])));
  const values = Object.fromEntries(Object.entries(text).map(([k, v]) => [k, v.trim() === "" ? NaN : Number(v)]));
  const valid = Object.values(values).every((v) => Number.isFinite(v) && v >= 0);
  const changed = Object.entries(values).some(([k, v]) => v !== agent.options[k]);
  return (
    <form className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2" onSubmit={(e) => { e.preventDefault(); if (valid && changed) void onSave(values).catch(() => {}); }}>
      {Object.keys(agent.options).map((k) => (
        <label key={k} className="flex items-center gap-2 text-sm">
          {agent.option_labels[k] ?? k.replace(/_/g, " ")}
          {owner
            ? <Input type="number" min={0} step={1} inputMode="numeric" value={text[k]} aria-invalid={!Number.isFinite(values[k]) || values[k] < 0} onChange={(e) => setText((t) => ({ ...t, [k]: e.target.value }))} className="num h-8 w-16 px-2" />
            : <span className="num font-semibold">{agent.options[k]}</span>}
        </label>
      ))}
      {changed && (
        <span className="flex items-center gap-1">
          <Button type="submit" size="sm" variant="primary" disabled={!valid} loading={saving}>Save</Button>
          <Button size="sm" variant="ghost" onClick={() => setText(Object.fromEntries(Object.entries(agent.options).map(([key, v]) => [key, String(v)])))}>Cancel</Button>
        </span>
      )}
    </form>
  );
}
