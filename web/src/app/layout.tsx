import type { Metadata } from "next";
import { IBM_Plex_Mono, Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";

const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-jakarta",
  display: "swap",
});

const plexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-plex-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "TailGuard | Evidence-Grounded Solana AI Agent",
  description:
    "Evidence-grounded risk intelligence and policy enforcement for autonomous Solana agents. Discover long-tail assets, investigate on-chain evidence, and enforce policy before transactions.",
  icons: {
    icon: "/brand/favicon.png",
    apple: "/brand/app-icon-192.png",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning className={`${jakarta.variable} ${plexMono.variable} dark`}>
      <body suppressHydrationWarning className="antialiased selection:bg-[#14F195]/25 selection:text-white">
        {children}
      </body>
    </html>
  );
}
