import { useState } from "react";
import { Hand } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useCan } from "@/api/hooks";
import { useAgents } from "@/features/approvals/use-outbox";
import { Confirm, ErrorState, PageBody, PageHeader, Panel, SkeletonRows } from "@/ui";
import { Activity } from "./activity";
import { AgentRow } from "./agent-row";

type Agent = S["AgentOut"];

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
      <PageHeader title="Agents" meta={<span>They read, draft and remind. You decide how far each one may go.{pending > 0 && ` ${pending} ${pending === 1 ? "draft is" : "drafts are"} waiting for you now.`}</span>} />
      <PageBody className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0">
          <p className="mb-4 flex items-start gap-2.5 text-ink"><Hand className="mt-0.5 size-4 shrink-0 text-flag-text" aria-hidden />Prices, rate requests and money disputes always wait for a person, whatever is set here.</p>
          <div className="rounded border border-line bg-panel">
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
        <Panel title="What they did"><Activity /></Panel>
      </PageBody>
      <Confirm open={promoting != null} onOpenChange={(open) => { if (!open) setPromoting(null); }} danger={false} title={`Let ${promoting?.name ?? "it"} send on its own?`} action="Let it send"
        onConfirm={() => { if (promoting) update.mutate({ agent: promoting, patch: { mode: "auto" } }); setPromoting(null); }}>
        <ul className="list-disc space-y-1.5 pl-5">
          <li>Its emails leave without waiting for you. You can still stop each one for a few seconds in Approvals, under Sending.</li>
          <li>It still asks first when the address is new or the conversation has a fraud warning.</li>
          <li>You can change this back at any time.</li>
        </ul>
      </Confirm>
    </>
  );
}
