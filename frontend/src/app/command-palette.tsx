import { useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { Command } from "cmdk";
import * as D from "@radix-ui/react-dialog";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, Bot, Building2, CheckSquare, ClipboardPaste, FileSpreadsheet, FileText, Inbox, Loader2, MessageCircleQuestion, Receipt, Settings, Ship, Truck } from "lucide-react";
import { call, client, type S } from "@/api/client";
import { keys, useAction, useMe } from "@/api/hooks";
import { useDebounced } from "@/lib/use-debounced";
import { Button } from "@/ui";

const ICON = { thread: Inbox, quote: FileText, shipment: Ship, partner: Truck, customer: Building2, invoice: Receipt, customer_invoice: Receipt };
const item = "flex min-h-11 cursor-default select-none items-center gap-3 rounded-sm px-3 py-1.5 data-[selected=true]:bg-action-soft [&_svg]:size-[18px] [&_svg]:shrink-0 [&_svg]:text-muted";

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 bg-[#0a1a2a]/45 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
        <D.Content aria-describedby={undefined} className="fixed inset-x-3 top-[8vh] z-50 mx-auto max-w-2xl overflow-hidden rounded-md border border-line bg-panel shadow-pop">
          <D.Title className="sr-only">Search or ask</D.Title>
          <Palette close={() => onOpenChange(false)} />
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

function Palette({ close }: { close: () => void }) {
  const [text, setText] = useState("");
  const query = useDebounced(text.trim(), 150);
  const navigate = useNavigate();
  const ai = useMe().data?.ai_enabled;
  const go = (href: string) => { close(); navigate(href); };
  const hits = useQuery({ queryKey: ["search", query], enabled: query.length >= 2, queryFn: () => call(client.GET("/api/v1/search", { params: { query: { q: query, limit: 12 } } })), placeholderData: (previous) => previous });
  const ask = useAction({ run: (question: string) => call(client.POST("/api/v1/ask", { body: { question } })) });

  const matches = (label: string) => !text.trim() || label.toLowerCase().includes(text.trim().toLowerCase());
  const pages: [string, string, ReactNode][] = [
    ["New quote from a pasted message", "/quotes?new=1", <ClipboardPaste key="n" />],
    ["Outgoing mail", "/approvals", <CheckSquare key="o" />],
    ["Read your Excel job sheet", "/shipments?sheet=1", <FileSpreadsheet key="x" />],
    ["Invoice a customer", "/invoices/customers?new=1", <Receipt key="i" />],
    ["Reports", "/reports", <BarChart3 key="r" />],
    ["Agents", "/agents", <Bot key="a" />],
    ["Settings", "/settings", <Settings key="s" />],
  ];

  if (ask.isPending || ask.data) return <Answer question={ask.variables!} data={ask.data} go={go} back={ask.reset} />;
  return (
    <Command shouldFilter={false} label="Search or ask">
      <Command.Input autoFocus value={text} onValueChange={setText} placeholder="Search a reference, company or container, or ask a question"
        className="h-14 w-full border-b border-line bg-transparent px-5 text-lg focus-visible:ring-0" />
      <Command.List className="scroll-thin max-h-[56vh] overflow-y-auto p-2">
        {query.length >= 2 && hits.data?.map((hit) => {
          const Icon = ICON[hit.type];
          return (
            <Command.Item key={`${hit.type}${hit.id}`} value={`${hit.type}${hit.id}`} onSelect={() => go(hit.href)} className={item}>
              <Icon aria-hidden /><span className="min-w-0 flex-1"><span className="block truncate font-medium">{hit.title}</span><span className="block truncate text-sm text-muted">{hit.detail}</span></span>
            </Command.Item>
          );
        })}
        {query.length >= 2 && hits.isSuccess && !hits.data.length && !text.includes(" ") && <p className="px-3 py-4 text-muted">Nothing matches "{query}".</p>}
        {text.trim().split(/\s+/).length >= 3 && (
          <Command.Item value="ask" onSelect={() => ask.mutate(text.trim())} className={item}>
            <MessageCircleQuestion aria-hidden /><span className="min-w-0 flex-1 truncate">{ai ? "Ask" : "Look up"}: {text.trim()}</span>
          </Command.Item>
        )}
        {pages.filter(([label]) => matches(label)).map(([label, href, icon]) => <Command.Item key={href} value={href} onSelect={() => go(href)} className={item}>{icon}{label}</Command.Item>)}
      </Command.List>
    </Command>
  );
}

/** What the assistant suggests. It cannot do any of it: pressing the button is the person's own act. */
function Suggested({ actions, go }: { actions: S["AskAction"][]; go: (href: string) => void }) {
  const act = useAction({
    run: (body: S["AskAction"]) => call(client.POST("/api/v1/ask/act", { body })),
    refresh: [keys.outbox, keys.quotes, keys.shipments],
    success: (done) => done.text,
    onDone: (done) => go(done.href),
  });
  return (
    <div className="mt-4 flex flex-wrap gap-2 border-t border-line pt-4">
      {actions.map((a) => <Button key={a.label} variant="primary" className="h-auto min-h-9 max-w-full whitespace-normal py-1.5 text-left" loading={act.isPending && act.variables === a} disabled={act.isPending} onClick={() => act.mutate(a)}>{a.label}</Button>)}
    </div>
  );
}

function Answer({ question, data, go, back }: { question: string; data?: S["AskOut"]; go: (href: string) => void; back: () => void }) {
  return (
    <div className="p-5">
      <p className="font-head text-xl">{question}</p>
      {!data ? <p className="mt-3 flex items-center gap-2 text-muted" role="status"><Loader2 className="size-4 animate-spin" />Looking through your quotes, shipments and mail</p> : (
        <>
          <p className="mt-3 whitespace-pre-wrap leading-relaxed">{data.answer}</p>
          {data.sources.length > 0 && (
            <ul className="mt-4 space-y-1 border-t border-line pt-3">
              {data.sources.map((s) => <li key={s.href}><button type="button" onClick={() => go(s.href)} className="w-full truncate rounded-sm px-2 py-1.5 text-left hover:bg-action-soft"><span className="font-medium">{s.title}</span> <span className="text-sm text-muted">{s.detail}</span></button></li>)}
            </ul>
          )}
          {data.actions && data.actions.length > 0 && <Suggested actions={data.actions} go={go} />}
          <button type="button" onClick={back} className="mt-4 text-sm link">Ask something else</button>
        </>
      )}
    </div>
  );
}
