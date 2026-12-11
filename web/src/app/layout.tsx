import type { Metadata } from "next";
import "./globals.css";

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
    <html lang="en" suppressHydrationWarning className="dark">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap"
        />
      </head>
      <body suppressHydrationWarning className="antialiased selection:bg-[#14F195]/25 selection:text-white">
        {children}
      </body>
    </html>
  );
}
