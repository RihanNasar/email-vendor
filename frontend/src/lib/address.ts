/** Someone on WhatsApp has an address too, 971501234567@whatsapp.invalid, see domain/channels.py. People never see it. */
const WHATSAPP = /^(\d{7,15})@whatsapp\.invalid$/i;

export const numberIn = (address?: string | null) => WHATSAPP.exec(address ?? "")?.[1];

/** "+971 50 123 4567 on WhatsApp", or the email address. */
export function showAddress(address: string): string {
  const number = numberIn(address);
  return number ? `+${number} on WhatsApp` : address;
}
export const showAddresses = (all: string[]) => all.map(showAddress).join(", ");

/** What somebody types for it. Only with a country code: "050 123 4567" is a different person in every country. */
export const typeAddress = (address: string) => (numberIn(address) ? `+${numberIn(address)}` : address);

export function readAddress(typed: string): string {
  const text = typed.trim().replace(/ on WhatsApp$/i, "");
  if (!/^(\+|00)[\d\s().-]+$/.test(text)) return typed.trim();
  const number = text.replace(/\(0\)/g, "").replace(/\D/g, "").replace(/^00/, "");
  return number.length >= 7 && number.length <= 15 && !number.startsWith("0") ? `${number}@whatsapp.invalid` : typed.trim();
}
