"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertCircle, Users } from "lucide-react";
import { AccessBanner } from "@/components/AccessBanner";
import {
  EditableLeadTable,
  type EditableFieldsPatch,
} from "@/components/EditableLeadTable";
import { EmptyState } from "@/components/EmptyState";
import type {
  PostSummaryItem,
  RecruitmentPartnerRow,
  ReviewState,
} from "@/lib/types";

export default function PartnersPage() {
  const [partners, setPartners] = useState<RecruitmentPartnerRow[]>([]);
  const [posts, setPosts] = useState<PostSummaryItem[]>([]);
  const [selectedPostId, setSelectedPostId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async (postFilter: string) => {
    try {
      const qs = postFilter ? `?post_id=${encodeURIComponent(postFilter)}` : "";
      const [partRes, postRes] = await Promise.all([
        fetch(`/api/partners${qs}`),
        fetch("/api/posts"),
      ]);
      if (!partRes.ok || !postRes.ok) {
        throw new Error("Failed to load recruitment partners.");
      }
      setPartners((await partRes.json()) as RecruitmentPartnerRow[]);
      setPosts((await postRes.json()) as PostSummaryItem[]);
      setError(null);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not fetch recruitment partners."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    const qs = selectedPostId
      ? `?post_id=${encodeURIComponent(selectedPostId)}`
      : "";
    Promise.all([fetch(`/api/partners${qs}`), fetch("/api/posts")])
      .then(async ([partRes, postRes]) => {
        if (!partRes.ok || !postRes.ok) {
          throw new Error("Failed to load recruitment partners.");
        }
        const [partData, postData] = await Promise.all([
          partRes.json() as Promise<RecruitmentPartnerRow[]>,
          postRes.json() as Promise<PostSummaryItem[]>,
        ]);
        if (cancelled) return;
        setPartners(partData);
        setPosts(postData);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Could not fetch recruitment partners."
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedPostId]);

  const handleUpdate = async (id: string, patch: EditableFieldsPatch) => {
    const res = await fetch(`/api/partners/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    if (!res.ok) throw new Error("Update failed.");
    await loadData(selectedPostId);
  };

  const handleDelete = async (id: string) => {
    const res = await fetch(`/api/partners/${id}`, { method: "DELETE" });
    if (!res.ok) throw new Error("Delete failed.");
    await loadData(selectedPostId);
  };

  const handleBulkDelete = async (ids: string[]) => {
    const res = await fetch("/api/partners/bulk-delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids }),
    });
    if (!res.ok) throw new Error("Bulk delete failed.");
    await loadData(selectedPostId);
  };

  const handleReviewStateChange = async (id: string, nextState: ReviewState) => {
    const res = await fetch(`/api/partners/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ review_state: nextState }),
    });
    if (!res.ok) throw new Error("Failed to update review state.");
    await loadData(selectedPostId);
  };

  const needsReviewCount = partners.filter(
    (p) => p.review_state === "needs_review"
  ).length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-[#1F1B2E]">
          Recruitment Partners
        </h1>
        <p className="mt-1 text-sm text-[#6B6880]">
          Recruitment agencies, staffing firms, C2C &amp; bench sales recruiters extracted from comments.
        </p>
      </div>

      {error && <AccessBanner tone="warning" message={error} />}

      {needsReviewCount > 0 && (
        <div className="flex items-center gap-2 rounded-2xl border border-[#F8CBB6] bg-[#FFE8DC]/75 px-4 py-2.5 text-xs text-[#5C1F08]">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            <strong>Needs review ({needsReviewCount})</strong> — medium-confidence matches. Expand or use Accept / Reject actions in the table below.
          </span>
        </div>
      )}

      {!loading && partners.length === 0 && !selectedPostId ? (
        <EmptyState
          icon={<Users className="h-5 w-5" aria-hidden="true" />}
          title="No recruitment partners identified yet"
          description="Analyse a LinkedIn post with comments in Analyse Post to extract verified recruitment partners here."
        />
      ) : (
        <EditableLeadTable
          title="Recruitment Partners"
          subtitle="Click SourceChips to inspect evidence; expand rows for confidence & signals; cross-post repeats flagged automatically"
          category="RECRUITMENT PARTNERS"
          records={partners}
          loading={loading}
          exportUrl={
            selectedPostId
              ? `/api/export/excel?post_id=${selectedPostId}`
              : "/api/export/excel"
          }
          emptyMessage="No recruitment partners identified in the available comments."
          postFilterOptions={posts}
          selectedPostFilter={selectedPostId}
          onPostFilterChange={(pid) => setSelectedPostId(pid)}
          onUpdate={handleUpdate}
          onDelete={handleDelete}
          onBulkDelete={handleBulkDelete}
          onReviewStateChange={handleReviewStateChange}
        />
      )}
    </div>
  );
}
