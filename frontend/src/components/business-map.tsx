"use client";

import * as React from "react";
import maplibregl from "maplibre-gl";
import { whatsappHref } from "@/lib/utils";
import type { Business } from "@/types/directory";

const OPENFREEMAP_STYLE = "https://tiles.openfreemap.org/styles/liberty";

const OSM_RASTER_FALLBACK: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "© OpenStreetMap contributors",
    },
  },
  layers: [{ id: "osm-raster", type: "raster", source: "osm" }],
};

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function buildPopupHtml(b: Business): string {
  const lines: string[] = [
    `<div style="min-width:220px;max-width:280px;">`,
    `<div style="font-weight:700;font-size:13px;color:#0f172a;margin-bottom:4px;">${escapeHtml(b.business_name)}</div>`,
    `<div style="font-size:11px;color:#475569;margin-bottom:6px;">${escapeHtml(b.category.toUpperCase())}${b.locality ? ` • ${escapeHtml(b.locality)}` : ""}${b.pin_code ? ` (${escapeHtml(b.pin_code)})` : ""}</div>`,
  ];
  if (b.phone_e164) {
    lines.push(
      `<div style="font-size:12px;margin-bottom:3px;"><strong>Phone:</strong> <a href="tel:${escapeHtml(b.phone_e164)}" style="color:#0f172a;font-family:monospace;">${escapeHtml(b.phone_e164)}</a></div>`
    );
  }
  if (b.whatsapp_e164) {
    lines.push(
      `<div style="font-size:12px;margin-bottom:3px;"><strong>WhatsApp:</strong> <a href="${escapeHtml(whatsappHref(b.whatsapp_e164))}" target="_blank" rel="noreferrer" style="color:#059669;font-family:monospace;font-weight:600;">${escapeHtml(b.whatsapp_e164)}</a></div>`
    );
  }
  if (b.website_url) {
    lines.push(
      `<div style="font-size:12px;margin-bottom:3px;"><strong>Website:</strong> <a href="${escapeHtml(b.website_url)}" target="_blank" rel="noreferrer" style="color:#0369a1;text-decoration:underline;">${escapeHtml(b.website_domain || b.website_url)}</a></div>`
    );
  } else {
    lines.push(`<div style="font-size:11px;color:#94a3b8;margin-bottom:3px;">No website listed</div>`);
  }
  lines.push(
    `<div style="font-size:10px;color:#64748b;margin-top:6px;padding-top:4px;border-top:1px solid #e2e8f0;">Source: ${escapeHtml(b.primary_source)}${b.contains_osm_odbl ? " (ODbL-1.0)" : ""}</div>`,
    `</div>`
  );
  return lines.join("");
}

const CATEGORY_COLORS: Record<string, string> = {
  cafe: "#d97706",       // amber
  gym: "#0284c7",        // sky
  restaurant: "#e11d48", // rose
  clinic: "#059669",     // emerald
  salon: "#9333ea",      // purple
  hotel: "#4f46e5",      // indigo
};

function getCategoryColor(category: string): string {
  return CATEGORY_COLORS[category.toLowerCase()] || "#475569";
}

interface BusinessMapProps {
  businesses: Business[];
  total: number;
}

export default function BusinessMap({ businesses, total }: BusinessMapProps) {
  const containerRef = React.useRef<HTMLDivElement | null>(null);
  const mapRef = React.useRef<maplibregl.Map | null>(null);
  const markersRef = React.useRef<maplibregl.Marker[]>([]);
  const fallbackAppliedRef = React.useRef(false);

  const mappable = React.useMemo(
    () =>
      businesses.filter(
        (b) =>
          typeof b.latitude === "number" &&
          typeof b.longitude === "number" &&
          Number.isFinite(b.latitude) &&
          Number.isFinite(b.longitude)
      ),
    [businesses]
  );

  React.useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: OPENFREEMAP_STYLE,
      center: [78.407, 17.415], // Hyderabad default
      zoom: 11,
      attributionControl: { compact: true },
    });

    map.addControl(new maplibregl.NavigationControl(), "top-right");

    map.on("error", () => {
      if (!fallbackAppliedRef.current) {
        fallbackAppliedRef.current = true;
        map.setStyle(OSM_RASTER_FALLBACK);
      }
    });

    mapRef.current = map;

    return () => {
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
  }, []);

  React.useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    const bounds = new maplibregl.LngLatBounds();

    mappable.forEach((b) => {
      const lng = b.longitude as number;
      const lat = b.latitude as number;
      const color = getCategoryColor(b.category);

      const el = document.createElement("div");
      el.style.width = "14px";
      el.style.height = "14px";
      el.style.borderRadius = "9999px";
      el.style.backgroundColor = color;
      el.style.border = "2px solid #ffffff";
      el.style.boxShadow = "0 2px 6px rgba(15,23,42,0.35)";
      el.style.cursor = "pointer";

      const popup = new maplibregl.Popup({ offset: 12 }).setHTML(buildPopupHtml(b));
      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([lng, lat])
        .setPopup(popup)
        .addTo(map);

      markersRef.current.push(marker);
      bounds.extend([lng, lat]);
    });

    if (mappable.length === 1) {
      map.flyTo({
        center: [mappable[0].longitude as number, mappable[0].latitude as number],
        zoom: 15,
        duration: 400,
      });
    } else if (mappable.length > 1) {
      map.fitBounds(bounds, { padding: 48, maxZoom: 15, duration: 400 });
    }
  }, [mappable]);

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600">
        <div>
          Showing <strong className="text-slate-900">{mappable.length}</strong> plotted pins
          {total > mappable.length ? (
            <span> (capped to first 500 matching businesses)</span>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {[
            ["Café", "bg-amber-600"],
            ["Gym", "bg-sky-600"],
            ["Restaurant", "bg-rose-600"],
            ["Clinic", "bg-emerald-600"],
            ["Salon", "bg-purple-600"],
            ["Hotel", "bg-indigo-600"],
          ].map(([label, cls]) => (
            <span key={label} className="inline-flex items-center gap-1.5">
              <span className={`h-2.5 w-2.5 rounded-full ${cls} border border-white shadow-xs`} />
              {label}
            </span>
          ))}
          <span className="text-[11px] text-slate-400">
            Free tiles: OpenFreeMap / © OpenStreetMap contributors
          </span>
        </div>
      </div>
      <div ref={containerRef} className="h-[560px] w-full" />
    </div>
  );
}
