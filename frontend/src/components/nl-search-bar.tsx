"use client";

import * as React from "react";
import { Sparkles, X, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import type { FilterChip } from "@/types/directory";

const SAMPLE_PROMPTS = [
  "Cafes in Kokapet without a website that have a listed phone",
  "Verified businesses in Madhya Pradesh",
  "Clinics in Warangal with phone",
  "Gyms in Chennai with website",
];

interface NLSearchBarProps {
  onApplyPrompt: (query: string) => Promise<void>;
  loading: boolean;
  engine: "gemini" | "deterministic_fallback" | null;
  warning: string | null;
  chips: FilterChip[];
  onRemoveChip: (key: string) => void;
  onClearAll: () => void;
}

export function NLSearchBar({
  onApplyPrompt,
  loading,
  engine,
  warning,
  chips,
  onRemoveChip,
  onClearAll,
}: NLSearchBarProps) {
  const [prompt, setPrompt] = React.useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim() || loading) return;
    await onApplyPrompt(prompt.trim());
  };

  const handleSample = async (sample: string) => {
    setPrompt(sample);
    await onApplyPrompt(sample);
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-emerald-600" />
          <span className="text-sm font-semibold text-slate-900">
            AI Natural-Language Filter Bar
          </span>
          <span className="hidden text-xs text-slate-500 sm:inline">
            Translates plain English into validated database filters (never invents business facts)
          </span>
        </div>
        {engine ? (
          <Badge variant={engine === "gemini" ? "success" : "info"}>
            {engine === "gemini" ? "Gemini AI" : "Deterministic Fallback"}
          </Badge>
        ) : null}
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-2.5 sm:flex-row">
        <Input
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder='Try: "Cafes in Kokapet without a website that have a listed phone"'
          className="h-10 text-sm flex-1"
        />
        <Button type="submit" variant="accent" size="lg" disabled={loading || !prompt.trim()}>
          {loading ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Translating…</span>
            </>
          ) : (
            <>
              <Sparkles className="h-4 w-4" />
              <span>Apply AI Filter</span>
            </>
          )}
        </Button>
      </form>

      <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
        <span className="text-[11px] font-medium text-slate-400 mr-1">Examples:</span>
        {SAMPLE_PROMPTS.map((sample) => (
          <button
            key={sample}
            type="button"
            onClick={() => handleSample(sample)}
            className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-600 hover:border-emerald-300 hover:bg-emerald-50 hover:text-emerald-800 transition-colors cursor-pointer"
          >
            {sample}
          </button>
        ))}
      </div>

      {warning ? (
        <p className="mt-2 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-1.5">
          {warning}
        </p>
      ) : null}

      {chips.length > 0 ? (
        <div className="mt-3 flex flex-wrap items-center gap-1.5 pt-3 border-t border-slate-100">
          <span className="text-xs font-medium text-slate-500 mr-1">Active Filters:</span>
          {chips.map((chip) => (
            <button
              key={chip.key}
              type="button"
              onClick={() => onRemoveChip(chip.key)}
              className="inline-flex items-center gap-1 rounded-full bg-slate-900 px-2.5 py-1 text-xs font-medium text-white hover:bg-slate-700 transition-colors cursor-pointer"
              title="Click to remove filter"
            >
              <span>{chip.label}</span>
              <X className="h-3 w-3 opacity-80" />
            </button>
          ))}
          <button
            type="button"
            onClick={onClearAll}
            className="ml-1 text-xs font-medium text-slate-500 underline hover:text-slate-900 cursor-pointer"
          >
            Clear all
          </button>
        </div>
      ) : null}
    </div>
  );
}
