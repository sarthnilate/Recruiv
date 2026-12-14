"use client";

import { useId, useMemo, useState } from "react";
import { ArrowUpDown, Download, ExternalLink, Search } from "lucide-react";
import { cn, isUrl } from "@/lib/utils";
import { SourceChip } from "./SourceChip";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader } from "./ui/card";
import { Input } from "./ui/input";

export interface LeadRow {
  id: string;
  name: string;
  email: string;
  contact_number: string;
  company_name: string;
  linkedin_profile_url: string;
  post_url: string;
  remark: "EMPLOYERS" | "RECRUITMENT PARTNERS";
  source_ref: "post" | "author_profile" | "user_provided" | `comment:${number}`;
  is_synthetic?: boolean;
}

interface DataTableProps {
  title: string;
  subtitle: string;
  category: "EMPLOYERS" | "RECRUITMENT PARTNERS";
  rows: LeadRow[];
  onExport?: () => void;
  exportLabel?: string;
}

type SortKey = "name" | "email" | "company_name";

export function DataTable({
  title,
  subtitle,
  category,
  rows,
  onExport,
  exportLabel = "Export Excel",
}: DataTableProps) {
  const searchId = useId();
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<SortKey>("name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = q
      ? rows.filter((r) =>
          [
            r.name,
            r.email,
            r.contact_number,
            r.company_name,
            r.linkedin_profile_url,
            r.post_url,
          ]
            .join(" ")
            .toLowerCase()
            .includes(q)
        )
      : [...rows];

    list.sort((a, b) => {
      const av = a[sortBy].toLowerCase();
      const bv = b[sortBy].toLowerCase();
      if (av < bv) return sortDir === "asc" ? -1 : 1;
      if (av > bv) return sortDir === "asc" ? 1 : -1;
      return 0;
    });
    return list;
  }, [rows, search, sortBy, sortDir]);

  const toggleSort = (key: SortKey) => {
    if (sortBy === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(key);
      setSortDir("asc");
    }
  };

  const isEmployer = category === "EMPLOYERS";

  return (
    <Card className="overflow-hidden">
      <CardHeader className="border-b border-[#ECE9F3] bg-[#FFFFFF]">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-semibold text-[#1F1B2E]">{title}</h2>
              <Badge tone={isEmployer ? "lavender" : "mint"}>
                {filteredRows.length}
              </Badge>
              {rows.some((r) => r.is_synthetic) && (
                <Badge tone="peach">SYNTHETIC</Badge>
              )}
            </div>
            <p className="mt-0.5 text-xs text-[#6B6880]">{subtitle}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-full sm:w-56">
              <label htmlFor={searchId} className="sr-only">
                Search {title}
              </label>
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#6B6880]"
                aria-hidden="true"
              />
              <Input
                id={searchId}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={`Search ${title.toLowerCase()}...`}
                className="h-9 pl-8 text-xs"
              />
            </div>

            <Button
              type="button"
              variant="outline"
              size="sm"
              className="h-9"
              onClick={onExport}
            >
              <Download className="h-3.5 w-3.5 text-[#7C5CFF]" aria-hidden="true" />
              {exportLabel}
            </Button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="p-0">
        {filteredRows.length === 0 ? (
          <div className="px-6 py-10 text-center text-xs text-[#6B6880]">
            No matching {title.toLowerCase()} records found.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#ECE9F3] bg-[#FAFAF7] text-[11px] font-semibold uppercase tracking-wider text-[#6B6880]">
                  <th className="px-4 py-3 w-12">S.No.</th>
                  <th className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => toggleSort("name")}
                      className="inline-flex items-center gap-1 hover:text-[#1F1B2E] cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] rounded"
                    >
                      Name <ArrowUpDown className="h-3 w-3" aria-hidden="true" />
                    </button>
                  </th>
                  <th className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => toggleSort("email")}
                      className="inline-flex items-center gap-1 hover:text-[#1F1B2E] cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] rounded"
                    >
                      Email <ArrowUpDown className="h-3 w-3" aria-hidden="true" />
                    </button>
                  </th>
                  <th className="px-4 py-3">Contact Number</th>
                  <th className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => toggleSort("company_name")}
                      className="inline-flex items-center gap-1 hover:text-[#1F1B2E] cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] rounded"
                    >
                      Company Name{" "}
                      <ArrowUpDown className="h-3 w-3" aria-hidden="true" />
                    </button>
                  </th>
                  <th className="px-4 py-3">LinkedIn Profile URL</th>
                  <th className="px-4 py-3">Post URL</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3">Remark</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ECE9F3]">
                {filteredRows.map((row, idx) => (
                  <tr
                    key={row.id}
                    className="hover:bg-[#EDE9FE]/20 transition-colors"
                  >
                    <td className="px-4 py-3 font-medium text-[#6B6880]">
                      {idx + 1}
                    </td>
                    <td className="px-4 py-3 font-semibold text-[#1F1B2E]">
                      {row.name}
                    </td>
                    <td className="px-4 py-3">
                      <MonoValue value={row.email} />
                    </td>
                    <td className="px-4 py-3">
                      <MonoValue value={row.contact_number} />
                    </td>
                    <td className="px-4 py-3 text-[#1F1B2E]">
                      {row.company_name === "Can't Find" ? (
                        <span className="italic text-[#6B6880]">
                          Can&apos;t Find
                        </span>
                      ) : (
                        row.company_name
                      )}
                    </td>
                    <td className="px-4 py-3 max-w-[180px] truncate">
                      {isUrl(row.linkedin_profile_url) ? (
                        <a
                          href={row.linkedin_profile_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 font-mono text-[11px] text-[#4C2EC4] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] rounded"
                          title={row.linkedin_profile_url}
                        >
                          <span className="truncate max-w-[140px]">
                            {row.linkedin_profile_url.replace("https://www.", "")}
                          </span>
                          <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                        </a>
                      ) : (
                        <MonoValue value={row.linkedin_profile_url} />
                      )}
                    </td>
                    <td className="px-4 py-3 max-w-[170px] truncate">
                      <a
                        href={row.post_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 font-mono text-[11px] text-[#6B6880] hover:text-[#4C2EC4] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] rounded"
                        title={row.post_url}
                      >
                        <span className="truncate max-w-[130px]">View Post</span>
                        <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
                      </a>
                    </td>
                    <td className="px-4 py-3">
                      <SourceChip sourceRef={row.source_ref} />
                    </td>
                    <td className="px-4 py-3">
                      <Badge tone={isEmployer ? "lavender" : "mint"}>
                        {row.remark}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function MonoValue({ value }: { value: string }) {
  const isMissing = !value || value === "Can't Find";
  return (
    <span
      className={cn(
        "font-mono text-[11px]",
        isMissing ? "italic text-[#6B6880]" : "text-[#1F1B2E]"
      )}
    >
      {value || "Can't Find"}
    </span>
  );
}
