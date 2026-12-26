import { describe, expect, it } from "vitest";
import { readAddress, showAddress, typeAddress } from "./address";

describe("addresses", () => {
  it("shows a number as a number", () => {
    expect(showAddress("971501234567@whatsapp.invalid")).toBe("+971501234567 on WhatsApp");
    expect(showAddress("a@b.com")).toBe("a@b.com");
  });
  it("reads what people type", () => {
    for (const typed of ["+971 50 123 4567", "00971501234567", "+971 (0)50-123-4567", "+971501234567 on WhatsApp"]) expect(readAddress(typed)).toBe("971501234567@whatsapp.invalid");
    for (const typed of ["050 123 4567", "a@b.com", "+12"]) expect(readAddress(typed)).toBe(typed);
    expect(readAddress(typeAddress("971501234567@whatsapp.invalid"))).toBe("971501234567@whatsapp.invalid");
  });
});
