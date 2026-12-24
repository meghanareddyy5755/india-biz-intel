"use client";

import * as React from "react";
import {
  useReactTable,
  getCoreRowModel,
  flexRender,
  createColumnHelper,
} from "@tanstack/react-table";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Globe,
  Mail,
  MessageCircle,
  Phone,
  Loader2,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatShortDate, whatsappHref } from "@/lib/utils";
import type { Business } from "@/types/directory";

const columnHelper = createColumnHelper<Business>();

interface BusinessTableProps {
  data: Business[];
  total: number;
  page: number;
  pageSize: number;
  loading: boolean;
  onPageChange: (nextPage: number) => void;
  onPageSizeChange: (nextSize: number) => void;
  emptyState?: React.ReactNode;
}

export function BusinessTable({
  data,
  total,
  page,
  pageSize,
  loading,
  onPageChange,
  onPageSizeChange,
  emptyState,
}: BusinessTableProps) {
  const columns = React.useMemo(
    () => [
      columnHelper.accessor("business_name", {
        header: "Business",
        cell: (info) => {
          const b = info.row.original;
          return (
            <div className="min-w-[210px] max-w-[300px]">
              <div className="flex items-center gap-1.5 font-semibold text-slate-900">
                <span className="truncate">{b.business_name}</span>
                {b.is_contact_verified ? (
                  <span title="Contact verified on official source">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                  </span>
                ) : null}
              </div>
              {b.complete_address ? (
                <div className="mt-0.5 line-clamp-2 text-xs text-slate-500">
                  {b.complete_address}
                </div>
              ) : (
                <div className="mt-0.5 text-xs text-slate-400">No street address listed</div>
              )}
            </div>
          );
        },
      }),
      columnHelper.accessor("category", {
        header: "Category",
        cell: (info) => {
          const b = info.row.original;
          const variant =
            b.category === "cafe"
              ? "warning"
              : b.category === "gym"
              ? "info"
              : b.category === "clinic"
              ? "success"
              : b.category === "restaurant"
              ? "danger"
              : "secondary";
          return (
            <div className="space-y-1">
              <Badge variant={variant}>
                {b.category.toUpperCase()}
              </Badge>
              {b.sub_category && b.sub_category !== b.category ? (
                <div className="text-[11px] text-slate-500">
                  {b.sub_category.replace(/_/g, " ")}
                </div>
              ) : null}
            </div>
          );
        },
      }),
      columnHelper.display({
        id: "location",
        header: "Locality / PIN",
        cell: (info) => {
          const b = info.row.original;
          return (
            <div className="min-w-[130px]">
              <div className="font-medium text-slate-800">
                {b.locality || <span className="text-slate-400">—</span>}
              </div>
              <div className="text-xs text-slate-500">
                {b.city}
                {b.pin_code ? ` • ${b.pin_code}` : ""}
              </div>
            </div>
          );
        },
      }),
      columnHelper.accessor("phone_e164", {
        header: "Phone / Email",
        cell: (info) => {
          const b = info.row.original;
          return (
            <div className="min-w-[155px] space-y-1">
              {b.phone_e164 ? (
                <a
                  href={`tel:${b.phone_e164}`}
                  className="inline-flex items-center gap-1.5 text-xs font-mono font-medium text-slate-800 hover:text-emerald-700"
                >
                  <Phone className="h-3.5 w-3.5 text-slate-400" />
                  <span>{b.phone_e164}</span>
                </a>
              ) : (
                <span className="text-xs text-slate-400">No phone</span>
              )}
              {b.email ? (
                <div>
                  <a
                    href={`mailto:${b.email}`}
                    className="inline-flex max-w-[190px] items-center gap-1 truncate text-[11px] text-slate-600 hover:text-emerald-700"
                    title={b.email}
                  >
                    <Mail className="h-3 w-3 shrink-0 text-slate-400" />
                    <span className="truncate">{b.email}</span>
                  </a>
                </div>
              ) : null}
            </div>
          );
        },
      }),
      columnHelper.accessor("whatsapp_e164", {
        header: "WhatsApp",
        cell: (info) => {
          const b = info.row.original;
          if (!b.whatsapp_e164) {
            return <span className="text-xs text-slate-400">—</span>;
          }
          return (
            <a
              href={whatsappHref(b.whatsapp_e164)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-1 text-xs font-mono font-medium text-emerald-700 hover:bg-emerald-100 transition-colors"
              title={
                b.whatsapp_source_url
                  ? `Source: ${b.whatsapp_source_url}`
                  : "Open WhatsApp chat"
              }
            >
              <MessageCircle className="h-3.5 w-3.5" />
              <span>{b.whatsapp_e164}</span>
            </a>
          );
        },
      }),
      columnHelper.accessor("website_url", {
        header: "Website",
        cell: (info) => {
          const b = info.row.original;
          if (!b.website_url) {
            return (
              <Badge variant="outline" className="text-slate-400 border-dashed">
                None
              </Badge>
            );
          }
          return (
            <a
              href={b.website_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex max-w-[180px] items-center gap-1 text-xs font-medium text-sky-700 hover:text-sky-900 hover:underline"
              title={b.website_url}
            >
              <Globe className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">{b.website_domain || b.website_url}</span>
              <ExternalLink className="h-3 w-3 shrink-0 opacity-70" />
            </a>
          );
        },
      }),
      columnHelper.display({
        id: "provenance",
        header: "Source & Provenance",
        cell: (info) => {
          const b = info.row.original;
          const sources = new Set<string>();
          b.source_refs?.forEach((r) => {
            if (r?.source_name) sources.add(r.source_name);
          });
          if (sources.size === 0) sources.add(b.primary_source);
          if (b.whatsapp_source === "website_enrichment" || b.email_source === "website_enrichment" || b.phone_source === "website_enrichment") {
            sources.add("website_enrichment");
          }
          return (
            <div className="flex flex-wrap gap-1 min-w-[130px]">
              {Array.from(sources).map((src) => (
                <Badge
                  key={src}
                  variant={
                    src === "website_enrichment"
                      ? "success"
                      : src === "osm"
                      ? "warning"
                      : "secondary"
                  }
                >
                  {src === "overture_maps"
                    ? "Overture"
                    : src === "osm"
                    ? "OSM ODbL"
                    : src === "website_enrichment"
                    ? "Web Enriched"
                    : src}
                </Badge>
              ))}
            </div>
          );
        },
      }),
      columnHelper.display({
        id: "last_checked",
        header: "Last Checked",
        cell: (info) => {
          const b = info.row.original;
          const dt =
            b.last_verified_at ||
            b.website_last_checked_at ||
            b.phone_last_checked_at ||
            b.updated_at;
          return (
            <span className="whitespace-nowrap text-xs text-slate-600">
              {formatShortDate(dt)}
            </span>
          );
        },
      }),
    ],
    []
  );

  const table = useReactTable({
    data,
    columns,
    getCoreRowModel: getCoreRowModel(),
    manualPagination: true,
    pageCount: Math.max(1, Math.ceil(total / pageSize)),
  });

  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const startRow = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const endRow = Math.min(total, page * pageSize);

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
      <div className="overflow-x-auto relative">
        {loading ? (
          <div className="absolute inset-0 z-10 flex items-center justify-center bg-white/70 backdrop-blur-[1px]">
            <div className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm">
              <Loader2 className="h-4 w-4 animate-spin text-emerald-600" />
              <span>Querying directory…</span>
            </div>
          </div>
        ) : null}

        <table className="w-full border-collapse text-left text-sm">
          <thead>
            {table.getHeaderGroups().map((hg) => (
              <tr
                key={hg.id}
                className="border-b border-slate-200 bg-slate-900 text-xs font-semibold uppercase tracking-wider text-slate-100"
              >
                {hg.headers.map((header) => (
                  <th key={header.id} className="whitespace-nowrap px-4 py-3">
                    {header.isPlaceholder
                      ? null
                      : flexRender(
                          header.column.columnDef.header,
                          header.getContext()
                        )}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="px-6 py-12 text-center text-sm text-slate-500"
                >
                  {emptyState ??
                    "No businesses match the current filters. Try clearing or broadening your search."}
                </td>
              </tr>
            ) : (
              table.getRowModel().rows.map((row) => (
                <tr
                  key={row.id}
                  className="hover:bg-slate-50/90 transition-colors align-top"
                >
                  {row.getVisibleCells().map((cell) => (
                    <td key={cell.id} className="px-4 py-3">
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="flex flex-col gap-3 border-t border-slate-200 bg-slate-50 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3 text-xs text-slate-600">
          <span>
            Showing <strong className="text-slate-900">{startRow}</strong>–
            <strong className="text-slate-900">{endRow}</strong> of{" "}
            <strong className="text-slate-900">{total.toLocaleString("en-IN")}</strong>
          </span>
          <select
            value={pageSize}
            onChange={(e) => onPageSizeChange(Number(e.target.value))}
            className="h-7 rounded-md border border-slate-200 bg-white px-2 text-xs text-slate-700"
          >
            {[25, 50, 100].map((size) => (
              <option key={size} value={size}>
                {size} / page
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => onPageChange(Math.max(1, page - 1))}
            disabled={page <= 1 || loading}
          >
            <ChevronLeft className="h-4 w-4" />
            <span>Previous</span>
          </Button>
          <span className="text-xs font-medium text-slate-700 px-2">
            Page {page} of {totalPages}
          </span>
          <Button
            variant="outline"
            size="sm"
            onClick={() => onPageChange(Math.min(totalPages, page + 1))}
            disabled={page >= totalPages || loading}
          >
            <span>Next</span>
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </div>
  );
}
