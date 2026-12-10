import type { Config } from "tailwindcss";

const token = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        ink: token("ink"),
        panel: token("panel"),
        field: token("field"),
        fg: token("fg"),
        line: "var(--line)",
        tide: token("tide"),
        "on-accent": token("on-accent"),
        iris: token("iris"),
        citron: token("citron"),
        danger: token("danger"),
        warn: token("warn"),
        slate: {
          300: token("slate-300"),
          400: token("slate-400"),
          500: token("slate-500"),
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "sans-serif"],
        display: ["var(--font-display)", "Georgia", "serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
