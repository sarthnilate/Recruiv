"use client";

import { useCallback, useEffect, useState } from "react";
import { Briefcase } from "lucide-react";
import { AccessBanner } from "@/components/AccessBanner";
import {
  EditableLeadTable,
  type EditableFieldsPatch,
} from "@/components/EditableLeadTable";
import { EmptyState } from "@/components/EmptyState";
import type { EmployerRow, PostSummaryItem } from "@/lib/types";

export default function EmployersPage() {
  const [employers, setEmployers] = useState<EmployerRow[]>([]);
  const [posts, setPosts] = useState<PostSummaryItem[]>([]);
  const [selectedPostId, setSelectedPostId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async (postFilter: string) => {
    try {
      const qs = postFilter ? `?post_id=${encodeURIComponent(postFilter)}` : "";
      const [empRes, postRes] = await Promise.all([
        fetch(`/api/employers${qs}`),
        fetch("/api/posts"),
      ]);
      if (!empRes.ok || !postRes.ok) {
        throw new Error("Failed to load employer records.");
      }
      setEmployers((await empRes.json()) as EmployerRow[]);
      setPosts((await postRes.json()) as PostSummaryItem[]);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not fetch employers.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    const qs = selectedPostId
      ? `?post_id=${encodeURIComponent(selectedPostId)}`
      : "";
    Promise.all([fetch(`/api/employers${qs}`), fetch("/api/posts")])
      .then(async ([empRes, postRes]) => {
        if (!empRes.ok || !postRes.ok) {
          throw new Error("Failed to load employer records.");
        }
        const [empData, postData] = await Promise.all([
          empRes.json() as Promise<EmployerRow[]>,
          postRes.json() as Promise<PostSummaryItem[]>,
        ]);
        if (cancelled) return;
        setEmployers(empData);
        setPosts(postData);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Could not fetch employers."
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
    const res = await fetch(`/api/employers/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    if (!res.ok) throw new Error("Update failed.");
    await loadData(selectedPostId);
  };

  const handleDelete = async (id: string) => {
    const res = await fetch(`/api/employers/${id}`, { method: "DELETE" });
    if (!res.ok) throw new Error("Delete failed.");
    await loadData(selectedPostId);
  };

  const handleBulkDelete = async (ids: string[]) => {
    const res = await fetch("/api/employers/bulk-delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids }),
    });
    if (!res.ok) throw new Error("Bulk delete failed.");
    await loadData(selectedPostId);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-[#1F1B2E]">
          Employers
        </h1>
        <p className="mt-1 text-sm text-[#6B6880]">
          Post authors extracted as EMPLOYERS across your analysed LinkedIn posts.
        </p>
      </div>

      {error && <AccessBanner tone="warning" message={error} />}

      {!loading && employers.length === 0 && !selectedPostId ? (
        <EmptyState
          icon={<Briefcase className="h-5 w-5" aria-hidden="true" />}
          title="No stored employer records yet"
          description="Analyse a LinkedIn post in Analyse Post to extract and store employer records here."
        />
      ) : (
        <EditableLeadTable
          title="Employers"
          subtitle="Search, sort, filter by post, inline edit (Enter/Esc), undo, or bulk delete"
          category="EMPLOYERS"
          records={employers}
          loading={loading}
          exportUrl={
            selectedPostId
              ? `/api/export/excel?post_id=${selectedPostId}`
              : "/api/export/excel"
          }
          postFilterOptions={posts}
          selectedPostFilter={selectedPostId}
          onPostFilterChange={(pid) => setSelectedPostId(pid)}
          onUpdate={handleUpdate}
          onDelete={handleDelete}
          onBulkDelete={handleBulkDelete}
        />
      )}
    </div>
  );
}
