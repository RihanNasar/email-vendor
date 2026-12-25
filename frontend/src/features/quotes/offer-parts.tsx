import { Check, TriangleAlert, Zap, CircleDollarSign, Star } from "lucide-react";
import { cn } from "@/lib/cn";
import { fmtDate, fmtMoney } from "@/lib/format";
import { Button, Tag, Tooltip } from "@/ui";
import type { Offer, Quote } from "./hooks";

export interface OffersProps {
  quote: Quote;
  editable: boolean;
  chosen: number | null;
  onChoose: (offer: Offer) => void;
  onOpen: (offer: Offer) => void;
}

const SOURCE: Record<Offer["source"], string> = { portal: "Filled in by them", email: "From their email", user: "Added by us", sheet: "From their rate sheet" };
export const sourceText = (o: Offer) => (o.needs_review ? "Read by AI from their email" : SOURCE[o.source]);

export function OfferTags({ offer }: { offer: Offer }) {
  const has = (tag: Offer["tags"][number]) => offer.tags.includes(tag);
  return (
    <>
      {has("recommended") && <Tooltip content={offer.tag_reason}><span tabIndex={offer.tag_reason ? 0 : undefined} className="inline-flex rounded-sm"><Tag tone="action" icon={<Star />}>Recommended</Tag></span></Tooltip>}
      {has("cheapest") && <Tag tone="clear" icon={<CircleDollarSign />}>Cheapest</Tag>}
      {has("fastest") && <Tag tone="transit" icon={<Zap />}>Fastest</Tag>}
      {has("expired") && <Tag tone="over" icon={<TriangleAlert />}>Expired</Tag>}
      {has("expires_before_ready") && !has("expired") && <Tag tone="over" icon={<TriangleAlert />}>Ends before cargo is ready</Tag>}
    </>
  );
}

export const validText = (offer: Offer) => (offer.valid_until ? fmtDate(offer.valid_until) : null);

export function BaseTotal({ offer, base }: { offer: Offer; base: string }) {
  if (offer.currency === base) return null;
  if (offer.total_base == null) return <span className="text-sm text-flag-text">No {offer.currency} exchange rate</span>;
  return <span className="num text-sm text-muted">{fmtMoney(offer.total, offer.currency)}</span>;
}

export function OfferActions({ offer, chosen, editable, onChoose, onOpen, size = "md", className }: { offer: Offer; size?: "sm" | "md"; className?: string } & Omit<OffersProps, "quote">) {
  const on = chosen === offer.id;
  if (!editable) return on ? <Tag tone="action">Chosen</Tag> : null;
  if (offer.needs_review) return <Button size={size} variant="secondary" className={className} onClick={() => onOpen(offer)}>Check this offer</Button>;
  return (
    <Button size={size} variant={!on && chosen == null && offer.tags.includes("recommended") ? "primary" : "secondary"} aria-pressed={on} className={cn(on && "border-ink", className)} aria-label={`${on ? "Pricing from" : "Use"} the offer from ${offer.partner.company}`} onClick={() => onChoose(offer)}>
      {on ? <><Check className="size-4" aria-hidden />In use</> : "Use this offer"}
    </Button>
  );
}
