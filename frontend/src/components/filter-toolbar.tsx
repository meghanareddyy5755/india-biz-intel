"use client";

import * as React from "react";
import { ArrowUpDown, RotateCcw, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import type {
  AvailabilityFilter,
  DirectoryFilters,
  DirectoryMeta,
  SortField,
} from "@/types/directory";

const FALLBACK_INDIAN_STATES: string[] = [
  "Andaman and Nicobar Islands",
  "Andhra Pradesh",
  "Arunachal Pradesh",
  "Assam",
  "Bihar",
  "Chandigarh",
  "Chhattisgarh",
  "Dadra and Nagar Haveli and Daman and Diu",
  "Delhi",
  "Goa",
  "Gujarat",
  "Haryana",
  "Himachal Pradesh",
  "Jammu and Kashmir",
  "Jharkhand",
  "Karnataka",
  "Kerala",
  "Ladakh",
  "Lakshadweep",
  "Madhya Pradesh",
  "Maharashtra",
  "Manipur",
  "Meghalaya",
  "Mizoram",
  "Nagaland",
  "Odisha",
  "Puducherry",
  "Punjab",
  "Rajasthan",
  "Sikkim",
  "Tamil Nadu",
  "Telangana",
  "Tripura",
  "Uttar Pradesh",
  "Uttarakhand",
  "West Bengal",
];

interface FilterToolbarProps {
  filters: DirectoryFilters;
  meta: DirectoryMeta | null;
  onChange: (patch: Partial<DirectoryFilters>) => void;
  onReset: () => void;
}

export function FilterToolbar({
  filters,
  meta,
  onChange,
  onReset,
}: FilterToolbarProps) {
  const states = meta?.all_indian_states?.length
    ? meta.all_indian_states
    : FALLBACK_INDIAN_STATES;
  const cities = meta?.cities?.length
    ? meta.cities
    : ["Hyderabad", "Chennai", "Warangal", "Indore", "Bhopal", "Mumbai", "Bengaluru", "Delhi"];
  const categories = meta?.categories?.length
    ? Array.from(
        new Set([
          ...meta.categories,
          "cafe",
          "gym",
          "restaurant",
          "clinic",
          "salon",
          "hotel",
        ])
      ).sort()
    : ["cafe", "clinic", "gym", "hotel", "restaurant", "salon"];

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
        <div className="lg:col-span-1">
          <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Keyword
          </label>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              value={filters.q}
              onChange={(e) => onChange({ q: e.target.value, page: 1 })}
              placeholder="Name, street…"
              className="pl-8"
            />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            State / UT
          </label>
          <Select
            value={filters.state}
            onChange={(e) =>
              onChange({ state: e.target.value, city: "", page: 1 })
            }
          >
            <option value="">All India (28+8)</option>
            {states.map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </Select>
        </div>

        <div>
          <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            City
          </label>
          <Input
            list="city-options"
            value={filters.city}
            onChange={(e) => onChange({ city: e.target.value, page: 1 })}
            placeholder="All Cities (e.g. Indore)"
          />
          <datalist id="city-options">
            {cities.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        </div>

        <div>
          <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Category
          </label>
          <Select
            value={filters.category}
            onChange={(e) => onChange({ category: e.target.value, page: 1 })}
          >
            <option value="">All Categories</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat.charAt(0).toUpperCase() + cat.slice(1).replace(/_/g, " ")}
              </option>
            ))}
          </Select>
        </div>

        <div>
          <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Locality
          </label>
          <Input
            list="locality-options"
            value={filters.locality}
            onChange={(e) => onChange({ locality: e.target.value, page: 1 })}
            placeholder="e.g. Kokapet, Madhapur"
          />
          <datalist id="locality-options">
            {meta?.localities?.map((loc) => (
              <option key={loc.name} value={loc.name}>
                {loc.name} ({loc.count})
              </option>
            ))}
          </datalist>
        </div>

        <div>
          <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            PIN Code
          </label>
          <Input
            value={filters.pin_code}
            onChange={(e) => onChange({ pin_code: e.target.value, page: 1 })}
            placeholder="e.g. 500075"
            maxLength={6}
          />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-7 items-end pt-1">
        <div>
          <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Website
          </label>
          <Select
            value={filters.website}
            onChange={(e) =>
              onChange({ website: e.target.value as AvailabilityFilter, page: 1 })
            }
          >
            <option value="all">Any</option>
            <option value="found">Found</option>
            <option value="none">None</option>
          </Select>
        </div>

        <div>
          <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Phone
          </label>
          <Select
            value={filters.phone}
            onChange={(e) =>
              onChange({ phone: e.target.value as AvailabilityFilter, page: 1 })
            }
          >
            <option value="all">Any</option>
            <option value="found">Found</option>
            <option value="none">None</option>
          </Select>
        </div>

        <div>
          <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            WhatsApp
          </label>
          <Select
            value={filters.whatsapp}
            onChange={(e) =>
              onChange({ whatsapp: e.target.value as AvailabilityFilter, page: 1 })
            }
          >
            <option value="all">Any</option>
            <option value="found">Found</option>
            <option value="none">None</option>
          </Select>
        </div>

        <div>
          <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Sort By
          </label>
          <Select
            value={filters.sort_by}
            onChange={(e) =>
              onChange({ sort_by: e.target.value as SortField, page: 1 })
            }
          >
            <option value="business_name">Business Name</option>
            <option value="location">Location</option>
            <option value="category">Category</option>
            <option value="website_availability">Website Availability</option>
            <option value="last_verified_date">Last Verified Date</option>
          </Select>
        </div>

        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            className="w-full"
            onClick={() =>
              onChange({
                sort_order: filters.sort_order === "asc" ? "desc" : "asc",
                page: 1,
              })
            }
          >
            <ArrowUpDown className="h-3.5 w-3.5" />
            <span>{filters.sort_order === "asc" ? "Asc" : "Desc"}</span>
          </Button>
        </div>

        <div className="flex flex-col gap-1.5 text-xs text-slate-700">
          <label className="inline-flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={filters.verified_only}
              onChange={(e) =>
                onChange({ verified_only: e.target.checked, page: 1 })
              }
              className="h-4 w-4 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500"
            />
            <span className="font-medium">Verified contact only</span>
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={filters.exclude_odbl}
              onChange={(e) =>
                onChange({ exclude_odbl: e.target.checked, page: 1 })
              }
              className="h-4 w-4 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500"
            />
            <span className="font-medium">Exclude OSM/ODbL</span>
          </label>
        </div>

        <div className="flex justify-end">
          <Button type="button" variant="ghost" size="sm" onClick={onReset}>
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset</span>
          </Button>
        </div>
      </div>
    </div>
  );
}
