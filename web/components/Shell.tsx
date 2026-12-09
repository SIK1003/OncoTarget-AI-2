"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

const LINKS = [
  ["Research workspace", "/"],
  ["Target explorer", "/targets"],
  ["Biomarker explorer", "/biomarkers"],
  ["Molecular explorer", "/molecular"],
  ["Pathway explorer", "/pathways"],
  ["Database enrichment", "/enrichment"],
  ["Literature library", "/literature"],
  ["Research reports", "/reports"],
  ["Team workspace", "/team"],
  ["Subscription and usage", "/billing"],
  ["Account settings", "/account"],
  ["Validation metrics", "/quality"],
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [open, setOpen] = useState(false);

  return (
    <div className="min-h-screen md:grid md:h-screen md:grid-cols-[260px_1fr] md:overflow-hidden">
      <aside className={`${open ? "block" : "hidden"} border-b border-line bg-[#0b1626] md:block md:h-screen md:overflow-y-auto md:border-b-0 md:border-r`}>
        <div className="px-5 py-6">
          <div className="font-display text-lg font-semibold tracking-tight">OncoTarget AI</div>
          <p className="mt-2 text-xs leading-5 text-slate-400">
            Literature-backed target and biomarker research. Not a clinical decision system.
          </p>
        </div>
        <nav className="flex flex-col px-3 pb-6">
          {LINKS.map(([label, href]) => (
            <Link
              key={href}
              href={href}
              onClick={() => setOpen(false)}
              className={`rounded-lg px-3 py-2 text-sm ${path === href ? "bg-white/10 text-white" : "text-slate-300 hover:bg-white/5"}`}
            >
              {label}
            </Link>
          ))}
        </nav>
      </aside>
      <div className="md:flex md:h-screen md:flex-col md:overflow-hidden">
        <header className="flex items-center justify-between border-b border-line px-4 py-3 md:px-8">
          <button className="rounded-md border border-line px-3 py-1 text-sm md:hidden" onClick={() => setOpen((value) => !value)}>
            Menu
          </button>
          <p className="text-xs uppercase tracking-[0.16em] text-slate-400">Research workstation</p>
          <Link href="/legal/terms" className="text-xs text-slate-400 underline">Terms</Link>
        </header>
        <main className="px-4 py-6 md:flex-1 md:overflow-y-auto md:px-8">{children}</main>
      </div>
    </div>
  );
}
