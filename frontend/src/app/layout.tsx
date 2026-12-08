import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { SessionProvider } from "@/lib/session";
import "../styles/theme.css";
import "../styles/app.css";

export const metadata: Metadata = {
  title: { default: "Analytics Workbench", template: "%s | Analytics Workbench" },
  description: "A reproducible workbench for data teams: profile, clean, analyse, model and "
    + "report on your data, with every step recorded.",
};
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a className="skip" href="#main">Skip to content</a>
        <SessionProvider>{children}</SessionProvider>
      </body>
    </html>
  );
}
