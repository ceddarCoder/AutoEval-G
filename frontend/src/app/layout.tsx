import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AutoEval-G",
  description: "Trajectory-aware observability for autonomous AI systems",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
