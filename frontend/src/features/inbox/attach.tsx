import { useRef, type RefObject } from "react";
import { FileText, Paperclip, X } from "lucide-react";
import { call, client, form, type S } from "@/api/client";
import { useAction } from "@/api/hooks";
import { fmtSize, plural } from "@/lib/format";
import { IconButton } from "@/ui";

/** Uploads one by one so each file that made it is kept when a later one fails. */
export function useAttach(onAdd: (file: S["FileOut"]) => void) {
  return useAction({
    run: async (files: File[]) => {
      for (const file of files) onAdd(await call(client.POST("/api/v1/files", form({ file }))));
    },
  });
}

export function AttachButton({ attach, disabled }: { attach: ReturnType<typeof useAttach>; disabled?: boolean }) {
  const input: RefObject<HTMLInputElement | null> = useRef(null);
  return (
    <>
      <input ref={input} type="file" multiple hidden onChange={(e) => { const files = [...(e.target.files ?? [])]; e.target.value = ""; if (files.length) attach.mutate(files); }} />
      <IconButton label="Attach files" loading={attach.isPending} disabled={disabled} onClick={() => input.current?.click()}><Paperclip /></IconButton>
    </>
  );
}

export function AttachedFiles({ files, onRemove, pending }: { files: S["FileOut"][]; onRemove: (id: number) => void; pending?: File[] }) {
  if (!files.length && !pending) return null;
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label={plural(files.length, "file")}>
      {files.map((f) => (
        <li key={f.id} className="inline-flex h-8 max-w-64 items-center gap-1.5 rounded border border-edge/60 bg-panel pl-2 text-sm">
          <FileText className="size-4 shrink-0 text-muted" aria-hidden /><span className="truncate">{f.filename}</span><span className="num shrink-0 text-xs text-muted">{fmtSize(f.size)}</span>
          <button type="button" aria-label={`Remove ${f.filename}`} onClick={() => onRemove(f.id)} className="grid size-7 shrink-0 place-items-center text-muted hover:text-ink"><X className="size-3.5" /></button>
        </li>
      ))}
      {pending?.length ? <li className="inline-flex h-8 items-center text-sm text-muted" role="status">Uploading {plural(pending.length, "file")}</li> : null}
    </ul>
  );
}

/** Files dropped or pasted onto a composer. */
export const filesFrom = (data: DataTransfer | null) => [...(data?.files ?? [])];
export const DropHint = () => <div className="pointer-events-none absolute inset-0 z-10 grid place-items-center border-2 border-dashed border-action bg-action-soft/90 font-medium text-action">Drop to attach</div>;
