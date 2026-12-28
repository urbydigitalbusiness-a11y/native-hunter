import type { Metadata } from "next";
import "./globals.css";
import Shell from "@/components/Shell";

export const metadata: Metadata = {
  title: "Native Intelligence",
  description: "Native Ads Intelligence Miner — Argentina",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="pt-BR">
      <body><Shell>{children}</Shell></body>
    </html>
  );
}
