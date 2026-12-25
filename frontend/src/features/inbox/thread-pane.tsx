import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { call, client } from "@/api/client";
import { keys, useAction, useCan } from "@/api/hooks";
import { useShortcuts } from "@/lib/shortcuts";
import { Drawer, ErrorState, Skeleton } from "@/ui";
import type { ComposerHandle } from "./composer";
import { ContextPanel } from "./context-panel";
import { Conversation, messageWith } from "./conversation";
import type { Pop } from "./conversation-header";
import type { Evidence } from "./html-body";
import { LinkDialog } from "./link-dialog";
import { isMissing, usePatchThreads, useThread, type Patch, type Thread } from "./use-inbox";
import { usePanel } from "./use-panel";

interface Props {
  id: number;
  /** `leave` means this conversation is finished with, so show the next one. */
  onPatch: (patch: Patch, said?: string, leave?: boolean) => void;
  onBack?: () => void;
  /** Room for the quote, shipment and contact beside it. Otherwise they open in a drawer. */
  side?: boolean;
  shortcuts?: boolean;
}

/** One conversation with everything you can do to it. The inbox and Today both show this. */
export function ThreadPane({ id, onPatch, onBack, side = false, shortcuts = true }: Props) {
  const navigate = useNavigate();
  const canEdit = useCan("mail");
  const thread = useThread(id);
  const data = thread.data;
  const { mutate: patchThreads } = usePatchThreads();
  const [pop, setPop] = useState<Pop>(null);
  const [linking, setLinking] = useState(false);
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const panel = usePanel(side);
  const composer = useRef<ComposerHandle>(null);

  // Opening it is reading it. A new message on an open conversation counts too.
  const read = useRef("");
  useEffect(() => {
    if (!data) return;
    const mark = `${data.id} ${data.last_message_at}`;
    if (read.current === mark) return;
    read.current = mark;
    if (data.unread && canEdit) patchThreads({ ids: [data.id], patch: { unread: false } });
  }, [data, canEdit, patchThreads]);

  const startQuote = useAction({
    run: () => call(client.POST("/api/v1/threads/{thread_id}/quote", { params: { path: { thread_id: id } } })),
    refresh: [keys.threads, keys.quotes],
    onDone: (quote) => navigate(`/quotes/${quote.id}`),
  });
  const reprocess = useAction({
    run: () => call(client.POST("/api/v1/threads/{thread_id}/reprocess", { params: { path: { thread_id: id } } })),
    refresh: [keys.threads],
    success: "Read again. The summary and sorting are up to date.",
  });
  const quote = () => { if (data?.quote) navigate(`/quotes/${data.quote.id}`); else if (canEdit && !startQuote.isPending) startQuote.mutate(); };
  const showEvidence = (t: Thread, text: string) => {
    if (messageWith(t, text) == null) { toast("Those words are not in this conversation. They may come from an attachment."); return; }
    panel.closeDrawer();
    setEvidence((e) => ({ text, n: (e?.n ?? 0) + 1 }));
  };

  const ready = Boolean(data && canEdit);
  useShortcuts({
    r: () => composer.current?.reply(),
    c: () => composer.current?.note(),
    e: ready && data?.state !== "done" ? () => onPatch({ state: "done" }, "Marked done", true) : undefined,
    h: ready && (data?.state === "open" || data?.state === "waiting") ? () => setPop("snooze") : undefined,
    a: ready ? () => setPop("assign") : undefined,
    q: data ? quote : undefined,
  }, shortcuts);

  if (thread.isPending) return <Loading />;
  if (!data) return <ErrorState error={isMissing(thread.error) ? new Error("This conversation does not exist any more.") : thread.error!} retry={isMissing(thread.error) ? undefined : () => void thread.refetch()} />;
  const context = <ContextPanel thread={data} startingQuote={startQuote.isPending} onStartQuote={quote} onLink={() => { panel.closeDrawer(); setLinking(true); }} onEvidence={(text) => showEvidence(data, text)} />;
  return (
    <div className="flex h-full min-w-0">
      <div className="min-w-0 flex-1">
        <Conversation key={data.id} thread={data} evidence={evidence} composer={composer} pop={pop} setPop={setPop}
          onPatch={onPatch} onBack={onBack} onPanel={panel.toggle} onReprocess={() => reprocess.mutate()} onLink={() => setLinking(true)} />
      </div>
      {panel.wide && panel.shown && (
        <aside aria-label="Quote, shipment and contact" className="scroll-thin w-[300px] shrink-0 overflow-y-auto border-l border-line min-[1440px]:w-[340px]">{context}</aside>
      )}
      {!panel.wide && <Drawer open={panel.drawer} onOpenChange={(open) => { if (!open) panel.closeDrawer(); }} title="About this conversation"><div className="-m-5">{context}</div></Drawer>}
      <LinkDialog open={linking} onOpenChange={setLinking} onPick={(values, said) => patchThreads({ ids: [id], patch: values }, { onSuccess: () => { toast.success(said); } })} />
    </div>
  );
}

const Loading = () => (
  <div role="status" aria-label="Loading conversation">
    <div className="h-14 border-b border-line" />
    <div className="space-y-2.5 px-4 pb-3.5 pt-5 md:px-6"><Skeleton className="h-6 w-2/3" /><Skeleton className="h-4 w-40" /></div>
    <div className="space-y-3 px-4 py-4 md:px-6"><Skeleton className="h-4 w-48" /><Skeleton className="h-4 w-full" /><Skeleton className="h-4 w-5/6" /><Skeleton className="h-4 w-3/5" /></div>
  </div>
);
