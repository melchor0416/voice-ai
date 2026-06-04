"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useKpi } from "@/lib/hooks";
import { formatCost, formatMs, latencyColor } from "@/lib/api";

const NAV = [
  {
    section: "Monitor",
    items: [
      { href: "/dashboard/live", label: "Live calls" },
      { href: "/dashboard/calls", label: "Call history" },
    ],
  },
  {
    section: "Intelligence",
    items: [
      { href: "/dashboard/ivr", label: "IVR paths" },
      { href: "/dashboard/agents", label: "Agents" },
    ],
  },
  {
    section: "Analytics",
    items: [{ href: "/dashboard/kpis", label: "KPI board" }],
  },
  {
    section: "Clinic",
    items: [{ href: "/dashboard/settings", label: "Settings" }],
  },
];

export function TopBar() {
  const { data: kpi } = useKpi();
  const active = kpi?.active_calls ?? 0;
  const p95 = kpi?.latency_p95_ms;
  const tier = kpi?.latency_tier;
  const cost = kpi?.cost_per_min_inbound ?? 0;

  return (
    <header className="topbar">
      <div className="topbar-inner">
        <div className="flex flex-col items-center gap-0.5 sm:flex-row sm:gap-3">
          <span className="topbar-brand">Voice AI</span>
          <span className="topbar-sub hidden sm:inline">·</span>
          <span className="topbar-sub">Operations</span>
          <span className="kchip kchip-amber">&lt;500ms target</span>
          <span className="kchip kchip-green">CEO cost/min</span>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-4 md:gap-6">
          <span className="topbar-stat text-green">
            <span className="live-dot h-2 w-2" />
            {active} active call{active !== 1 ? "s" : ""}
          </span>
          <span className={`topbar-stat ${latencyColor(tier, p95)}`}>
            p95: {formatMs(p95)}
          </span>
          <span className="topbar-stat text-green">{formatCost(cost)}/min</span>
        </div>
      </div>
    </header>
  );
}

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="w-48 shrink-0 border-r border-white/10 bg-[#0f1117] py-3 md:w-52">
      {NAV.map((group) => (
        <div key={group.section}>
          <div className="nav-section">{group.section}</div>
          {group.items.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`nav-item ${pathname === item.href || pathname.startsWith(item.href + "/") ? "nav-item-active" : ""}`}
            >
              {item.label}
            </Link>
          ))}
        </div>
      ))}
    </aside>
  );
}

export function DashboardShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-bg">
      <TopBar />
      <div className="flex flex-1 overflow-hidden">
        <Sidebar />
        <main className="flex-1 overflow-auto bg-bg p-5 md:p-8">
          <div className="mx-auto w-full max-w-5xl">{children}</div>
        </main>
      </div>
    </div>
  );
}
