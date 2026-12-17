"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiGet, AUTH_EVENT, clearToken, hasToken } from "@/lib/api";

type State = { kind: "checking" } | { kind: "out" } | { kind: "in"; email: string | null; name: string | null };

// Header chip: shows who is signed in with a Sign out button, or a Sign in link.
export function SessionChip() {
  const [state, setState] = useState<State>({ kind: "checking" });

  const refresh = useCallback(async () => {
    if (!hasToken()) {
      setState({ kind: "out" });
      return;
    }
    try {
      const me = await apiGet<{ email: string; name?: string | null }>("/auth/me");
      setState({ kind: "in", email: me.email, name: me.name ?? null });
    } catch (exc) {
      const text = exc instanceof Error ? exc.message : "";
      if (/sign in is required/i.test(text)) {
        clearToken(); // also fires AUTH_EVENT, which lands back here as "out"
        setState({ kind: "out" });
      } else {
        // Network trouble: the token may still be good, so do not sign the person out.
        setState({ kind: "in", email: null, name: null });
      }
    }
  }, []);

  useEffect(() => {
    void refresh();
    window.addEventListener(AUTH_EVENT, refresh);
    return () => window.removeEventListener(AUTH_EVENT, refresh);
  }, [refresh]);

  if (state.kind === "checking") return <span className="h-6 w-24" aria-hidden="true" />;
  if (state.kind === "out") {
    return (
      <Link href="/account" className="whitespace-nowrap rounded-full border border-line px-3 py-1 text-xs font-medium text-fg hover:bg-fg/5">
        Sign in
      </Link>
    );
  }
  return (
    <div className="flex items-center gap-2 text-xs" data-testid="session-chip">
      <span className="hidden max-w-[16rem] truncate text-slate-400 sm:inline" title={state.email ?? undefined}>
        {state.name || state.email ? `Signed in as ${state.name || state.email}` : "Signed in"}
      </span>
      <button type="button" onClick={() => clearToken()} className="whitespace-nowrap rounded-full border border-line px-3 py-1 font-medium text-fg hover:bg-fg/5">
        Sign out
      </button>
    </div>
  );
}
