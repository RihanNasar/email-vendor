/** The sixteen agents, sorted by how far each may go. Follows backend/app/automation/registry.py. */
const CREW: { title: string; text: string; who: [string, string][] }[] = [
  { title: "Work quietly", text: "They read, watch and prepare. They never write to anyone.", who: [
    ["Triage", "sorts every email and reads the details out"], ["Rate finder", "prices requests from your contract rates"], ["Carrier tracking", "asks the lines where the cargo is"],
    ["Disruption watch", "spots a sick driver or a missed ship in the mail"], ["Free-time watch", "counts the days to demurrage"],
  ] },
  { title: "Always ask you", text: "Prices and money. No setting lets them send alone.", who: [
    ["Rate buyer", "picks vendors for a lane and writes to them"], ["Price builder", "compares the offers and writes the quote"], ["Invoice auditor", "writes the query when a bill is wrong"],
  ] },
  { title: "Ask, until you trust them", text: "Set each one to ask first or to send by itself, with time to undo.", who: [
    ["Intake", "asks the customer for what is missing"], ["Rate chaser", "reminds vendors who have not answered"], ["Quote follow-up", "checks in on quotes gone quiet"], ["Status responder", "answers \"where is it?\""],
    ["Customer updates", "tells them before they ask"], ["Cut-off watch", "gets the papers in on time"], ["Document chaser", "asks for what customs needs"], ["Vendor chaser", "asks for late steps and missing proof"],
  ] },
];

export const CREW_SIZE = CREW.reduce((n, g) => n + g.who.length, 0);

export const Crew = () => (
  <div className="grid gap-x-10 gap-y-14 lg:grid-cols-[1fr_1fr_1.5fr]">
    {CREW.map((g, i) => (
      <section key={g.title} aria-label={g.title}>
        <h3 className="text-2xl">{g.title}</h3>
        <p className="mt-2 max-w-[34ch] text-muted lg:min-h-[4.5rem]">{g.text}</p>
        <ul className={`mt-5 grid gap-x-10 border-t border-line ${i === 2 ? "sm:grid-cols-2" : ""}`}>
          {g.who.map(([name, does]) => <li key={name} className="border-b border-line py-3.5"><span className="block font-medium">{name}</span><span className="block text-muted">{does}</span></li>)}
        </ul>
      </section>
    ))}
  </div>
);
