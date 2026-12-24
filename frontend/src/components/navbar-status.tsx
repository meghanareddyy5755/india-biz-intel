"use client";

import * as React from "react";
import { Coins } from "lucide-react";
import { SignedIn, SignedOut, SignInButton, UserButton } from "@clerk/nextjs";
import { isClerkEnabled } from "@/lib/auth-config";
import { fetchWorkspaceMe } from "@/lib/api";
import type { WorkspaceMe } from "@/types/directory";

export function NavbarStatus() {
  const [workspace, setWorkspace] = React.useState<WorkspaceMe | null>(null);
  const clerkOn = isClerkEnabled();

  const loadWorkspace = React.useCallback(() => {
    fetchWorkspaceMe()
      .then(setWorkspace)
      .catch(() => {
        // Non-fatal if backend is not yet reachable
      });
  }, []);

  React.useEffect(() => {
    loadWorkspace();
    const handler = () => loadWorkspace();
    window.addEventListener("credits-updated", handler);
    return () => window.removeEventListener("credits-updated", handler);
  }, [loadWorkspace]);

  return (
    <div className="flex items-center gap-2">
      {workspace ? (
        <div
          className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800"
          title={`Workspace: ${workspace.name} (${workspace.plan_tier}) • Billing period ${workspace.billing_period}`}
        >
          <Coins className="h-3.5 w-3.5 text-emerald-600" />
          <span>
            {workspace.credits_remaining} / {workspace.monthly_credit_allowance}{" "}
            <span className="hidden sm:inline">credits</span>
          </span>
        </div>
      ) : null}

      {clerkOn ? (
        <>
          <SignedOut>
            <SignInButton mode="modal">
              <button
                type="button"
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 cursor-pointer"
              >
                Sign In
              </button>
            </SignInButton>
          </SignedOut>
          <SignedIn>
            <UserButton />
          </SignedIn>
        </>
      ) : (
        <span className="hidden md:inline-flex items-center rounded-full border border-slate-200 bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-600">
          Dev Mode
        </span>
      )}
    </div>
  );
}
