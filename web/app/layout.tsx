import type { Metadata } from "next";
import "./globals.css";
import Link from "next/link";

export const metadata: Metadata = {
  title: "NTH Connection Maker",
  description: "Neurotech Hub PI Intelligence Dashboard",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen" style={{ background: "var(--background)", color: "var(--foreground)" }}>
        <nav
          className="border-b px-6 py-3 flex items-center gap-8 text-sm font-medium"
          style={{ background: "var(--card)", borderColor: "var(--border)" }}
        >
          <Link href="/" className="text-indigo-400 font-bold text-base tracking-tight">
            NTH Connection Maker
          </Link>
          <Link href="/" className="text-gray-300 hover:text-white transition-colors">
            PIs
          </Link>
          <Link href="/matches" className="text-gray-300 hover:text-white transition-colors">
            Matches
          </Link>
          <Link href="/newsletters" className="text-gray-300 hover:text-white transition-colors">
            Newsletters
          </Link>
        </nav>
        <main className="px-6 py-8 max-w-7xl mx-auto">{children}</main>
      </body>
    </html>
  );
}
