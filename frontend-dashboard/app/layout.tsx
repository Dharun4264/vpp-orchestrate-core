import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VPP Coordination Layer | Rajasthan Campus",
  description:
    "Virtual Power Plant software coordination dashboard — Smart India Hackathon 2026 PS 25105",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
