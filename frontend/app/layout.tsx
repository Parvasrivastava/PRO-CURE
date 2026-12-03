import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Noto_Sans_Devanagari, Space_Grotesk } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";
import { AskGemmy } from "@/components/AskGemmy";
import { Footer } from "@/components/Footer";
import { Header } from "@/components/Header";
import { Providers } from "@/components/Providers";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const grotesk = Space_Grotesk({ subsets: ["latin"], variable: "--font-grotesk", display: "swap" });
const jbmono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jbmono", display: "swap" });
const deva = Noto_Sans_Devanagari({ subsets: ["devanagari"], weight: ["500", "700", "900"], variable: "--font-deva", display: "swap" });

export const metadata: Metadata = {
  title: "PRO-cure",
  description: "One shared compliance and audit service for India's public procurement portals.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning className={`${inter.variable} ${grotesk.variable} ${jbmono.variable} ${deva.variable}`}>
      <body className="min-h-screen text-slate-900 antialiased dark:text-slate-100">
        <Providers>
          <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2 focus:text-brand-900">
            Skip to main content
          </a>
          <Header />
          <main id="main" className="mx-auto max-w-7xl px-4 py-8">{children}</main>
          <Footer />
          <AskGemmy />
        </Providers>
      </body>
    </html>
  );
}
