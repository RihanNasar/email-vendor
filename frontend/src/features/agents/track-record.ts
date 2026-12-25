import type { S } from "@/api/client";
import { plural } from "@/lib/format";

/** What the last 30 days say about an agent, in words, and whether it has earned a freer hand. */
export function trackRecord(a: Pick<S["AgentOut"], "mode" | "allowed_modes" | "sent_30d" | "approved_unedited_30d" | "approved_edited_30d" | "dismissed_30d">): { text: string | null; promote: boolean } {
  const clean = a.approved_unedited_30d;
  const corrected = a.approved_edited_30d + a.dismissed_30d;
  const judged = clean + corrected;
  const promote = a.mode === "ask" && a.allowed_modes.includes("auto") && clean >= 10 && corrected <= judged * 0.1;
  if (a.mode === "auto" && a.sent_30d > 0 && judged === 0) return { text: `Sent ${plural(a.sent_30d, "email")} in 30 days`, promote };
  if (!judged) return { text: null, promote };
  if (!corrected) return { text: clean === 1 ? "You approved the last one without changes" : `You approved the last ${clean} without changes`, promote };
  const rest = [a.approved_edited_30d && `edited ${a.approved_edited_30d}`, a.dismissed_30d && `dismissed ${a.dismissed_30d}`].filter(Boolean).join(" and ");
  return { text: clean ? `In 30 days you approved ${clean} of ${judged} without changes, ${rest}` : `In 30 days you ${rest}`, promote };
}
