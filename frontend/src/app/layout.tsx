import type { Metadata } from "next";
import Link from "next/link";
import { ShieldCheck, Database, MapPin } from "lucide-react";
import { AuthProvider } from "@/components/auth-provider";
import { NavbarStatus } from "@/components/navbar-status";
import "./globals.css";

export const metadata: Metadata = {
  title: "India Business Directory & Export Platform",
  description:
    "Compliant, ₹0-first open-data business directory (Overture Maps + OpenStreetMap). Zero Google Maps scraping.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen flex flex-col bg-slate-50 text-slate-900 antialiased">
        <AuthProvider>
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
          <div className="mx-auto flex h-16 max-w-[1440px] items-center justify-between px-4 sm:px-6 lg:px-8">
            <Link href="/" className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-white shadow-xs">
                <MapPin className="h-5 w-5 text-emerald-400" />
              </div>
              <div className="leading-tight">
                <div className="text-sm font-bold tracking-tight text-slate-900">
                  India Biz Intel
                </div>
                <div className="text-[11px] font-medium text-slate-500">
                  Open-Data Directory • ₹0-First
                </div>
              </div>
            </Link>

            <nav className="flex items-center gap-2 sm:gap-3">
              <Link
                href="/"
                className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 hover:text-slate-900 transition-colors"
              >
                Directory
              </Link>
              <Link
                href="/removal-request"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900 transition-colors"
              >
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
                <span className="hidden sm:inline">Removal Request</span>
              </Link>
              <NavbarStatus />
            </nav>
          </div>
        </header>

        <main className="flex-1">{children}</main>

        <footer className="border-t border-slate-200 bg-white py-5 mt-8">
          <div className="mx-auto flex max-w-[1440px] flex-col gap-2 px-4 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="inline-flex items-center gap-1 font-medium text-slate-700">
                <Database className="h-3.5 w-3.5 text-emerald-600" />
                Zero Google Maps Scraping
              </span>
              <span>•</span>
              <span>
                Data:{" "}
                <a
                  href="https://cdla.dev/permissive-2-0/"
                  target="_blank"
                  rel="noreferrer"
                  className="underline hover:text-slate-800"
                >
                  Overture Maps Foundation (CDLA-Permissive-2.0)
                </a>{" "}
                &amp;{" "}
                <a
                  href="https://www.openstreetmap.org/copyright"
                  target="_blank"
                  rel="noreferrer"
                  className="underline hover:text-slate-800"
                >
                  © OpenStreetMap contributors (ODbL-1.0)
                </a>
              </span>
            </div>
            <div>
              Listed business contacts only •{" "}
              <Link
                href="/removal-request"
                className="font-medium text-slate-700 underline hover:text-emerald-700"
              >
                Request Removal / Opt-Out
              </Link>
            </div>
          </div>
        </footer>
        </AuthProvider>
      </body>
    </html>
  );
}
