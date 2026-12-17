import { Geist, Geist_Mono } from "next/font/google";

export const geist = Geist({
  subsets: ["latin", "cyrillic"],
  weight: ["300", "400", "500", "600"],
  variable: "--font-geist",
  display: "swap",
});

export const geistMono = Geist_Mono({
  subsets: ["latin", "cyrillic"],
  weight: ["500"],
  variable: "--font-geist-mono",
  display: "swap",
});
