# Design guide

People work in this eight hours a day, on a desktop, between phone calls. They also check it on a phone at a
terminal gate. It should feel like good equipment: clear, quick, hard to misuse.

**The idea.** The look comes from nautical charts: pale sea blue, buff land, black type, and magenta for the marks that
matter to whoever is steering. The chart is not decoration. Anything that travels shows its lane on it (`src/map`), and
a shipment moves along the lane as its dates pass. The position is worked out from dates, so say so wherever it could
be read as live.

**The workflow.** *Today* is the front door. It holds one list, in order: late, ready to send, coming up, no rush.
Opening a job shows it beside the list, whole, so it can be finished there; the next one follows. Do not make people
visit five pages to clear their morning. A page puts the decision of the moment first (the offers to choose from, the
price to send) and the facts beside it.

**Colour has a job.**
- `hull` / `sea` (sea blue): the frame, page heads, and the selected row. It carries no meaning of its own.
- `action` magenta: the primary button, the route on a map, "today" on a plan. One primary button per view.
- `flag` yellow: a person must act. `over` red-orange: late, failed, on hold, or costing money.
- `clear` green: verified, delivered, paid. `transit` blue: moving, and the marks in charts.
- Never colour alone: always a word next to it. Links are ink with an underline (`.link`).

**Trust.** Values AI read and nobody confirmed sit in a **dashed box**. Checked values stand plain, or in a solid box
where a box is needed (`TrustBox`, `ContainerNo` in `src/ui/freight.tsx`). Dashes mean nothing else.

**Type.** One family, Archivo. Titles and big numbers use its wider, heavier cut (`font-head`). Sentence case
everywhere. No all-caps labels, no small line above a heading.

**Layout.** The main column is open: a strong rule on top (`Panel`, `.sheet`), then rows and thin lines, with text
starting where the rule starts. What stands beside it goes in one tinted block (`Aside`). No boxes in boxes, no coloured
bar down the side of a row, no shadows except on things that float. Page heads are `PageHeader`, or `LaneHeader` when
there is a route. Quote and shipment pages also open inside Today, so size them with container queries (`@3xl:`), not
screen width.

**Words.** Plain and short. Say what happened and what to do next. Buttons name the action ("Send quote", not
"Submit"). Errors come from the server ready to show. No exclamation marks, no emojis, no em dashes. Say "vendor"
in the UI (the API says "partner"), and "Outgoing mail" for the page at `/approvals`.

**States.** Every screen handles: loading (skeleton shaped like the content), empty (why, and the next step),
no matches (a way to clear the filter), error (retry), and view-only users (`useCan()` hides or disables edits).

**Sending mail.** Anything queued shows `useSendToast()` with Undo. Drafts that need approval say so.

**Phone.** One pane at a time, tables become lists, the main action stays within reach. 44px targets on touch. No
sideways page scroll at 360px. Only wrap a genuinely wide table in its own scroll area.

**Code.** Use `src/ui` before writing markup. Types from `S["..."]`. Server state in TanStack Query with `keys`;
changes through `useAction`. Filters and tabs live in the URL. Keep a file under ~350 lines; split by part of the screen.
