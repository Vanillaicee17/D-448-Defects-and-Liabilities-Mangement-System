"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { logout } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { ROLE_LABEL, SessionContext } from "@/lib/session";
import type { Me, Role } from "@/lib/types";
import { Alert, Button, Loading, cx } from "./ui";

const ALL: Role[] = ["Admin", "GuaranteeDept", "OverseeingTeam", "Vendor"];

const NAV: { href: string; label: string; icon: string; roles: Role[] }[] = [
  { href: "/", label: "Dashboard", icon: "▦", roles: ALL },
  { href: "/defects", label: "Defects", icon: "⚠", roles: ["GuaranteeDept", "OverseeingTeam", "Vendor"] },
  { href: "/defects/new", label: "Report defect", icon: "＋", roles: ["OverseeingTeam"] },
  { href: "/vessels", label: "Vessels", icon: "⚓", roles: ["GuaranteeDept", "OverseeingTeam"] },
  { href: "/equipment", label: "Equipment", icon: "⚙", roles: ["Admin", "GuaranteeDept", "OverseeingTeam"] },
  { href: "/vendors", label: "Vendors", icon: "🏭", roles: ["Admin", "GuaranteeDept", "OverseeingTeam"] },
  { href: "/users", label: "Users", icon: "👤", roles: ["Admin"] },
  { href: "/assistant", label: "AI assistant", icon: "✦", roles: ["GuaranteeDept", "OverseeingTeam", "Vendor"] },
];

function isActive(pathname: string, href: string) {
  if (href === "/") return pathname === "/";
  if (href === "/defects") return pathname === "/defects" || /^\/defects\/\d+/.test(pathname);
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function AppShell({ children }: { children: ReactNode }) {
  const me = useApi<Me>("/auth/me");
  const pathname = usePathname();
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);

  async function signOut() {
    await logout();
    router.replace("/login");
  }

  if (me.error) {
    return (
      <div className="mx-auto mt-24 max-w-md space-y-4 p-6">
        <Alert title="Couldn't load your session">{me.error}</Alert>
        <Button variant="secondary" onClick={signOut}>Back to sign in</Button>
      </div>
    );
  }
  if (!me.data) return <Loading label="Loading your workspace…" />;

  const user = me.data;
  const items = NAV.filter((n) => n.roles.includes(user.role));

  const nav = (
    <nav className="flex-1 space-y-1 px-3 py-4">
      {items.map((item) => (
        <Link
          key={item.href}
          href={item.href}
          onClick={() => setMenuOpen(false)}
          className={cx(
            "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
            isActive(pathname, item.href) ? "bg-white/10 text-white" : "text-slate-300 hover:bg-white/5 hover:text-white",
          )}
        >
          <span className="w-5 text-center" aria-hidden>{item.icon}</span>
          {item.label}
        </Link>
      ))}
    </nav>
  );

  const profile = (
    <div className="border-t border-white/10 p-4">
      <p className="truncate text-sm font-medium text-white">{user.name ?? user.email}</p>
      <p className="truncate text-xs text-slate-400">
        {ROLE_LABEL[user.role]}
        {user.role === "Vendor" ? (user.vendor_name ? ` · ${user.vendor_name}` : "") : user.organisation ? ` · ${user.organisation}` : ""}
      </p>
      <button onClick={signOut} className="mt-3 text-xs font-medium text-slate-300 hover:text-white">
        Sign out →
      </button>
    </div>
  );

  const brand = (
    <div className="flex items-center gap-2.5 px-5 py-5">
      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500 text-sm font-bold text-white">D</div>
      <div>
        <p className="text-sm font-semibold text-white">D-448</p>
        <p className="text-[11px] leading-tight text-slate-400">Defects &amp; Liabilities</p>
      </div>
    </div>
  );

  return (
    <SessionContext.Provider value={user}>
      <div className="min-h-screen bg-slate-50">
        {/* Desktop sidebar */}
        <aside className="fixed inset-y-0 left-0 hidden w-64 flex-col bg-slate-900 md:flex">
          {brand}
          {nav}
          {profile}
        </aside>

        {/* Mobile top bar */}
        <div className="sticky top-0 z-40 flex items-center justify-between bg-slate-900 px-4 py-3 md:hidden">
          <p className="text-sm font-semibold text-white">D-448</p>
          <button onClick={() => setMenuOpen((o) => !o)} className="text-sm text-slate-200" aria-expanded={menuOpen}>
            {menuOpen ? "Close" : "Menu"}
          </button>
        </div>
        {menuOpen && (
          <div className="fixed inset-0 top-11 z-30 flex flex-col bg-slate-900 md:hidden">
            {nav}
            {profile}
          </div>
        )}

        <main className="md:pl-64">
          <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">{children}</div>
        </main>
      </div>
    </SessionContext.Provider>
  );
}
