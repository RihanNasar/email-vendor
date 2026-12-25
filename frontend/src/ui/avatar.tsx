import { Bot, Building2, Settings2, Truck } from "lucide-react";
import { cn } from "@/lib/cn";
import { Tooltip } from "./overlay";

const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("");

export function Avatar({ name, size = 24, className }: { name: string; size?: number; className?: string }) {
  return (
    <Tooltip content={name}>
      <span style={{ width: size, height: size, fontSize: size * 0.42 }} className={cn("inline-grid shrink-0 place-items-center rounded-full bg-hull font-medium text-hull-ink", className)}>
        <span aria-hidden>{initials(name) || "?"}</span>
        <span className="sr-only">{name}</span>
      </span>
    </Tooltip>
  );
}

/** Who did something in the history: a person, an agent, a vendor, a customer, or the system. */
export function ActorMark({ type, name }: { type: "user" | "agent" | "partner" | "customer" | "system"; name: string }) {
  if (type === "user") return <Avatar name={name} size={22} />;
  const Icon = { agent: Bot, partner: Truck, customer: Building2, system: Settings2 }[type];
  return (
    <span className={cn("inline-grid size-[22px] shrink-0 place-items-center", type === "agent" ? "border border-dashed border-edge text-action" : "text-muted")}>
      <Icon className="size-3.5" aria-label={name} />
    </span>
  );
}
