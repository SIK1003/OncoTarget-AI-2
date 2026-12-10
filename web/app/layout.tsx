import type { Metadata } from "next";
import { Inter, Space_Grotesk } from "next/font/google";
import { Shell } from "@/components/Shell";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const grotesk = Space_Grotesk({ subsets: ["latin"], variable: "--font-grotesk" });

const DESCRIPTION = "Free early-access workspace that turns a cancer-research question into sourced targets, biomarkers, 3D structures, pathways and drug-gene records.";

export const metadata: Metadata = {
  metadataBase: new URL("https://oncotarget-ai.vercel.app"),
  title: "OncoTarget AI: cancer target and biomarker research",
  description: DESCRIPTION,
  openGraph: {
    title: "OncoTarget AI: cancer target and biomarker research",
    description: DESCRIPTION,
    url: "https://oncotarget-ai.vercel.app",
    siteName: "OncoTarget AI",
    type: "website",
  },
  twitter: { card: "summary", title: "OncoTarget AI", description: DESCRIPTION },
};

// Runs before the page paints so a saved or system theme never flashes the wrong colours.
const THEME_SCRIPT = `try{var t=localStorage.getItem("oncotarget.theme");var d=t==="dark"||((t===null||t==="system")&&window.matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.classList.toggle("dark",d)}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className={`${inter.variable} ${grotesk.variable} font-sans antialiased`}>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
