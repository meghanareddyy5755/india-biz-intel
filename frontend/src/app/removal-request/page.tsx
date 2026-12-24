"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowLeft, CheckCircle2, ShieldCheck, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { submitRemovalRequest } from "@/lib/api";
import type { RemovalRequestResponse } from "@/types/directory";

export default function RemovalRequestPage() {
  const [businessName, setBusinessName] = React.useState("");
  const [city, setCity] = React.useState("Hyderabad");
  const [phone, setPhone] = React.useState("");
  const [website, setWebsite] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [requesterName, setRequesterName] = React.useState("");
  const [requesterEmail, setRequesterEmail] = React.useState("");
  const [requesterRole, setRequesterRole] = React.useState("Owner / Manager");
  const [reason, setReason] = React.useState("");

  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [result, setResult] = React.useState<RemovalRequestResponse | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const resp = await submitRemovalRequest({
        business_name: businessName.trim() || undefined,
        city: city.trim() || undefined,
        phone: phone.trim() || undefined,
        website: website.trim() || undefined,
        email: email.trim() || undefined,
        requester_name: requesterName.trim() || undefined,
        requester_email: requesterEmail.trim() || undefined,
        requester_role: requesterRole.trim() || undefined,
        reason: reason.trim(),
      });
      setResult(resp);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Could not submit removal request"
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6">
      <Link
        href="/"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 mb-6"
      >
        <ArrowLeft className="h-4 w-4" />
        <span>Back to Directory</span>
      </Link>

      <Card>
        <CardHeader className="border-b border-slate-100 pb-5">
          <div className="flex items-center gap-2 text-emerald-700 mb-1">
            <ShieldCheck className="h-5 w-5" />
            <span className="text-xs font-semibold uppercase tracking-wider">
              Compliance &amp; Opt-Out
            </span>
          </div>
          <CardTitle className="text-xl">Business Removal / Opt-Out Request</CardTitle>
          <p className="text-sm text-slate-500">
            Submit your business details to immediately add your listing to our suppression list.
            Suppressed businesses are excluded from all searches, future ingestion runs, and Excel/CSV exports.
          </p>
        </CardHeader>

        <CardContent className="pt-5">
          {result ? (
            <div className="space-y-4 rounded-xl border border-emerald-200 bg-emerald-50 p-5">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="h-6 w-6 text-emerald-600 shrink-0 mt-0.5" />
                <div>
                  <h3 className="text-base font-semibold text-emerald-900">
                    Removal Request Processed (Ref #{result.id})
                  </h3>
                  <p className="mt-1 text-sm text-emerald-800">
                    Status: <strong>{result.status}</strong>. Matching identifiers have been
                    added to the suppression list and{" "}
                    <strong>{result.suppressed_businesses_count}</strong> active listing
                    {result.suppressed_businesses_count === 1 ? "" : "s"} were suppressed immediately.
                  </p>
                </div>
              </div>
              <div className="flex gap-2">
                <Button variant="outline" onClick={() => setResult(null)}>
                  Submit another request
                </Button>
                <Link href="/">
                  <Button variant="accent">Return to Directory</Button>
                </Link>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              {error ? (
                <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
                  {error}
                </div>
              ) : null}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Business Name
                  </label>
                  <Input
                    value={businessName}
                    onChange={(e) => setBusinessName(e.target.value)}
                    placeholder="e.g. Example Cafe"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    City
                  </label>
                  <Input
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    placeholder="e.g. Hyderabad"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Listed Business Phone
                  </label>
                  <Input
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+91 98480 12345"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Website / Domain
                  </label>
                  <Input
                    value={website}
                    onChange={(e) => setWebsite(e.target.value)}
                    placeholder="https://example.in"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Business Email
                  </label>
                  <Input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="info@example.in"
                  />
                </div>
              </div>

              <p className="text-[11px] text-slate-500">
                Provide at least one identifier: Phone, Website, Email, or both Business Name and City.
              </p>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 border-t border-slate-100 pt-4">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Your Name
                  </label>
                  <Input
                    value={requesterName}
                    onChange={(e) => setRequesterName(e.target.value)}
                    placeholder="Full name"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Your Email
                  </label>
                  <Input
                    type="email"
                    value={requesterEmail}
                    onChange={(e) => setRequesterEmail(e.target.value)}
                    placeholder="you@business.in"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Role
                  </label>
                  <Input
                    value={requesterRole}
                    onChange={(e) => setRequesterRole(e.target.value)}
                    placeholder="Owner / Manager"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Reason for Removal <span className="text-rose-600">*</span>
                </label>
                <textarea
                  required
                  minLength={3}
                  rows={3}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Briefly describe why you would like this listing removed…"
                  className="flex w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 shadow-2xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500/40 focus-visible:border-emerald-500"
                />
              </div>

              <div className="flex justify-end pt-2">
                <Button type="submit" variant="default" size="lg" disabled={submitting}>
                  {submitting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      <span>Submitting…</span>
                    </>
                  ) : (
                    <>
                      <ShieldCheck className="h-4 w-4" />
                      <span>Submit Removal Request</span>
                    </>
                  )}
                </Button>
              </div>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
