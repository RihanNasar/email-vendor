import { useState } from "react";
import { Hand } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCan } from "@/api/hooks";
import { useAgents } from "@/features/approvals/use-outbox";
import { Confirm, ErrorState, Figures, PageBody, PageHeader, Fold, SkeletonRows } from "@/ui";
import { Activity } from "./activity";
import { AgentRow } from "./agent-row";

type Agent = S["AgentOut"];

const rate = (all: Agent[]) => { const as = all.reduce((n, a) => n + a.approved_unedited_30d, 0), of = as + all.reduce((n, a) => n + a.approved_edited_30d + a.dismissed_30d, 0); return of ? `${Math.round((as / of) * 100)}%` : "–"; };

export function Agents() {
  const agents = useAgents();
  const owner = useCan("manage");
  const [promoting, setPromoting] = useState<Agent | null>(null);
  const update = useAction({
    run: ({ agent, patch }: { agent: Agent; patch: S["AgentPatch"] }) => call(client.PATCH("/api/v1/agents/{key}", { params: { path: { key: agent.key } }, body: patch })),
    refresh: [keys.agents, keys.outbox],
    success: (after, { patch }) => (patch.mode ? { off: `${after.name} is off`, ask: `${after.name} asks you first`, auto: `${after.name} works on its own` }[after.mode] : `${after.name} saved`),
  });
  const setMode = (agent: Agent, mode: Agent["mode"]) => {
    // Going from asking to sending is the one change that lets mail out without a person, so it is confirmed.
    if (mode === "auto" && agent.allowed_modes.includes("ask")) setPromoting(agent);
    else update.mutate({ agent, patch: { mode } });
  };
  const pending = agents.data?.reduce((n, a) => n + a.pending, 0) ?? 0;
  return (
    <>
      <PageHeader title="Agents" meta={<span>You decide how far each one may go.{pending > 0 && ` ${pending} ${pending === 1 ? "draft is" : "drafts are"} waiting for you.`}</span>} />
      <PageBody>
        <div className="min-w-0">
          {agents.data && <Figures items={[
            { label: "At work", value: `${agents.data.filter((a) => a.mode !== "off").length} of ${agents.data.length}`, note: "The rest are switched off" },
            { label: "Drafts for you", value: pending, note: "Nothing leaves before you say so", tone: pending ? "flag" : undefined },
            { label: "Sent in 30 days", value: agents.data.reduce((n, a) => n + a.sent_30d, 0), note: "Emails, with or without your yes" },
            { label: "Approved as written", value: rate(agents.data), note: "Of the drafts you decided on" },
          ]} />}
          <p className="mb-5 flex items-start gap-2.5 text-muted"><Hand className="mt-0.5 size-4 shrink-0 " aria-hidden />Prices, rate requests and money disputes always wait for a person, whatever is set here.</p>
          <div className="card">
            {agents.isPending ? <SkeletonRows rows={8} /> : agents.isError ? <ErrorState error={agents.error} retry={() => void agents.refetch()} /> : (
              <ul className="divide-y divide-line">
                {agents.data.map((a) => (
                  <AgentRow key={a.key} agent={a} owner={owner} saving={update.isPending && update.variables?.agent.key === a.key}
                    onMode={(mode) => setMode(a, mode)} onOptions={(options) => update.mutateAsync({ agent: a, patch: { options } })} />
                ))}
              </ul>
            )}
          </div>
          {!owner && <p className="mt-3 text-sm text-muted">Only an owner or admin can change these settings.</p>}
        </div>
        <Fold title="What they did"><Activity /></Fold>
      </PageBody>
      <Confirm open={promoting != null} onOpenChange={(open) => { if (!open) setPromoting(null); }} danger={false} title={`Let ${promoting?.name ?? "it"} send on its own?`} action="Let it send"
        onConfirm={() => { if (promoting) update.mutate({ agent: promoting, patch: { mode: "auto" } }); setPromoting(null); }}>
        <ul className="list-disc space-y-1.5 pl-5">
          <li>Its emails leave without waiting for you. You can still stop each one for a few seconds in Outgoing mail, under Sending.</li>
          <li>It still asks first when the address is new or the conversation has a fraud warning.</li>
          <li>You can change this back at any time.</li>
        </ul>
      </Confirm>
    </>
  );
}
