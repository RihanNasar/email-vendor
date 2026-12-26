import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Building2, Eye, MoreHorizontal, Pause, PenLine, Play, Plus } from "lucide-react";
import { Navigate } from "react-router-dom";
import { call, client, session, type S } from "@/api/client";
import { keys, useAction, useMe } from "@/api/hooks";
import { cn } from "@/lib/cn";
import { fmtAgo, fmtDate, fmtMoney, plural } from "@/lib/format";
import { Button, Confirm, Empty, ErrorState, IconButton, Menu, MenuItem, PageBody, PageHeader, SkeletonRows, Tag } from "@/ui";
import { AddClient, EditClient } from "./client-forms";

type Client = S["WorkspaceOut"];

/** For whoever runs the product: who uses it, how it is going, what it costs. Counts only, never a client's content. */
export function Clients() {
  const me = useMe().data;
  const list = useQuery({ queryKey: keys.clients, queryFn: () => call(client.GET("/api/v1/platform/workspaces")), enabled: me?.platform_admin });
  const [adding, setAdding] = useState(false);
  if (me && (!me.platform_admin || me.support)) return <Navigate to="/" replace />;
  const active = list.data?.filter((c) => c.active).length ?? 0;
  return (
    <>
      <PageHeader title="Clients" meta={<span>{list.data ? `${plural(active, "active company", "active companies")}. ` : ""}Each one has its own data, team, mailbox and agents.</span>}
        actions={<Button variant="primary" icon={<Plus className="size-4" />} onClick={() => setAdding(true)}>Add client</Button>} />
      <PageBody>
        <div className="sheet">
          {list.isPending ? <SkeletonRows rows={4} />
            : list.isError ? <ErrorState error={list.error} retry={() => void list.refetch()} />
            : !list.data.length ? <Empty icon={<Building2 />} title="No clients yet" />
            : <ul className="divide-y divide-line">{list.data.map((c) => <ClientRow key={c.id} item={c} here={c.id === me?.workspace.id} />)}</ul>}
        </div>
        <p className="mt-3 max-w-prose text-sm text-muted">Counts cover the last 30 days, AI cost this calendar month. You only see numbers here. To help a client, look inside: that is view only, ends after two hours, and is written in their history.</p>
      </PageBody>
      {adding && <AddClient onClose={() => setAdding(false)} />}
    </>
  );
}

function planText(c: Client): string {
  if (c.plan === "managed") return "Managed by us";
  if (c.plan === "trial") return c.trial_ends_at && new Date(c.trial_ends_at) < new Date() ? "Trial ended" : `Trial until ${fmtDate(c.trial_ends_at)}`;
  const how = c.subscription_status === "past_due" || c.subscription_status === "unpaid" ? ", payment failed" : c.subscription_status === "canceled" ? ", ended" : "";
  return `${{ starter: "Desk", team: "Autopilot", fleet: "Fleet" }[c.plan]} plan${how}`;
}

function ClientRow({ item: c, here }: { item: Client; here: boolean }) {
  const [open, setOpen] = useState<"edit" | "pause" | null>(null);
  const patch = useAction({
    run: (body: S["WorkspacePatch"]) => call(client.PATCH("/api/v1/platform/workspaces/{workspace_id}", { params: { path: { workspace_id: c.id } }, body })),
    refresh: [keys.clients],
    success: (r) => (r.active ? `${r.name} is active` : `${r.name} is paused`),
    onDone: () => setOpen(null),
  });
  const look = useAction({ run: () => call(client.POST("/api/v1/platform/workspaces/{workspace_id}/open", { params: { path: { workspace_id: c.id } } })), onDone: (r) => session.visit(r.token) });
  const over = c.ai_budget_usd != null && c.ai_cost_month_usd >= c.ai_budget_usd;
  const mailbox = c.mailbox_error ? { tone: "over" as const, text: "Mailbox problem" } : c.mailbox_synced_at ? null : { tone: "neutral" as const, text: "No mailbox yet" };
  return (
    <li className="py-4 ">
      <div className="flex items-start gap-3">
        <div className={cn("min-w-0 flex-1", !c.active && "opacity-70")}>
          <div className="flex flex-wrap items-center gap-2"><h2 className="text-xl leading-6">{c.name}</h2>{!c.active && <Tag tone="over">Paused</Tag>}{here && <Tag>You are here</Tag>}<Tag tone={c.subscription_status === "past_due" || c.subscription_status === "unpaid" ? "over" : "neutral"}>{planText(c)}</Tag>{c.active && mailbox && <Tag tone={mailbox.tone}>{mailbox.text}</Tag>}</div>
          <p className="mt-0.5 text-sm text-muted">{plural(c.people, "person", "people")}, {c.last_seen_at ? `last seen ${fmtAgo(c.last_seen_at)}` : "nobody has signed in yet"}</p>
          {c.note && <p className="mt-1 max-w-prose whitespace-pre-wrap text-sm">{c.note}</p>}
          {c.mailbox_error && <p className="mt-1 text-sm text-over">{c.mailbox_error}</p>}
        </div>
        {!here && c.active && <Button size="sm" className="max-sm:hidden" icon={<Eye className="size-4" />} loading={look.isPending} onClick={() => look.mutate()}>Look inside</Button>}
        <Menu trigger={<IconButton label={`More for ${c.name}`}><MoreHorizontal /></IconButton>}>
          {!here && c.active && <MenuItem icon={<Eye />} onSelect={() => look.mutate()}>Look inside</MenuItem>}
          <MenuItem icon={<PenLine />} onSelect={() => setOpen("edit")}>Name, plan and notes</MenuItem>
          {!here && (c.active ? <MenuItem icon={<Pause />} danger onSelect={() => setOpen("pause")}>Pause</MenuItem> : <MenuItem icon={<Play />} onSelect={() => patch.mutate({ active: true })}>Make active again</MenuItem>)}
        </Menu>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-3 lg:grid-cols-5 [&_dd]:font-head [&_dd]:text-xl [&_dd]:font-semibold [&_dt]:text-sm [&_dt]:text-muted">
        <div><dt>Emails</dt><dd className="num">{c.mails_30d}</dd></div>
        <div><dt>Quotes</dt><dd className="num">{c.quotes_30d}</dd></div>
        <div><dt>Shipments</dt><dd className="num">{c.shipments_30d}</dd></div>
        <div><dt>Written by agents</dt><dd className="num">{c.agent_mails_30d}</dd></div>
        <div><dt>AI cost{c.ai_budget_usd != null && ` of ${fmtMoney(c.ai_budget_usd)}`}</dt><dd className={cn("num", over && "text-over")}>{fmtMoney(c.ai_cost_month_usd, "USD", { cents: true })}{over && <span className="ml-2 font-sans text-sm font-normal">Used up, working without AI</span>}</dd></div>
      </dl>
      {open === "edit" && <EditClient item={c} onClose={() => setOpen(null)} />}
      <Confirm open={open === "pause"} onOpenChange={(o) => !o && setOpen(null)} title={`Pause ${c.name}?`} action="Pause" pending={patch.isPending} onConfirm={() => patch.mutate({ active: false })}>
        Their team cannot sign in, links they sent stop working, and no mail is read or sent. Nothing is deleted, and you can make them active again.
      </Confirm>
    </li>
  );
}
