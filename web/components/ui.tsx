"use client";

import { useEffect, useState } from "react";

export const field = "w-full rounded-lg border border-line bg-field px-3 py-2 text-sm placeholder:text-slate-500";
export const plain = "rounded-full border border-line px-4 py-2 text-sm hover:border-tide/60 disabled:cursor-not-allowed disabled:opacity-60";
export const strong = "rounded-full bg-tide px-4 py-2 text-sm font-semibold text-on-accent hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-60";

export function Spinner() {
  return <span aria-hidden="true" className="inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent align-[-2px]" />;
}

// Success and error messages look different and are announced to screen readers.
export function Notice({ text, ok }: { text: string; ok: boolean }) {
  if (!text) return null;
  return (
    <p
      role={ok ? "status" : "alert"}
      className={`rounded-lg border p-3 text-sm ${ok ? "border-tide/40 bg-tide/10" : "border-danger/40 bg-danger/10"}`}
    >
      {text}
    </p>
  );
}

// Masked by default. "Show" is a deliberate, short peek: it hides again after 10 seconds,
// when focus leaves the field, when the tab is hidden, and when the value is cleared.
const PEEK_MS = 10_000;

export function PasswordField({ value, onChange, placeholder, autoComplete, label }: { value: string; onChange: (value: string) => void; placeholder: string; autoComplete: "current-password" | "new-password"; label?: string }) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!shown) return;
    const timer = window.setTimeout(() => setShown(false), PEEK_MS);
    const hideWhenAway = () => {
      if (document.hidden) setShown(false);
    };
    document.addEventListener("visibilitychange", hideWhenAway);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", hideWhenAway);
    };
  }, [shown]);
  useEffect(() => {
    if (value === "") setShown(false);
  }, [value]);
  return (
    <div
      className="relative"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setShown(false);
      }}
    >
      <input
        type={shown ? "text" : "password"}
        value={value}
        autoComplete={autoComplete}
        autoCapitalize="none"
        autoCorrect="off"
        spellCheck={false}
        aria-label={label ?? placeholder}
        onChange={(event) => onChange(event.target.value)}
        className={`${field} pr-16`}
        placeholder={placeholder}
      />
      <button
        type="button"
        onMouseDown={(event) => event.preventDefault()}
        onClick={() => setShown((current) => !current)}
        aria-pressed={shown}
        aria-label={shown ? "Hide password" : "Show password"}
        className="absolute inset-y-0 right-2 my-auto h-7 rounded-md px-2 text-xs text-slate-400 hover:text-fg"
      >
        {shown ? "Hide" : "Show"}
      </button>
    </div>
  );
}

export function Card({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-panel p-6">
      <h2 className="font-display text-xl">{title}</h2>
      {hint && <p className="mt-1 text-xs text-slate-400">{hint}</p>}
      <div className="mt-5 grid gap-4">{children}</div>
    </section>
  );
}

export function Group({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-2">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      {children}
    </div>
  );
}

// Red error box. When the API says sign-in is needed, it also offers a link to the account page.
export function ErrorNote({ text, className = "" }: { text: string; className?: string }) {
  if (!text) return null;
  const needsSignIn = /sign in/i.test(text);
  return (
    <p role="alert" className={`rounded-lg border border-danger/40 bg-danger/10 p-3 text-sm ${className}`}>
      {text}
      {needsSignIn && (
        <>
          {" "}
          <a href="/account" className="font-medium underline">Go to Account</a>
        </>
      )}
    </p>
  );
}
