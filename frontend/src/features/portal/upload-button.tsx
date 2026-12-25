import type { ReactNode } from "react";
import { Loader2 } from "lucide-react";
import { buttonClass } from "@/ui";

/** Opens the camera or the file list on a phone. A label around the input, so it works without any script tricks. */
export function UploadButton({ children, icon, busy, onFile, variant = "secondary", accept = "image/*,application/pdf", label }: {
  children: ReactNode; icon?: ReactNode; busy?: boolean; onFile: (file: File) => void; variant?: "primary" | "secondary"; accept?: string; label?: string;
}) {
  return (
    <label className={buttonClass(variant, "lg", `relative cursor-pointer has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-action has-[:focus-visible]:ring-offset-2 ${busy ? "pointer-events-none opacity-60" : ""}`)}>
      {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : icon}
      {children}
      <input type="file" accept={accept} disabled={busy} aria-label={label} className="absolute inset-0 cursor-pointer opacity-0 file:cursor-pointer"
        onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; if (file) onFile(file); }} />
    </label>
  );
}
