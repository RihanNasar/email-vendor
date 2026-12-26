import type { S } from "@/api/client";
import { API_BASE } from "@/api/client";
import { Checkbox, CopyButton, Field, Fold, Input, Select } from "@/ui";

type Saved = S["ConnectionOut"];
export type Bridge = Pick<S["ConnectionPatch"], "username" | "password" | "enterprise" | "server" | "company" | "target" | "event_codes" | "client" | "company_code" | "gl_account" | "cost_center" | "tax_code" | "post">;
type Step = keyof NonNullable<Bridge["event_codes"]>;
const STEPS: [Step, string][] = [["picked_up", "Picked up"], ["departed", "Departed"], ["arrived", "Arrived"], ["customs_cleared", "Customs cleared"], ["out_for_delivery", "Out for delivery"], ["delivered", "Delivered"], ["problem", "A problem"]];

export function bridgeOf(saved?: Saved): Bridge {
  if (!saved || (saved.kind !== "cargowise" && saved.kind !== "sap")) return saved ? {} : { post: false };
  const { enterprise, server, company, client, company_code, gl_account, cost_center, tax_code, post } = saved;
  return { enterprise, server, company, target: saved.target as Bridge["target"], event_codes: saved.event_codes as Bridge["event_codes"], client, company_code, gl_account, cost_center, tax_code, post };
}

interface Props { kind: "cargowise" | "sap" | string; saved?: Saved; value: Bridge; onChange: (patch: Partial<Bridge>) => void; url: { value: string; onChange: (e: { target: { value: string } }) => void } }

export function BridgeFields({ kind, saved, value: v, onChange, url }: Props) {
  const kept = saved ? "Saved. Leave empty to keep it" : undefined;
  const text = (key: Exclude<keyof Bridge, "event_codes" | "post" | "target">, upper = false) => ({ value: v[key] ?? "", autoCapitalize: "none", spellCheck: false, onChange: (e: { target: { value: string } }) => onChange({ [key]: upper ? e.target.value.toUpperCase() : e.target.value }) });
  const cw = kind === "cargowise";
  const inbound = `${API_BASE || window.location.origin}/api/v1/system/cargowise`;
  return (
    <>
      <Field label={cw ? "eAdaptor address" : "Address of your SAP system"} hint={saved?.host ? `Now at ${saved.host}. Leave empty to keep it.` : cw ? "The HTTP address of your inbound eAdaptor. Your CargoWise administrator has it." : "S/4HANA, the part before /sap. It has to be reachable from the internet, over https."}><Input {...url} inputMode="url" autoCapitalize="none" spellCheck={false} placeholder="https://" /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="User name"><Input {...text("username")} autoComplete="off" placeholder={kept} /></Field>
        <Field label="Password"><Input {...text("password")} type="password" autoComplete="new-password" placeholder={kept} /></Field>
      </div>
      {cw ? (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Enterprise ID" optional><Input {...text("enterprise", true)} className="font-ref" placeholder="ACM" /></Field>
            <Field label="Server ID" optional><Input {...text("server", true)} className="font-ref" placeholder="PRD" /></Field>
            <Field label="Company code" optional><Input {...text("company", true)} className="font-ref" placeholder="DXB" /></Field>
          </div>
          <Field label="Your shipments here are its"><Select value={v.target ?? "ForwardingShipment"} onChange={(e) => onChange({ target: e.target.value as Bridge["target"] })}><option value="ForwardingShipment">Forwarding shipments</option><option value="ForwardingConsol">Consols</option><option value="CustomsDeclaration">Customs declarations</option></Select></Field>
          <Fold title="Event codes" note="DEP, ARV">
            <p className="mb-3 max-w-prose text-sm text-muted">Every company sets up its own codes in CargoWise. A step without a code is not sent.</p>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {STEPS.map(([step, label]) => <Field key={step} label={label}><Input className="font-ref" maxLength={3} placeholder={step === "departed" ? "DEP" : step === "arrived" ? "ARV" : ""} value={v.event_codes?.[step] ?? ""} onChange={(e) => onChange({ event_codes: { ...v.event_codes, [step]: e.target.value.toUpperCase() } })} /></Field>)}
            </div>
          </Fold>
          <div className="rounded bg-sunken px-4 py-3 text-sm">
            <p className="font-medium">So that CargoWise can tell us too</p>
            <p className="mt-1">Point its outbound eAdaptor to the address below. Any user name will do; the password is a key you make further down this page, one that may change shipments.</p>
            <p className="mt-2 break-all font-ref">{inbound}</p>
            <div className="mt-2"><CopyButton text={inbound} label="Copy address">Copy address</CopyButton></div>
          </div>
        </>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Company code"><Input {...text("company_code", true)} maxLength={4} className="font-ref" placeholder="1010" /></Field>
            <Field label="G/L account" hint="Where freight costs go"><Input {...text("gl_account")} maxLength={10} className="font-ref" /></Field>
            <Field label="Cost centre" optional><Input {...text("cost_center", true)} maxLength={10} className="font-ref" /></Field>
            <Field label="Tax code" optional hint="With one, SAP works out the tax"><Input {...text("tax_code", true)} maxLength={2} className="font-ref" /></Field>
            <Field label="Client" optional hint="Only when you have several"><Input {...text("client")} maxLength={3} inputMode="numeric" className="font-ref" /></Field>
          </div>
          <Checkbox label="Post bills at once, instead of parking them for somebody to post in SAP" checked={v.post ?? false} onCheckedChange={(on) => onChange({ post: on === true })} />
          <p className="max-w-prose text-sm text-muted">Bills go to SAP when somebody approves them here. Each vendor needs its SAP number, on the vendor's page.</p>
        </>
      )}
    </>
  );
}
