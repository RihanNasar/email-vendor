import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { call, client, type S } from "@/api/client";
import { keys } from "@/api/hooks";
import { fmtAgo, fmtDateTime } from "@/lib/format";
import { ErrorState, SkeletonRows, Tooltip } from "@/ui";

const PLACE: Record<string, string> = { thread: "/inbox/", quote: "/quotes/", shipment: "/shipments/", partner: "/vendors/", customer: "/customers/", invoice: "/invoices/", customer_invoice: "/invoices/customers/" };

/** One email is recorded on its conversation, quote and shipment. Here it is one thing that happened. */
function once(events: S["EventOut"][]) {
  const seen = new Set<string>();
  return [...events].sort((a, b) => b.created_at.localeCompare(a.created_at)).filter((e) => {
    const key = e.data.outbox_id ? `${e.verb} ${String(e.data.outbox_id)}` : String(e.id);
    return !seen.has(key) && seen.add(key);
  });
}

export function Activity() {
  const { data, isPending, isError, error, refetch } = useQuery({ queryKey: [...keys.agents, "activity"], queryFn: () => call(client.GET("/api/v1/agents/activity", { params: { query: { limit: 60 } } })), refetchInterval: 30_000 });
  if (isPending) return <SkeletonRows rows={6} className="-mx-4 -my-2" />;
  if (isError) return <ErrorState error={error} retry={() => void refetch()} />;
  if (!data.length) return <p className="text-sm text-muted">Nothing yet. When an agent sorts a mail, writes a draft or sends a reminder, it is listed here.</p>;
  return (
    <ol className="space-y-3">
      {once(data).slice(0, 30).map((e) => {
        const place = PLACE[e.entity_type];
        return (
          <li key={e.id} className="text-sm">
            <p className="break-words">{place ? <Link to={`${place}${e.entity_id}`} className="rounded-sm hover:link">{e.text}</Link> : e.text}</p>
            <p className="text-xs text-muted">{e.actor_name}, <Tooltip content={fmtDateTime(e.created_at)}><time dateTime={e.created_at}>{fmtAgo(e.created_at)}</time></Tooltip></p>
          </li>
        );
      })}
    </ol>
  );
}
