"use client";

import * as React from "react";
import dynamic from "next/dynamic";
import {
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileText,
  Globe,
  History,
  Map as MapIcon,
  MessageCircle,
  Phone,
  Table2,
  Loader2,
  CloudDownload,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { NLSearchBar } from "@/components/nl-search-bar";
import { FilterToolbar } from "@/components/filter-toolbar";
import { BusinessTable } from "@/components/business-table";
import { ExportHistoryModal } from "@/components/export-history-modal";
import {
  DEFAULT_FILTERS,
  downloadExportFile,
  fetchBusinesses,
  fetchDirectoryMeta,
  ingestLocationOnDemand,
  translateNaturalLanguage,
} from "@/lib/api";
import type {
  Business,
  DirectoryFilters,
  DirectoryMeta,
  FilterChip,
} from "@/types/directory";

const BusinessMap = dynamic(() => import("@/components/business-map"), {
  ssr: false,
  loading: () => (
    <div className="flex h-[560px] items-center justify-center rounded-2xl border border-slate-200 bg-white text-sm text-slate-500 gap-2">
      <Loader2 className="h-4 w-4 animate-spin text-emerald-600" />
      <span>Loading MapLibre GL map…</span>
    </div>
  ),
});

function deriveManualChips(filters: DirectoryFilters): FilterChip[] {
  const chips: FilterChip[] = [];
  if (filters.category)
    chips.push({ key: "category", label: `Category: ${filters.category}` });
  if (filters.city) chips.push({ key: "city", label: `City: ${filters.city}` });
  if (filters.state) chips.push({ key: "state", label: `State: ${filters.state}` });
  if (filters.locality)
    chips.push({ key: "locality", label: `Locality: ${filters.locality}` });
  if (filters.pin_code)
    chips.push({ key: "pin_code", label: `PIN: ${filters.pin_code}` });
  if (filters.website !== "all")
    chips.push({
      key: "website",
      label: filters.website === "found" ? "Website: Found" : "No Website",
    });
  if (filters.phone !== "all")
    chips.push({
      key: "phone",
      label: filters.phone === "found" ? "Phone: Found" : "No Phone",
    });
  if (filters.whatsapp !== "all")
    chips.push({
      key: "whatsapp",
      label: filters.whatsapp === "found" ? "WhatsApp: Found" : "No WhatsApp",
    });
  if (filters.verified_only)
    chips.push({ key: "verified_only", label: "Verified Contact Only" });
  if (filters.exclude_odbl)
    chips.push({ key: "exclude_odbl", label: "Exclude OSM/ODbL" });
  if (filters.q) chips.push({ key: "q", label: `Keyword: "${filters.q}"` });
  return chips;
}

export function DirectoryWorkspace() {
  const [filters, setFilters] = React.useState<DirectoryFilters>(DEFAULT_FILTERS);
  const [meta, setMeta] = React.useState<DirectoryMeta | null>(null);
  const [items, setItems] = React.useState<Business[]>([]);
  const [mapItems, setMapItems] = React.useState<Business[]>([]);
  const [total, setTotal] = React.useState(0);
  const [viewMode, setViewMode] = React.useState<"table" | "map">("table");
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const [nlLoading, setNlLoading] = React.useState(false);
  const [nlEngine, setNlEngine] = React.useState<
    "gemini" | "deterministic_fallback" | null
  >(null);
  const [nlWarning, setNlWarning] = React.useState<string | null>(null);

  const [exporting, setExporting] = React.useState<"xlsx" | "csv" | null>(null);
  const [exportToast, setExportToast] = React.useState<string | null>(null);
  const [ingestingLocation, setIngestingLocation] = React.useState(false);
  const [reloadToken, setReloadToken] = React.useState(0);
  const [historyOpen, setHistoryOpen] = React.useState(false);
  const [historyRefresh, setHistoryRefresh] = React.useState(0);

  React.useEffect(() => {
    fetchDirectoryMeta()
      .then(setMeta)
      .catch(() => {
        // Non-fatal: directory query displays errors directly
      });
  }, [reloadToken]);

  React.useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);

    const req =
      viewMode === "map"
        ? fetchBusinesses({ ...filters, page: 1 }, { pageSizeOverride: 500 })
        : fetchBusinesses(filters);

    req
      .then((resp) => {
        if (!active) return;
        setTotal(resp.total);
        if (viewMode === "map") {
          setMapItems(resp.items);
        } else {
          setItems(resp.items);
        }
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(
          err instanceof Error
            ? err.message
            : "Could not reach FastAPI backend at http://127.0.0.1:8000"
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [filters, viewMode, reloadToken]);

  const updateFilters = React.useCallback((patch: Partial<DirectoryFilters>) => {
    setFilters((prev) => ({ ...prev, ...patch }));
  }, []);

  const handleReset = React.useCallback(() => {
    setFilters(DEFAULT_FILTERS);
    setNlEngine(null);
    setNlWarning(null);
  }, []);

  const handleNlPrompt = React.useCallback(async (query: string) => {
    setNlLoading(true);
    setError(null);
    try {
      const resp = await translateNaturalLanguage(query);
      setNlEngine(resp.engine);
      setNlWarning(resp.warning);
      const f = resp.filters;
      setFilters((prev) => ({
        ...prev,
        q: f.q || "",
        category: f.category || "",
        state: f.state || "",
        city: f.city || "",
        locality: f.locality || "",
        pin_code: f.pin_code || "",
        website: f.website || "all",
        phone: f.phone || "all",
        whatsapp: f.whatsapp || "all",
        verified_only: Boolean(f.verified_only),
        exclude_odbl: Boolean(f.exclude_odbl),
        sort_by: f.sort_by || prev.sort_by,
        sort_order: f.sort_order || prev.sort_order,
        page: 1,
      }));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "AI filter translation failed");
    } finally {
      setNlLoading(false);
    }
  }, []);

  const handleRemoveChip = React.useCallback((key: string) => {
    setFilters((prev) => {
      const next = { ...prev, page: 1 };
      if (key === "website" || key === "phone" || key === "whatsapp") {
        next[key] = "all";
      } else if (key === "verified_only" || key === "exclude_odbl") {
        next[key] = false;
      } else if (
        key === "q" ||
        key === "category" ||
        key === "city" ||
        key === "state" ||
        key === "locality" ||
        key === "pin_code"
      ) {
        next[key] = "";
      }
      return next;
    });
  }, []);

  const handleExport = async (format: "xlsx" | "csv") => {
    setExporting(format);
    setExportToast(null);
    try {
      const result = await downloadExportFile(format, filters);
      const creditMsg = result.creditsRemaining
        ? ` • ${result.creditsDeducted} credit${result.creditsDeducted === "1" ? "" : "s"} used (${result.creditsRemaining} left)`
        : "";
      setExportToast(
        `Exported ${result.rowCount} rows to ${result.filename} (audit log #${result.logId}${creditMsg})`
      );
      setHistoryRefresh((v) => v + 1);
      window.dispatchEvent(new Event("credits-updated"));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExporting(null);
    }
  };

  const targetLocationLabel = React.useMemo(() => {
    if (filters.locality && filters.city) return `${filters.locality}, ${filters.city}`;
    if (filters.city) return filters.city;
    if (filters.state) return filters.state;
    if (filters.locality) return filters.locality;
    return "";
  }, [filters.locality, filters.city, filters.state]);

  const handleLoadLocationNow = async () => {
    if (!targetLocationLabel || ingestingLocation) return;
    setIngestingLocation(true);
    setError(null);
    setExportToast(null);
    try {
      const resp = await ingestLocationOnDemand({
        state: filters.state || undefined,
        city: filters.city || undefined,
        locality: filters.locality || undefined,
        categories: filters.category
          ? [filters.category]
          : ["cafe", "gym", "restaurant", "clinic", "salon", "hotel"],
        limit: filters.state && !filters.city ? 5000 : 1500,
      });
      const clearedVerified = filters.verified_only;
      if (clearedVerified) {
        setFilters((prev) => ({ ...prev, verified_only: false, page: 1 }));
      }
      const verifiedNote = clearedVerified
        ? ' • Cleared "Verified only" so new records appear immediately'
        : "";
      setExportToast(
        `Loaded ${resp.added_count} new businesses for ${resp.location_label} via ${resp.source_mode} (${resp.duplicates_merged} duplicates merged, ${resp.total_in_region} total in region${verifiedNote})`
      );
      setReloadToken((v) => v + 1);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "On-demand location ingestion failed"
      );
    } finally {
      setIngestingLocation(false);
    }
  };

  const emptyStateNode = targetLocationLabel ? (
    <div className="mx-auto max-w-lg space-y-3 py-4">
      <div className="text-base font-semibold text-slate-900">
        No businesses loaded yet for {targetLocationLabel}
      </div>
      <p className="text-xs text-slate-500">
        Fetch live open-data records from Overture Maps directly into your directory
        (checks suppression list &amp; deduplicates automatically).
      </p>
      <Button
        type="button"
        variant="accent"
        size="lg"
        disabled={ingestingLocation}
        onClick={handleLoadLocationNow}
      >
        {ingestingLocation ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Loading businesses for {targetLocationLabel}…</span>
          </>
        ) : (
          <>
            <CloudDownload className="h-4 w-4" />
            <span>Load Businesses for {targetLocationLabel} Now</span>
          </>
        )}
      </Button>
    </div>
  ) : undefined;

  const activeChips = React.useMemo(() => deriveManualChips(filters), [filters]);

  return (
    <div className="mx-auto max-w-[1440px] space-y-5 px-4 py-6 sm:px-6 lg:px-8">
      {/* KPI strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Card className="p-4">
          <div className="text-xs font-medium text-slate-500">Total Active</div>
          <div className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
            {meta ? meta.total_businesses.toLocaleString("en-IN") : "—"}
          </div>
          <div className="text-[11px] text-slate-400">Open-data records</div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
            <Phone className="h-3.5 w-3.5 text-slate-400" />
            With Phone
          </div>
          <div className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
            {meta ? meta.with_phone.toLocaleString("en-IN") : "—"}
          </div>
          <div className="text-[11px] text-slate-400">
            {meta && meta.total_businesses
              ? `${((100 * meta.with_phone) / meta.total_businesses).toFixed(1)}% coverage`
              : "Listed business only"}
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
            <Globe className="h-3.5 w-3.5 text-sky-500" />
            With Website
          </div>
          <div className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
            {meta ? meta.with_website.toLocaleString("en-IN") : "—"}
          </div>
          <div className="text-[11px] text-slate-400">
            {meta && meta.total_businesses
              ? `${((100 * meta.with_website) / meta.total_businesses).toFixed(1)}% coverage`
              : "Official websites"}
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
            <MessageCircle className="h-3.5 w-3.5 text-emerald-600" />
            With WhatsApp
          </div>
          <div className="mt-1 text-2xl font-bold tracking-tight text-emerald-700">
            {meta ? meta.with_whatsapp.toLocaleString("en-IN") : "—"}
          </div>
          <div className="text-[11px] text-slate-400">Genuine wa.me links</div>
        </Card>
        <Card className="p-4 col-span-2 lg:col-span-1">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-500">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            Verified Contact
          </div>
          <div className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
            {meta ? meta.verified_count.toLocaleString("en-IN") : "—"}
          </div>
          <div className="text-[11px] text-slate-400">robots.txt checked</div>
        </Card>
      </div>

      {/* AI NL-to-Filter Bar */}
      <NLSearchBar
        onApplyPrompt={handleNlPrompt}
        loading={nlLoading}
        engine={nlEngine}
        warning={nlWarning}
        chips={activeChips}
        onRemoveChip={handleRemoveChip}
        onClearAll={handleReset}
      />

      {/* Manual Filters & Sorting */}
      <FilterToolbar
        filters={filters}
        meta={meta}
        onChange={updateFilters}
        onReset={handleReset}
      />

      {/* View Toggle + Export Actions */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1 shadow-2xs">
            <button
              type="button"
              onClick={() => setViewMode("table")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                viewMode === "table"
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <Table2 className="h-3.5 w-3.5" />
              Table View
            </button>
            <button
              type="button"
              onClick={() => setViewMode("map")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                viewMode === "map"
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              <MapIcon className="h-3.5 w-3.5" />
              Map View
            </button>
          </div>

          <span className="text-sm font-medium text-slate-600">
            <strong className="text-slate-900">{total.toLocaleString("en-IN")}</strong>{" "}
            matching {total === 1 ? "business" : "businesses"}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="accent"
            size="sm"
            disabled={exporting !== null || total === 0}
            onClick={() => handleExport("xlsx")}
          >
            {exporting === "xlsx" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <FileSpreadsheet className="h-4 w-4" />
            )}
            <span>Download Excel (.xlsx)</span>
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={exporting !== null || total === 0}
            onClick={() => handleExport("csv")}
          >
            {exporting === "csv" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Download className="h-4 w-4" />
            )}
            <span>Download CSV</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setHistoryOpen(true)}
          >
            <History className="h-4 w-4" />
            <span>Export History</span>
          </Button>
        </div>
      </div>

      {exportToast ? (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-800">
          <FileText className="h-4 w-4 shrink-0" />
          <span>{exportToast}</span>
        </div>
      ) : null}

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      ) : null}

      {viewMode === "table" ? (
        <BusinessTable
          data={items}
          total={total}
          page={filters.page}
          pageSize={filters.page_size}
          loading={loading}
          onPageChange={(nextPage) => updateFilters({ page: nextPage })}
          onPageSizeChange={(nextSize) =>
            updateFilters({ page_size: nextSize, page: 1 })
          }
          emptyState={emptyStateNode}
        />
      ) : !loading && total === 0 && emptyStateNode ? (
        <Card className="p-10 text-center">{emptyStateNode}</Card>
      ) : (
        <BusinessMap businesses={mapItems} total={total} />
      )}

      <ExportHistoryModal
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        refreshToken={historyRefresh}
      />
    </div>
  );
}
