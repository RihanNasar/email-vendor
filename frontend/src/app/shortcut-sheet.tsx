import { Dialog, Kbd } from "@/ui";

const GROUPS: { title: string; keys: [string[], string][] }[] = [
  { title: "Anywhere", keys: [[["Ctrl", "K"], "Search or ask"], [["/"], "Search or ask"], [["1"], "Desk"], [["2"], "Inbox"], [["3"], "Approvals"], [["4"], "Quotes"], [["5"], "Shipments"], [["6"], "Invoices"], [["7"], "Vendors"], [["8"], "Customers"], [["?"], "This list"]] },
  { title: "Inbox", keys: [[["J"], "Next conversation"], [["K"], "Previous conversation"], [["R"], "Reply"], [["C"], "Internal note"], [["E"], "Mark done"], [["H"], "Snooze"], [["A"], "Assign"], [["Q"], "Start or open the quote"], [["X"], "Select"]] },
  { title: "Approvals", keys: [[["J"], "Next draft"], [["K"], "Previous draft"], [["Y"], "Approve and send"], [["E"], "Edit"], [["N"], "Dismiss"]] },
];

export function ShortcutSheet({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Keyboard shortcuts" description="You can turn single-key shortcuts off in Settings, My account." size="lg">
      <div className="grid gap-x-10 gap-y-6 md:grid-cols-3">
        {GROUPS.map((g) => (
          <section key={g.title}>
            <h3 className="mb-2 text-lg">{g.title}</h3>
            <dl className="space-y-1.5">
              {g.keys.map(([combo, what]) => (
                <div key={what + combo.join()} className="flex items-center justify-between gap-3">
                  <dt>{what}</dt>
                  <dd className="flex gap-1">{combo.map((k) => <Kbd key={k}>{k}</Kbd>)}</dd>
                </div>
              ))}
            </dl>
          </section>
        ))}
      </div>
    </Dialog>
  );
}
