import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#07111c",
        panel: "#101b2c",
        line: "rgba(232,238,247,0.12)",
        tide: "#7ee0d0",
        iris: "#9aa8ff",
      },
      fontFamily: {
        sans: ["var(--font-inter)", "sans-serif"],
        display: ["var(--font-grotesk)", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
