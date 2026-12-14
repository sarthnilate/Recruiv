"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  ArrowRight,
  Briefcase,
  Database,
  FileSpreadsheet,
  Link2,
  Sparkles,
  Users,
} from "lucide-react";
import { DataTable, type LeadRow } from "@/components/DataTable";
import { EmptyState } from "@/components/EmptyState";
import { ExportExcelControl } from "@/components/ExportExcelControl";
import { StatCard } from "@/components/StatCard";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { validateLinkedInPostUrl } from "@/lib/linkedin-url";

interface DashboardStats {
  total_posts_analysed: number;
  total_employers: number;
  total_recruitment_partners: number;
  total_records: number;
}

export default function DashboardPage() {
  const router = useRouter();
  const [postUrl, setPostUrl] = useState("");
  const [urlError, setUrlError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [stats, setStats] = useState<DashboardStats>({
    total_posts_analysed: 0,
    total_employers: 0,
    total_recruitment_partners: 0,
    total_records: 0,
  });
  const [employers, setEmployers] = useState<LeadRow[]>([]);
  const [partners, setPartners] = useState<LeadRow[]>([]);

  useEffect(() => {
    let active = true;
    const loadDashboard = async () => {
      try {
        const [statsRes, empRes, partRes] = await Promise.all([
          fetch("/api/stats"),
          fetch("/api/employers"),
          fetch("/api/partners"),
        ]);
        if (!active) return;
        if (statsRes.ok) {
          setStats(await statsRes.json());
        }
        if (empRes.ok) {
          const empData = await empRes.json();
          setEmployers(Array.isArray(empData) ? empData : []);
        }
        if (partRes.ok) {
          const partData = await partRes.json();
          setPartners(Array.isArray(partData) ? partData : []);
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    loadDashboard();
    return () => {
      active = false;
    };
  }, []);

  const handleAnalyseSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const check = validateLinkedInPostUrl(postUrl);
    if (!check.valid) {
      setUrlError(check.error || "Invalid LinkedIn post URL.");
      return;
    }
    setUrlError(null);
    const targetUrl = check.normalizedUrl || postUrl.trim();
    router.push(`/analyse?url=${encodeURIComponent(targetUrl)}`);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#1F1B2E]">
            LinkedIn Lead Extractor
          </h1>
          <p className="mt-1 text-sm text-[#6B6880]">
            Extract employer and recruitment partner information from LinkedIn posts.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ExportExcelControl defaultScope="all" />
        </div>
      </div>

      <Card className="border-[#DDD6FE] bg-gradient-to-br from-[#FFFFFF] via-[#FFFFFF] to-[#EDE9FE]/35 shadow-sm">
        <CardContent className="pt-6">
          <form onSubmit={handleAnalyseSubmit} noValidate className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <label
                htmlFor="linkedin-post-url"
                className="block text-xs font-semibold text-[#1F1B2E]"
              >
                LinkedIn Post URL
              </label>
              <span className="inline-flex items-center gap-1 rounded-full bg-[#EDE9FE] px-2.5 py-0.5 text-[11px] font-medium text-[#5B3DF5]">
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                Paste-first &amp; Local
              </span>
            </div>

            <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
              <div className="relative flex-1">
                <Link2
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#6B6880]"
                  aria-hidden="true"
                />
                <Input
                  id="linkedin-post-url"
                  type="url"
                  value={postUrl}
                  onChange={(e) => {
                    setPostUrl(e.target.value);
                    if (urlError) setUrlError(null);
                  }}
                  placeholder="https://www.linkedin.com/posts/... or /feed/update/urn:li:activity:..."
                  aria-invalid={Boolean(urlError)}
                  aria-describedby={
                    urlError ? "linkedin-url-error" : "linkedin-url-hint"
                  }
                  className="h-11 bg-white pl-10 font-mono text-xs sm:text-sm"
                />
              </div>

              <Button type="submit" size="lg" className="w-full sm:w-auto">
                <span>Analyse Post</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>

            {urlError ? (
              <p
                id="linkedin-url-error"
                role="alert"
                className="text-xs font-medium text-[#9A2D0C]"
              >
                {urlError}
              </p>
            ) : (
              <p id="linkedin-url-hint" className="text-xs text-[#6B6880]">
                Accepts <span className="font-mono">linkedin.com/posts/...</span> and{" "}
                <span className="font-mono">/feed/update/urn:li:activity:...</span>{" "}
                (articles under <span className="font-mono">/pulse/</span> are not supported).
              </p>
            )}
          </form>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total Posts Analysed"
          value={loading ? "—" : stats.total_posts_analysed}
          icon={<FileSpreadsheet className="h-5 w-5" />}
        />
        <StatCard
          label="Total Employers"
          value={loading ? "—" : stats.total_employers}
          icon={<Briefcase className="h-5 w-5" />}
        />
        <StatCard
          label="Total Recruitment Partners"
          value={loading ? "—" : stats.total_recruitment_partners}
          icon={<Users className="h-5 w-5" />}
        />
        <StatCard
          label="Total Records"
          value={loading ? "—" : stats.total_records}
          icon={<Database className="h-5 w-5" />}
        />
      </div>

      {!loading && employers.length === 0 && partners.length === 0 ? (
        <EmptyState
          icon={<Briefcase className="h-6 w-6" />}
          title="No extracted leads yet"
          description="Paste a LinkedIn post URL above and click Analyse Post to extract employers and recruitment partners into your local database."
          action={
            <Link href="/analyse">
              <Button>
                Go to Analyse Post
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Button>
            </Link>
          }
        />
      ) : (
        <div className="space-y-6">
          <DataTable
            title="Employers"
            subtitle="Post authors extracted from your analysed LinkedIn posts"
            category="EMPLOYERS"
            rows={employers}
          />
          <DataTable
            title="Recruitment Partners"
            subtitle="Explicit staffing & recruitment agencies identified in comments"
            category="RECRUITMENT PARTNERS"
            rows={partners}
          />
        </div>
      )}
    </div>
  );
}
