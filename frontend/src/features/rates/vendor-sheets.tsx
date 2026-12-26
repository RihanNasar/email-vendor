import { useRef } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { call, client, form, type S } from "@/api/client";
import { keys, useAction, useCan } from "@/api/hooks";
import { fmtDate, plural } from "@/lib/format";
import { Button, Panel, SkeletonRows, Tag } from "@/ui";

export function SheetState({ sheet: s }: { sheet: S["RateSheetRow"] }) {
  if (s.status === "draft") return <Tag tone="flag">Check it first</Tag>;
  if (s.status === "retired") return <Tag>Not used</Tag>;
  return s.ended ? <Tag tone="over">Ended {fmtDate(s.valid_until)}</Tag> : <Tag tone="clear">In use</Tag>;
}

export function RateSheets({ vendorId }: { vendorId: number }) {
  const canEdit = useCan("contacts");
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const list = useQuery({ queryKey: [...keys.rates, "vendor", vendorId], queryFn: () => call(client.GET("/api/v1/rate-sheets", { params: { query: { partner_id: vendorId } } })) });
  const upload = useAction({
    run: (file: File) => call(client.POST("/api/v1/partners/{partner_id}/rate-sheets", { params: { path: { partner_id: vendorId } }, ...form({ file }) })),
    refresh: [keys.rates, keys.desk], onDone: (sheet) => navigate(`/rates/${sheet.id}`),
  });
  return (
    <Panel flush title="Rate sheets" actions={canEdit && <Button size="sm" loading={upload.isPending} title={upload.isPending ? "Reading the file. A scan takes a little longer" : undefined} icon={<Upload className="size-3.5" />} onClick={() => input.current?.click()}>Add a sheet</Button>}>
      <input ref={input} type="file" accept=".xlsx,.xlsm,.csv,.pdf,image/*" className="sr-only" tabIndex={-1} aria-hidden onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; if (file) upload.mutate(file); }} />
      {list.isPending ? <SkeletonRows rows={1} />
        : list.isError ? <p className="pb-4 text-sm text-over">{list.error.message}</p>
        : !list.data.length ? <p className="pb-5 text-muted">Add the Excel, CSV or PDF file with your contract rates, or a scan of them. New requests are priced from it, and their bills are checked against it.</p>
        : (
          <ul className="divide-y divide-line">
            {list.data.map((s) => (
              <li key={s.id}>
                <Link to={`/rates/${s.id}`} className="flex flex-wrap items-center gap-x-5 gap-y-1 rounded-sm py-4 hover:bg-panel/70">
                  <span className="min-w-0 flex-1 basis-52"><span className="block truncate font-medium">{s.filename}</span><span className="block text-sm text-muted">{plural(s.lane_count, "rate")}{s.check_count > 0 && `, ${s.check_count} to check`}{s.valid_until && `, until ${fmtDate(s.valid_until)}`}</span></span>
                  <SheetState sheet={s} />
                </Link>
              </li>
            ))}
          </ul>
        )}
    </Panel>
  );
}
