import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Native Intelligence",
  description: "Native Ads Intelligence Miner — Argentina",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="pt-BR">
      <body>{children}</body>
    </html>
  );
}
