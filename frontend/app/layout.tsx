import "@fontsource-variable/inter";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SessionProvider } from "@/components/SessionProvider";
import { Sidebar } from "@/components/Sidebar";
import "./globals.css";

export const metadata: Metadata = {
  title: "PayTrace",
  description:
    "Finds payments that do not match, explains why, and asks a person before fixing them.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="md:flex">
        <SessionProvider>
          <Sidebar />
          <main className="mx-auto w-full max-w-7xl min-w-0 px-4 py-6 md:px-9 md:py-7">
            {children}
          </main>
        </SessionProvider>
      </body>
    </html>
  );
}
