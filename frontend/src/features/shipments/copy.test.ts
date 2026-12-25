import { expect, it } from "vitest";
import type { S } from "@/api/client";
import { asTable } from "./copy";

it("gives one line per known field, and keeps an address on its line", () => {
  const text = asTable({ ref: "S-1", status: "booked", mode: "sea", origin: "Shanghai", pickup_address: "Gate 2\nPort Road\t5", weight_kg: 9400, booking_no: null, cutoffs: [{ code: "vgm", label: "Verified weight (VGM)", due_on: "2027-01-13", due_time: "12:00" }, { code: "cy", label: "Container at the port" }] } as unknown as S["ShipmentOut"]);
  expect(text.split("\n")).toEqual(["Reference\tS-1", "Status\tBooked", "Mode\tSea", "Origin\tShanghai", "Pickup address\tGate 2 Port Road 5", "Verified weight (VGM) cut-off\t2027-01-13 12:00", "Weight, kg\t9400"]);
});
