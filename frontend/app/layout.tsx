import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MyCIS",
  description: "Council file alerts for Los Angeles."
};

export default function RootLayout({
  children
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

