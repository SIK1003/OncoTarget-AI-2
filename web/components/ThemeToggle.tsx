"use client";

import { useEffect, useState } from "react";

type Choice = "light" | "dark" | "system";

const KEY = "oncotarget.theme";
const OPTIONS: { value: Choice; label: string }[] = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "system", label: "Auto" },
];

function read(): Choice {
  try {
    const stored = window.localStorage.getItem(KEY);
    return stored === "light" || stored === "dark" ? stored : "system";
  } catch {
    return "system";
  }
}

function apply(choice: Choice) {
  let dark = choice === "dark";
  if (choice === "system") {
    try {
      dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    } catch {
      dark = false;
    }
  }
  document.documentElement.classList.toggle("dark", dark);
}

export function ThemeToggle() {
  const [choice, setChoice] = useState<Choice>("system");

  useEffect(() => {
    setChoice(read());
  }, []);

  // In Auto mode, follow the device when it switches between light and dark.
  useEffect(() => {
    if (choice !== "system") return;
    let query: MediaQueryList;
    try {
      query = window.matchMedia("(prefers-color-scheme: dark)");
    } catch {
      return;
    }
    const onChange = () => apply("system");
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, [choice]);

  function pick(next: Choice) {
    setChoice(next);
    const root = document.documentElement;
    root.classList.add("theme-anim");
    window.setTimeout(() => root.classList.remove("theme-anim"), 350);
    apply(next);
    try {
      if (next === "system") window.localStorage.removeItem(KEY);
      else window.localStorage.setItem(KEY, next);
    } catch {
      // Storage can be blocked; the choice still applies for this visit.
    }
  }

  return (
    <div role="group" aria-label="Colour theme" className="inline-flex rounded-full border border-line bg-field p-0.5 text-xs">
      {OPTIONS.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={choice === option.value}
          onClick={() => pick(option.value)}
          className={`rounded-full px-3 py-1 ${choice === option.value ? "bg-tide font-semibold text-on-accent" : "text-slate-400 hover:text-fg"}`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
