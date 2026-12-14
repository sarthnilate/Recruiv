"use client";

import { useCallback, useEffect, useId, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Download,
  ExternalLink,
  Eye,
  History as HistoryIcon,
  RefreshCw,
  Search,
  Trash2,
} from "lucide-react";
import { AccessBanner } from "@/components/AccessBanner";
import { EmptyState } from "@/components/EmptyState";
import { ExportExcelControl } from "@/components/ExportExcelControl";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { PostSummaryItem } from "@/lib/types";
import { formatDate } from "@/lib/utils";

export default function HistoryPage() {
  const router = useRouter();
  const searchId = useId();
  const [posts, setPosts] = useState<PostSummaryItem[]>([]);
  const [search, setSearch] = useState("");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadPosts = useCallback(async () => {
    try {
      const res = await fetch("/api/posts");
      if (!res.ok) throw new Error("Failed to load post history.");
      setPosts((await res.json()) as PostSummaryItem[]);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load history.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/posts")
      .then(async (res) => {
        if (!res.ok) throw new Error("Failed to load post history.");
        return (await res.json()) as PostSummaryItem[];
      })
      .then((data) => {
        if (!cancelled) {
          setPosts(data);
          setError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Could not load history."
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const filteredPosts = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return posts;
    return posts.filter((p) =>
      [p.url, p.author_name, p.post_content, p.status, p.content_mode]
        .join(" ")
        .toLowerCase()
        .includes(q)
    );
  }, [posts, search]);

  const handleDeletePost = async (id: string) => {
    const res = await fetch(`/api/posts/${id}`, { method: "DELETE" });
    if (res.ok) {
      setSelectedIds((prev) => prev.filter((x) => x !== id));
      await loadPosts();
    }
  };

  const handleReanalyse = (post: PostSummaryItem) => {
    const confirmed = window.confirm(
      "Re-analysing will replace this post's existing extracted records. Continue?"
    );
    if (!confirmed) return;
    router.push(`/analyse?reanalyse_post_id=${encodeURIComponent(post.id)}`);
  };

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-[#1F1B2E]">
            History
          </h1>
          <p className="mt-1 text-sm text-[#6B6880]">
            Previously analysed LinkedIn post URLs — open, re-analyse, export, or delete.
          </p>
        </div>
        <ExportExcelControl selectedPostIds={selectedIds} />
      </div>

      {error && <AccessBanner tone="warning" message={error} />}

      {loading ? (
        <Card>
          <CardContent className="py-10 text-center text-xs text-[#6B6880]">
            Loading analysis history...
          </CardContent>
        </Card>
      ) : posts.length === 0 ? (
        <EmptyState
          icon={<HistoryIcon className="h-5 w-5" aria-hidden="true" />}
          title="No analysis history yet"
          description="Every analysed LinkedIn post URL, author, comment count, and timestamp will be retained here."
        />
      ) : (
        <Card>
          <CardHeader className="border-b border-[#ECE9F3]">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-semibold text-[#1F1B2E]">
                  Analysed Posts ({filteredPosts.length})
                </h2>
                <p className="text-xs text-[#6B6880]">
                  Select posts to export a subset, or search by URL / author.
                </p>
              </div>

              <div className="relative w-full sm:w-64">
                <label htmlFor={searchId} className="sr-only">
                  Search history
                </label>
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#6B6880]"
                  aria-hidden="true"
                />
                <Input
                  id={searchId}
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search URL, author, text..."
                  className="h-9 pl-8 text-xs"
                />
              </div>
            </div>
          </CardHeader>

          <CardContent className="p-0">
            {filteredPosts.length === 0 ? (
              <div className="px-6 py-10 text-center text-xs text-[#6B6880]">
                No analysed posts match your search.
              </div>
            ) : (
              <div className="divide-y divide-[#ECE9F3]">
                {filteredPosts.map((post) => (
                  <div
                    key={post.id}
                    className="flex flex-col gap-3 px-6 py-4 hover:bg-[#FAFAF7] transition-colors sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="flex items-start gap-3 min-w-0">
                      <input
                        type="checkbox"
                        aria-label={`Select post by ${post.author_name}`}
                        checked={selectedIds.includes(post.id)}
                        onChange={() => toggleSelect(post.id)}
                        className="mt-1 h-4 w-4 accent-[#7C5CFF] cursor-pointer"
                      />
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-[#1F1B2E]">
                            {post.author_name}
                          </span>
                          <Badge tone="lavender">
                            {post.employer_count} Employer
                          </Badge>
                          <Badge tone="mint">
                            {post.partner_count} Partners
                          </Badge>
                          <Badge tone="neutral">
                            {post.comments_count} Comments
                          </Badge>
                          <Badge tone="neutral">{post.status}</Badge>
                        </div>
                        <a
                          href={post.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 font-mono text-[11px] text-[#4C2EC4] hover:underline max-w-full truncate"
                        >
                          <span className="truncate">{post.url}</span>
                          <ExternalLink
                            className="h-3 w-3 shrink-0"
                            aria-hidden="true"
                          />
                        </a>
                        <p className="text-xs text-[#6B6880] line-clamp-1">
                          {post.post_content}
                        </p>
                        <p className="text-[11px] text-[#6B6880]">
                          {formatDate(post.analysed_at)} · mode: {post.content_mode}
                        </p>
                      </div>
                    </div>

                    <div className="flex flex-wrap shrink-0 items-center gap-2">
                      <Link href={`/analyse?post_id=${post.id}`}>
                        <Button variant="secondary" size="sm">
                          <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                          Open
                        </Button>
                      </Link>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => handleReanalyse(post)}
                      >
                        <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                        Re-analyse
                      </Button>
                      <a
                        href={`/api/export/excel?post_id=${encodeURIComponent(post.id)}`}
                        download
                      >
                        <Button variant="outline" size="sm">
                          <Download className="h-3.5 w-3.5" aria-hidden="true" />
                          Excel
                        </Button>
                      </a>
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => handleDeletePost(post.id)}
                        aria-label={`Delete post ${post.author_name}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
