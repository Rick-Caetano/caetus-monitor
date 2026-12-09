import type { Metadata, Viewport } from "next";
import { Bricolage_Grotesque, JetBrains_Mono, Source_Sans_3 } from "next/font/google";
import "./globals.css";

const titulo = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-titulo", weight: ["600", "700"] });
const texto = Source_Sans_3({ subsets: ["latin"], variable: "--font-texto" });
const numero = JetBrains_Mono({ subsets: ["latin"], variable: "--font-numero", weight: ["500", "600", "700"] });

export const metadata: Metadata = {
  title: "Caetus Monitor",
  description: "O que mudou nos serviços, no mercado e no mundo, e o que afeta você.",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#e9edf0" },
    { media: "(prefers-color-scheme: dark)", color: "#0f171d" },
  ],
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="pt-BR" className={`${titulo.variable} ${texto.variable} ${numero.variable}`}>
      <body>{children}</body>
    </html>
  );
}
