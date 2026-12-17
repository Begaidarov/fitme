import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { geist, geistMono } from "./fonts";
import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "FitMe — подойдёт ли размер с маркетплейса",
  description:
    "Загрузите скрин размерной сетки и укажите свои параметры — ИИ-стилист подскажет размер и как сядет вещь.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#f2f2f2",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru" className={`${geist.variable} ${geistMono.variable}`}>
      <body className="min-h-screen font-sans">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
