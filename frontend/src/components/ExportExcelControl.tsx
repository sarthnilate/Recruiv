"use client";

import { useState } from "react";
import { Download } from "lucide-react";
import { Button } from "./ui/button";

export type ExportScope = "current" | "selected" | "all";

interface ExportExcelControlProps {
  currentPostId?: string | null;
  selectedPostIds?: string[];
  defaultScope?: ExportScope;
}

export function ExportExcelControl({
  currentPostId,
  selectedPostIds = [],
  defaultScope,
}: ExportExcelControlProps) {
  const initialScope: ExportScope =
    defaultScope ||
    (currentPostId
      ? "current"
      : selectedPostIds.length > 0
        ? "selected"
        : "all");

  const [scope, setScope] = useState<ExportScope>(initialScope);

  const effectiveScope: ExportScope =
    scope === "current" && !currentPostId
      ? "all"
      : scope === "selected" && selectedPostIds.length === 0
        ? "all"
        : scope;

  const buildUrl = () => {
    if (effectiveScope === "current" && currentPostId) {
      return `/api/export/excel?post_id=${encodeURIComponent(currentPostId)}`;
    }
    if (effectiveScope === "selected" && selectedPostIds.length > 0) {
      return `/api/export/excel?post_ids=${encodeURIComponent(selectedPostIds.join(","))}`;
    }
    return "/api/export/excel";
  };

  return (
    <div className="inline-flex items-center gap-1.5">
      <select
        aria-label="Excel export scope"
        value={effectiveScope}
        onChange={(e) => setScope(e.target.value as ExportScope)}
        className="h-9 rounded-xl border border-[#ECE9F3] bg-[#FFFFFF] px-2.5 text-xs text-[#1F1B2E] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF]"
      >
        {currentPostId && <option value="current">Current post</option>}
        {selectedPostIds.length > 0 && (
          <option value="selected">
            Selected ({selectedPostIds.length})
          </option>
        )}
        <option value="all">All posts</option>
      </select>

      <a href={buildUrl()} download>
        <Button type="button" variant="outline" size="sm" className="h-9">
          <Download className="h-3.5 w-3.5 text-[#7C5CFF]" aria-hidden="true" />
          Export Excel
        </Button>
      </a>
    </div>
  );
}
