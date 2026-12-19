import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";

import { SessionProvider } from "@/components/Session";
import { ServiceWorker } from "@/components/ServiceWorker";
import { I18nProvider } from "@/lib/i18n";

import "./globals.css";

export const metadata: Metadata = {
  title: "JCA-DPRS – Maamulka Magaalada Jigjiga",
  description: "District Performance Reporting System – Jigjiga City Administration",
  manifest: "/manifest.webmanifest",
  icons: { icon: [{ url: "/icon.svg", type: "image/svg+xml" }, { url: "/icon-192.png", sizes: "192x192" }],
    apple: "/apple-touch-icon.png" },
  appleWebApp: { capable: true, title: "JCA-DPRS", statusBarStyle: "default" },
};
export const viewport: Viewport = { themeColor: "#0e3d7e", width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  await headers(); // render per request so the CSP nonce from middleware is applied
  return (
    <html lang="so">
      <body>
        <I18nProvider>
          <SessionProvider>{children}</SessionProvider>
        </I18nProvider>
        <ServiceWorker />
      </body>
    </html>
  );
}
