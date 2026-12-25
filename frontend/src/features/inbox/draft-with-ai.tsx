import { useState } from "react";
import { toast } from "sonner";
import { Bot } from "lucide-react";
import { call, client } from "@/api/client";
import { useAction } from "@/api/hooks";
import { Button, Popover, Textarea } from "@/ui";
import type { Thread } from "./use-inbox";

const IDEAS: Partial<Record<Thread["category"], string[]>> = {
  quote_request: ["We are getting rates, answer by tomorrow", "Ask for weight and dimensions"],
  customs: ["Ask for the commercial invoice", "We can clear this, list the documents"],
  status_check: ["Give the latest status", "We are checking with the carrier"],
  rate_reply: ["Thank them, we will confirm soon", "Ask if they can do better on price"],
  invoice: ["Ask what the extra charge is for", "Confirm we received it"],
  document: ["Thank them, documents received", "Ask for the missing document"],
};

/** Writes into the reply box. Nothing is sent: the person reads it first. */
export function DraftWithAi({ thread, onDraft, hasText, disabled }: { thread: Thread; onDraft: (body: string) => void; hasText: boolean; disabled?: boolean }) {
  const [open, setOpen] = useState(false);
  const [instruction, setInstruction] = useState("");
  const draft = useAction({
    run: (text: string) => call(client.POST("/api/v1/threads/{thread_id}/draft", { params: { path: { thread_id: thread.id } }, body: { instruction: text } })),
    onDone: (result) => {
      setOpen(false);
      setInstruction("");
      onDraft(result.body);
      if (!result.ai) toast("Built from standard wording, because no AI key is set.");
    },
  });
  const write = (text = instruction.trim()) => { if (!draft.isPending) draft.mutate(text); };
  return (
    <Popover open={open} onOpenChange={setOpen} className="w-[min(340px,calc(100vw-1.5rem))]" trigger={<Button variant="ghost" className="px-2.5" loading={draft.isPending} disabled={disabled} icon={<Bot className="size-4" />}>Draft with AI</Button>}>
      <label className="block text-sm font-medium" htmlFor="draft-instruction">What should it say?</label>
      <Textarea id="draft-instruction" rows={2} className="mt-1.5 resize-none" value={instruction} placeholder="Optional. For example: yes to the rate, ask when it can load"
        onChange={(e) => setInstruction(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.stopPropagation(); write(); } }} />
      <div className="mt-2 flex flex-wrap gap-1.5">
        {(IDEAS[thread.category] ?? ["Say yes", "Ask for more time"]).map((idea) => <button key={idea} type="button" onClick={() => setInstruction(idea)} className="rounded-sm border border-line px-2 py-1 text-left text-sm text-muted hover:border-edge hover:text-ink">{idea}</button>)}
      </div>
      <div className="mt-3 flex items-center gap-3">
        <Button variant="primary" loading={draft.isPending} onClick={() => write()}>Write draft</Button>
        <span className="text-xs text-muted">{hasText ? "Replaces your text. You can undo that." : "You read it before it is sent."}</span>
      </div>
    </Popover>
  );
}
