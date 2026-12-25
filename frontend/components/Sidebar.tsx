"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useSession } from "./SessionProvider";

const LINKS = [
  { href: "/", label: "Dashboard" },
  { href: "/cases", label: "Cases" },
  { href: "/evaluation", label: "Evaluation" },
];

export function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { email, reload } = useSession();

  async function logOut() {
    await api("/auth/logout", {});
    reload();
    router.push("/");
  }

  return (
    <header className="flex flex-wrap items-center gap-x-4 gap-y-2 bg-brand px-4 py-3 text-sidebar md:sticky md:top-0 md:h-screen md:w-56 md:shrink-0 md:flex-col md:items-stretch md:px-3.5 md:py-6">
      <Link
        href="/"
        className="text-xl font-bold text-gold-light md:px-3 md:pb-5 md:text-[22px]"
      >
        PayTrace
      </Link>
      <nav className="order-3 flex w-full gap-1 md:order-none md:flex-col">
        {LINKS.map(({ href, label }) => {
          const active =
            href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={`flex min-h-11 items-center rounded-[7px] px-3 font-medium ${
                active
                  ? "bg-gold-light font-semibold text-ink"
                  : "hover:bg-link hover:text-white"
              }`}
            >
              {label}
            </Link>
          );
        })}
      </nav>
      <div className="ml-auto flex items-center gap-3 text-sm md:mt-auto md:ml-0 md:block md:space-y-3 md:px-3">
        {email ? (
          <>
            <p className="hidden break-all md:block">{email}</p>
            <button
              onClick={logOut}
              className="min-h-11 font-semibold text-white underline underline-offset-4"
            >
              Log out
            </button>
          </>
        ) : (
          <Link
            href="/login"
            className="flex min-h-11 items-center font-semibold text-white underline underline-offset-4"
          >
            Reviewer login
          </Link>
        )}
        <p className="hidden md:block">
          Synthetic data. All refunds are simulated.
        </p>
      </div>
    </header>
  );
}
