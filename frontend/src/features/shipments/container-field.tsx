import { parseContainer } from "@/lib/container";
import { cn } from "@/lib/cn";

/** Checks the number while it is typed, so a typo is caught before it reaches a terminal. */
export function ContainerHint({ value }: { value: string }) {
  const numbers = value.split(/[,;/\n]+/).map((n) => n.trim()).filter(Boolean);
  if (!numbers.length) return <span>Four letters and seven digits. Separate several with a comma.</span>;
  return (
    <span className="block space-y-0.5" aria-live="polite">
      {numbers.map((number, i) => {
        const parsed = parseContainer(number);
        const typed = number.replace(/[\s-]/g, "").length;
        const text = parsed
          ? parsed.valid ? "Check digit matches" : `Last digit should be ${parsed.expected}. Check the number again.`
          : typed < 11 ? `${11 - typed} more ${11 - typed === 1 ? "character" : "characters"}` : "Not a standard container number. It will be saved as typed.";
        return (
          <span key={i} className={cn("block", parsed?.valid && "text-clear", parsed && !parsed.valid && "text-over")}>
            {numbers.length > 1 && <span className="font-ref">{number.toUpperCase()}: </span>}{text}
          </span>
        );
      })}
    </span>
  );
}
