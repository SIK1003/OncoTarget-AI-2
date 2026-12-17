"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Logo } from "@/components/Logo";
import { SessionChip } from "@/components/SessionChip";
import { ThemeToggle } from "@/components/ThemeToggle";

const LINKS = [
  ["Research workspace", "/"],
  ["Target explorer", "/targets"],
  ["Biomarker explorer", "/biomarkers"],
  ["Molecular explorer", "/molecular"],
  ["Pathway explorer", "/pathways"],
  ["Database enrichment", "/enrichment"],
  ["Literature library", "/literature"],
  ["Research reports", "/reports"],
  ["Saved research", "/saved"],
  ["Team workspace", "/team"],
  ["Subscription and usage", "/billing"],
  ["Account settings", "/account"],
  ["Validation metrics", "/quality"],
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [open, setOpen] = useState(false);

  return (
    <div className="min-h-screen md:grid md:h-screen md:grid-cols-[264px_1fr] md:overflow-hidden">
      {/* "dark" keeps the sidebar a deep navy in both themes. */}
      <aside className={`dark ${open ? "block" : "hidden"} border-b border-line bg-panel text-fg md:block md:h-screen md:overflow-y-auto md:border-b-0 md:border-r`}>
        <div className="px-5 py-6">
          <div className="flex items-center gap-3">
            <Logo size={52} className="shrink-0 text-fg" />
            <div className="font-display text-lg font-semibold tracking-tight">OncoTarget AI</div>
          </div>
          <p className="mt-3 text-xs leading-5 text-slate-400">
            Literature-backed target and biomarker research. Not a clinical decision system.
          </p>
        </div>
        <nav className="flex flex-col gap-0.5 px-3 pb-6" aria-label="Main">
          {LINKS.map(([label, href]) => {
            const active = path === href;
            return (
              <Link
                key={href}
                href={href}
                onClick={() => setOpen(false)}
                aria-current={active ? "page" : undefined}
                className={`relative rounded-lg px-3 py-2 text-sm ${active ? "bg-fg/10 font-medium text-fg" : "text-slate-300 hover:bg-fg/5 hover:text-fg"}`}
              >
                {active && <span className="absolute left-0 top-2 bottom-2 w-0.5 rounded-full bg-tide" aria-hidden="true" />}
                {label}
              </Link>
            );
          })}
        </nav>
      </aside>
      <div className="md:flex md:h-screen md:flex-col md:overflow-hidden">
        <header className="flex items-center justify-between gap-3 border-b border-line bg-ink/80 px-4 py-3 backdrop-blur md:px-8">
          <button className="rounded-md border border-line px-3 py-1 text-sm md:hidden" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
            Menu
          </button>
          <p className="hidden items-center gap-2 text-xs uppercase tracking-[0.16em] text-slate-400 sm:flex">
            Research workstation
            <span className="rounded-full border border-tide/50 bg-tide/10 px-2 py-0.5 text-[10px] font-semibold tracking-wider text-tide">Early access</span>
          </p>
          <div className="flex items-center gap-4">
            <SessionChip />
            <ThemeToggle />
            <Link href="/legal/terms" className="text-xs text-slate-400 underline hover:text-fg">Terms</Link>
          </div>
        </header>
        <main className="px-4 py-6 md:flex-1 md:overflow-y-auto md:px-8">
          <div key={path} className="page-in">{children}</div>
        </main>
      </div>
    </div>
  );
}
