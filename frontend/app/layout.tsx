import { ClerkProvider } from "@clerk/nextjs";
import type { Metadata } from "next";
import Script from "next/script";
import type { ReactNode } from "react";
import { ThemeToggle } from "./components/ThemeToggle";
import "./globals.css";

export const metadata: Metadata = {
  title: "EzPath Client Portal",
  description: "Review and categorize transactions securely.",
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  const app = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY
    ? <ClerkProvider>{children}</ClerkProvider>
    : children;
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <Script id="theme-preference" strategy="beforeInteractive">
          {`if (localStorage.getItem("ezpath-theme") === "dark") document.documentElement.dataset.theme = "dark";`}
        </Script>
      </head>
      <body>
        <ThemeToggle />
        {app}
      </body>
    </html>
  );
}
