# Design guide

People work in this eight hours a day, on a desktop, between phone calls. They also check it on a phone at a
terminal gate. It should feel like good equipment: clear, quick, hard to misuse.

**The idea.** White space does the work, but no page is empty. The ground is a white one shade above Cloud Dancer (Pantone
11-4201), which is kept for what is sunk into it. Pure white sheets (`.card`, `.relief`) lie on top with a soft shadow; ink is
the only strong colour. A list lies on a sheet. A page with nothing on it yet shows what it will look like (`Empty` with
`example`). *Today* has the work on the left and how things stand on the right (`desk/glance.tsx`).

**One thing at a time.** Each page puts one thing in front, on the raised white surface (`.relief`): the late jobs, the
offers to choose from, the price to send. Everything else is one line that says how it stands and opens on request
(`Fold`). *Today* shows five jobs at most; opening one gives it the whole screen, and the next follows.

**How much to show.** A list row answers three questions: who or where, what to do, by when. No more than five columns.
A list opens with four figures (`Figures`), counted from the data on the page. Filters used now and then live behind one button. Leaving something out is fine only
when it is one click away, and never for fraud warnings, holds, lateness or money that is wrong.

**Colour has a job.**
- `ground`, `panel`, `sunken`: three whites. Selected and hovered rows use them, not a colour.
- `action` (ink): the primary button. One per view.
- `flag` ochre: a person must act. `over` clay: late, failed, on hold, or costing money. `clear` green: verified, paid.
- Only `flag` and `over` tags are tinted; other states are plain words. Never colour alone. Links are ink, underlined.
- White is the default, whatever the device is set to. Dark is there for whoever chooses it, and turns it around.

**Maps** (`src/map`) are white relief with one thin line, shown only where something moves: a shipment, the shipments
map, the customer's tracking page, sign-in. Positions are worked out from dates, so say so where it could read as live.

**The website** has three live scenes of white clay (`docs/scenes`), and examples made of the app's own pieces. It is
always white, whatever is chosen in the app. It lets people do things instead of reading lists: the crane (`quay.tsx`,
`desk.tsx`), the clock (`day.tsx`), the tags and the printer (`faq.tsx`), one job from hello to paid (`voyage.tsx`), the wrong line (`game.tsx`), the telegraph (`crew.tsx`) and what you work with
(`connects.tsx`). Everything else is behind ten doors (`everything.tsx`). All of it is what the app does today: change it with the
app. Everything works with the keyboard, and without the 3D. Its head (`head.tsx`) is one plain
sentence whose dark words are the menu: no box, no line, no button, nothing that moves. On a phone the sentence opens to the
whole screen (`sentence.tsx`), with small working things between its words. Slide over it, and let go on a place.
The single red box is the one bill line that is wrong; red is not used as decoration. They fade into the ground.

**Trust.** Values AI read and nobody confirmed sit in a **dashed box**. Checked values stand plain, or in a solid box
where a box is needed (`TrustBox`, `ContainerNo` in `src/ui/freight.tsx`). Dashes mean nothing else.

**Type.** One family, Host Grotesk. Titles (`font-head`) are larger, not heavier. Sentence case everywhere. No all-caps
labels, no small line above a heading.

**Layout.** 1280px for Today and lists, 920px for a quote or shipment. All ten places are in the bar at the top from 1400px on,
and the line under it (`app/status-strip.tsx`) says how things stand on every page.
The place you are on is our mark: an ink flag on a mast that stands on the bar's line and moves to where you go
(`app/top-nav.tsx`). It is the only ink on the bar, so *New* is white. Counts there are ochre, because a person must act.
Thin lines between rows, no boxes in boxes, no bars down the side of a row. Heads are `PageHeader` or `LaneHeader`.
Quote and shipment pages also open inside Today, so size them with container queries, not screen width.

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
