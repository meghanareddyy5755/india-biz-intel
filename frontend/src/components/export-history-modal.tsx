"use client";

import * as React from "react";
import { Loader2, FileSpreadsheet, FileText } from "lucide-react";
import { Dialog } from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { fetchExportLogs } from "@/lib/api";
import { formatBytes } from "@/lib/utils";
import type { ExportLog } from "@/types/directory";

interface ExportHistoryModalProps {
  open: boolean;
  onClose: () => void;
  refreshToken: number;
}

export function ExportHistoryModal({
  open,
  onClose,
  refreshToken,
}: ExportHistoryModalProps) {
  const [logs, setLogs] = React.useState<ExportLog[]>([]);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!open) return;
    let active = true;
    setLoading(true);
    setError(null);
    fetchExportLogs(50)
      .then((rows) => {
        if (active) setLogs(rows);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load logs");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [open, refreshToken]);

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Export Audit History"
      description="Every XLSX and CSV export is logged with filters, suppressed exclusions, sources, and SHA-256 checksum."
    >
      {loading ? (
        <div className="flex items-center justify-center py-12 text-sm text-slate-600 gap-2">
          <Loader2 className="h-4 w-4 animate-spin text-emerald-600" />
          <span>Loading audit logs…</span>
        </div>
      ) : error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error}
        </div>
      ) : logs.length === 0 ? (
        <div className="py-12 text-center text-sm text-slate-500">
          No exports logged yet. Download Excel or CSV to record your first audit entry.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 font-semibold uppercase tracking-wider text-slate-600">
                <th className="px-3 py-2.5">ID / Format</th>
                <th className="px-3 py-2.5">Timestamp</th>
                <th className="px-3 py-2.5">Rows</th>
                <th className="px-3 py-2.5">Suppressed Excl.</th>
                <th className="px-3 py-2.5">Filters</th>
                <th className="px-3 py-2.5">Sources</th>
                <th className="px-3 py-2.5">Size / SHA-256</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((log) => (
                <tr key={log.id} className="align-top hover:bg-slate-50">
                  <td className="px-3 py-2.5 whitespace-nowrap">
                    <div className="flex items-center gap-1.5">
                      {log.export_format === "xlsx" ? (
                        <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
                      ) : (
                        <FileText className="h-4 w-4 text-sky-600" />
                      )}
                      <span className="font-semibold text-slate-900">
                        #{log.id} {log.export_format.toUpperCase()}
                      </span>
                    </div>
                  </td>
                  <td className="px-3 py-2.5 whitespace-nowrap text-slate-600">
                    {new Date(log.created_at).toLocaleString("en-IN")}
                  </td>
                  <td className="px-3 py-2.5 font-semibold text-slate-900">
                    {log.row_count}
                  </td>
                  <td className="px-3 py-2.5 text-slate-600">
                    {log.suppressed_excluded_count}
                  </td>
                  <td className="px-3 py-2.5 max-w-[220px]">
                    <code className="break-words text-[11px] text-slate-700">
                      {Object.keys(log.filters_applied || {}).length > 0
                        ? JSON.stringify(log.filters_applied)
                        : "{}"}
                    </code>
                  </td>
                  <td className="px-3 py-2.5">
                    <div className="flex flex-wrap gap-1">
                      {(log.included_sources || []).map((s) => (
                        <Badge key={s} variant="secondary">
                          {s}
                        </Badge>
                      ))}
                    </div>
                  </td>
                  <td className="px-3 py-2.5 whitespace-nowrap text-slate-600">
                    <div>{formatBytes(log.file_size_bytes)}</div>
                    <code
                      className="text-[10px] text-slate-400"
                      title={log.file_sha256}
                    >
                      {log.file_sha256.slice(0, 12)}…
                    </code>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Dialog>
  );
}
