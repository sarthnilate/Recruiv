"use client";

import { useState } from "react";
import {
  ArrowRight,
  Briefcase,
  Database,
  FileSpreadsheet,
  Link2,
  Users,
} from "lucide-react";
import { AccessBanner } from "@/components/AccessBanner";
import { DataTable } from "@/components/DataTable";
import { ExportExcelControl } from "@/components/ExportExcelControl";
import { StatCard } from "@/components/StatCard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { validateLinkedInPostUrl } from "@/lib/linkedin-url";
import {
  SYNTHETIC_EMPLOYERS,
  SYNTHETIC_PARTNERS,
  SYNTHETIC_STATS,
} from "@/lib/synthetic-data";

export default function DashboardPage() {
  const [postUrl, setPostUrl] = useState("");
  const [urlError, setUrlError] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  const handleAnalyseSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setStatusNotice(null);

    const check = validateLinkedInPostUrl(postUrl);
    if (!check.valid) {
      setUrlError(check.error || "Invalid LinkedIn post URL.");
      return;
    }

    setUrlError(null);
    setStatusNotice(
      `Validated post URL (${check.normalizedUrl}). Content acquisition and extraction pipeline will connect in Phases 2–5.`
    );
  };

  const handleExportNotice = (sectionName: string) => {
    setStatusNotice(
      `Phase 1 preview: ${sectionName} Excel export (.xlsx with EMPLOYERS & RECRUITMENT PARTNERS sheets) will be wired in the Excel Export phase.`
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#1F1B2E]">
            LinkedIn Lead Extractor
          </h1>
          <p className="mt-1 text-sm text-[#6B6880]">
            Extract employer and recruitment partner information from LinkedIn posts.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="peach">SYNTHETIC Preview Data</Badge>
          <ExportExcelControl defaultScope="all" />
        </div>
      </div>

      <Card>
        <CardContent className="pt-6">
          <form onSubmit={handleAnalyseSubmit} noValidate className="space-y-3">
            <label
              htmlFor="linkedin-post-url"
              className="block text-xs font-semibold text-[#1F1B2E]"
            >
              LinkedIn Post URL
            </label>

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
                  className="h-11 pl-10 font-mono text-xs sm:text-sm"
                />
              </div>

              <Button type="submit" size="lg" className="sm:w-auto w-full">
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
                (<span className="font-mono">/pulse/</span> articles are not accepted).
              </p>
            )}
          </form>

          {statusNotice && (
            <AccessBanner
              tone="info"
              message={statusNotice}
              className="mt-4"
            />
          )}
        </CardContent>
      </Card>

      <section aria-label="Lead statistics" className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Total Posts Analysed"
          value={SYNTHETIC_STATS.totalPostsAnalysed}
          icon={<FileSpreadsheet className="h-4 w-4" aria-hidden="true" />}
          tone="lavender"
          hint="SYNTHETIC sample count"
        />
        <StatCard
          label="Total Employers"
          value={SYNTHETIC_STATS.totalEmployers}
          icon={<Briefcase className="h-4 w-4" aria-hidden="true" />}
          tone="surface"
          hint="Post authors (EMPLOYERS)"
        />
        <StatCard
          label="Total Recruitment Partners"
          value={SYNTHETIC_STATS.totalRecruitmentPartners}
          icon={<Users className="h-4 w-4" aria-hidden="true" />}
          tone="mint"
          hint="Staffing & C2C comments"
        />
        <StatCard
          label="Total Records"
          value={SYNTHETIC_STATS.totalRecords}
          icon={<Database className="h-4 w-4" aria-hidden="true" />}
          tone="peach"
          hint="SYNTHETIC total leads"
        />
      </section>

      <section aria-label="Extracted leads preview" className="space-y-6">
        <DataTable
          title="Employers"
          subtitle="Post authors extracted from supplied LinkedIn posts (SYNTHETIC placeholder data)"
          category="EMPLOYERS"
          rows={SYNTHETIC_EMPLOYERS}
          onExport={() => handleExportNotice("Employers")}
        />

        <DataTable
          title="Recruitment Partners"
          subtitle="Explicit recruitment agencies, staffing partners & bench sales recruiters (SYNTHETIC placeholder data)"
          category="RECRUITMENT PARTNERS"
          rows={SYNTHETIC_PARTNERS}
          onExport={() => handleExportNotice("Recruitment Partners")}
        />
      </section>
    </div>
  );
}
