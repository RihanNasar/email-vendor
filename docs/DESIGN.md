# Design guide

People work in this eight hours a day, on a desktop, between phone calls. They also check it on a phone at a
terminal gate. It should feel like good equipment: clear, quick, hard to misuse.

**The idea.** Every shipping container carries a check digit painted in a box: proof that the number was verified.
We use the same mark for trust. A **solid box** means a person or a rule checked the value. A **dashed box** means AI
read it and nobody has confirmed it. (`TrustBox`, `ContainerNo` in `src/ui/freight.tsx`.)

**Colour has a job.**
- `flag` (placard yellow): a person must act. Nothing else is ever yellow.
- `over` red: late, failed, or costing money. `clear` green: verified, delivered, paid. `transit` blue: moving.
- `action` teal: buttons, links, selection. One primary button per view.
- Never colour alone: always a word next to it.

**Type.** Barlow Condensed for titles and big numbers. IBM Plex Sans for everything else. B612 Mono only for
reference and container numbers (`Ref`, `ContainerNo`). Sentence case everywhere. No all-caps labels.

**Layout.** Flat panels with ruled lines, 3px corners, no shadows except on things that float. Don't put panels inside
panels. Don't give everything a card: rows and rules carry most screens. Dense, but 44px targets on touch.

**Words.** Plain and short. Say what happened and what to do next. Buttons name the action ("Send quote", not
"Submit"). Errors come from the server ready to show. No exclamation marks, no emojis, no em dashes. Say "vendor"
in the UI (the API says "partner").

**States.** Every screen handles: loading (skeleton shaped like the content), empty (why, and the next step),
no matches (a way to clear the filter), error (retry), and view-only users (`useCanEdit()` hides or disables edits).

**Sending mail.** Anything queued shows `useSendToast()` with Undo. Drafts that need approval say so.

**Phone.** One pane at a time, tables become lists, the main action stays within reach. No sideways page scroll at 360px.
Only wrap a genuinely wide table in its own scroll area.

**Code.** Use `src/ui` before writing markup. Types from `S["..."]`. Server state in TanStack Query with `keys`;
changes through `useAction`. Filters and tabs live in the URL. Keep a file under ~350 lines; split by part of the screen.
