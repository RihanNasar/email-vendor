/** ISO 6346: four letters, six digits and a check digit worked out from the rest. */

const LETTERS = new Map<string, number>();
{
  let value = 10;
  for (const letter of "ABCDEFGHIJKLMNOPQRSTUVWXYZ") {
    if (value % 11 === 0) value += 1;
    LETTERS.set(letter, value++);
  }
}

export interface ContainerNumber {
  owner: string;
  serial: string;
  digit: string;
  expected: string;
  valid: boolean;
}

/** null when the text is not shaped like a container number. */
export function parseContainer(text: string): ContainerNumber | null {
  const match = /^([A-Z]{4})(\d{6})(\d)$/.exec(text.toUpperCase().replace(/[\s-]/g, ""));
  if (!match) return null;
  const [, owner, serial, digit] = match;
  const sum = [...owner, ...serial].reduce((total, c, i) => total + (LETTERS.get(c) ?? Number(c)) * 2 ** i, 0);
  const expected = String((sum % 11) % 10);
  return { owner, serial, digit, expected, valid: expected === digit };
}
