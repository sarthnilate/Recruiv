"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Briefcase,
  FileSpreadsheet,
  History,
  LayoutDashboard,
  Lock,
  Menu,
  SearchCheck,
  Settings,
  Users,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "./ui/badge";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/analyse", label: "Analyse Post", icon: SearchCheck },
  { href: "/employers", label: "Employers", icon: Briefcase },
  { href: "/partners", label: "Recruitment Partners", icon: Users },
  { href: "/history", label: "History", icon: History },
  { href: "/settings", label: "Settings", icon: Settings },
] as const;

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  const renderSidebarContent = (isMobile: boolean) => (
    <div className="flex h-full flex-col justify-between bg-[#FFFFFF] border-r border-[#ECE9F3] px-4 py-5">
      <div>
        <div className="flex items-center justify-between px-2 pb-6">
          <Link
            href="/"
            onClick={() => isMobile && setMobileOpen(false)}
            className="flex items-center gap-2.5 rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF]"
          >
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#EDE9FE] text-[#4C2EC4]">
              <FileSpreadsheet className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <span className="block text-base font-bold tracking-tight text-[#1F1B2E]">
                LeadFlow
              </span>
              <span className="block text-[11px] font-medium text-[#6B6880]">
                Personal Lead Workspace
              </span>
            </div>
          </Link>

          {isMobile && (
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg p-1.5 text-[#6B6880] hover:bg-[#EDE9FE]/50 hover:text-[#1F1B2E] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF]"
              aria-label="Close navigation menu"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          )}
        </div>

        <nav aria-label="Primary navigation" className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive =
              item.href === "/"
                ? pathname === "/"
                : pathname.startsWith(item.href);

            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => isMobile && setMobileOpen(false)}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2.5 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF]",
                  isActive
                    ? "bg-[#EDE9FE] text-[#4C2EC4]"
                    : "text-[#6B6880] hover:bg-[#FAFAF7] hover:text-[#1F1B2E]"
                )}
              >
                <Icon
                  className={cn(
                    "h-4 w-4 shrink-0",
                    isActive ? "text-[#7C5CFF]" : "text-[#6B6880]"
                  )}
                  aria-hidden="true"
                />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="pt-4 border-t border-[#ECE9F3]">
        <div className="flex items-center justify-between rounded-xl bg-[#FAFAF7] border border-[#ECE9F3] px-3 py-2.5">
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[#1F1B2E]">
            <Lock className="h-3.5 w-3.5 text-[#7C5CFF]" aria-hidden="true" />
            Local only
          </span>
          <Badge tone="mint">Private</Badge>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#FAFAF7] text-[#1F1B2E]">
      <aside className="hidden lg:block lg:w-64 lg:shrink-0">
        <div className="sticky top-0 h-screen">{renderSidebarContent(false)}</div>
      </aside>

      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation drawer"
        >
          <div
            className="fixed inset-0 bg-[#1F1B2E]/25 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 w-72 max-w-[82vw] h-full">
            {renderSidebarContent(true)}
          </div>
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 border-b border-[#ECE9F3] bg-[#FFFFFF]/90 backdrop-blur-sm">
          <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3.5 sm:px-8">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                className="lg:hidden rounded-xl border border-[#ECE9F3] bg-[#FFFFFF] p-2 text-[#1F1B2E] hover:bg-[#FAFAF7] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF]"
                aria-label="Open navigation menu"
                aria-expanded={mobileOpen}
              >
                <Menu className="h-4 w-4" aria-hidden="true" />
              </button>
              <div className="min-w-0">
                <p className="text-sm font-semibold text-[#1F1B2E] truncate">
                  LeadFlow
                </p>
                <p className="text-xs text-[#6B6880] truncate">
                  Single-user LinkedIn lead extraction &amp; Excel organizer
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <Badge tone="lavender">Phase 1 Preview</Badge>
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
