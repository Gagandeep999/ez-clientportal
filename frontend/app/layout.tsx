import { ClerkProvider } from "@clerk/nextjs";
import type { Metadata } from "next";
import type { ReactNode } from "react";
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
    <html lang="en">
      <body>{app}</body>
    </html>
  );
}
