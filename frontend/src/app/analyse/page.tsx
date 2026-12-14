"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Briefcase,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardPaste,
  ExternalLink,
  FileUp,
  Image as ImageIcon,
  Link2,
  Loader2,
  MessageSquare,
  Split,
  Users,
} from "lucide-react";
import { AccessBanner } from "@/components/AccessBanner";
import { ExportExcelControl } from "@/components/ExportExcelControl";
import {
  EditableLeadTable,
  type EditableFieldsPatch,
} from "@/components/EditableLeadTable";
import {
  SplitReviewEditor,
  type SplitParseData,
} from "@/components/SplitReviewEditor";
import { StatCard } from "@/components/StatCard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { validateLinkedInPostUrl } from "@/lib/linkedin-url";
import type { PostDetailItem, ReviewState } from "@/lib/types";
import { cn } from "@/lib/utils";

type AcquireMode = "paste" | "file" | "screenshot";

interface AcquiredComment {
  index: number;
  author_name?: string | null;
  author_profile_url?: string | null;
  headline?: string | null;
  text: string;
}

interface AccessReport {
  post: "ok" | "missing";
  comments: string;
  author_contact_info: "provided" | "not_provided";
  mode: "paste" | "file" | "screenshot" | "api";
  notes: string[];
  requires_review: boolean;
  comments_count: number;
  summary_text: string;
}

interface AcquiredContent {
  post_url: string;
  post_text: string;
  author_name?: string | null;
  author_profile_url?: string | null;
  author_company?: string | null;
  author_contact_info?: string | null;
  comments: AcquiredComment[];
  access: AccessReport;
}

interface ExtractionSummary {
  engine_label: string;
  total_comments_processed: number;
  accepted_partners_count: number;
  needs_review_partners_count: number;
  dropped_low_confidence_count: number;
  rejected_hallucination_count: number;
  duplicates_removed_count: number;
}

interface AnalyseResponseData {
  status: string;
  message?: string | null;
  existing_post_id?: string | null;
  existing_analysed_at?: string | null;
  comments_notice?: string | null;
  partners_notice?: string | null;
  extraction_summary?: ExtractionSummary | null;
  post?: PostDetailItem | null;
}

const SYNTHETIC_PAGE_BLOB = [
  "Maya Lin • 2nd",
  "VP of Engineering at NovaPay Systems",
  "3h • Edited",
  "SYNTHETIC: We are hiring a Staff Backend Engineer at NovaPay Systems! Reach me at maya.lin [at] novapay [dot] example or +1 (415) 555-0188. Release v2.4.18 starts 2026-12-14.",
  "142 reactions · 3 comments",
  "Like",
  "Comment",
  "Repost",
  "Send",
  "Most relevant",
  "Daniel Brooks • 2nd",
  "Managing Partner at Apex Tech Staffing",
  "2h",
  "SYNTHETIC: We are an IT staffing partner with vetted Go engineers ready on C2C. Email daniel@apextechstaffing.example or +91 98200 12345 https://www.linkedin.com/in/daniel-brooks-synthetic",
  "Like",
  "Reply",
  "Riya Patel • 3rd+",
  "Software Engineer",
  "1h",
  "SYNTHETIC: Interested! Looking for a job, please see ref ORD-2026-88412901.",
  "Like",
  "Reply",
  "Carlos Vega • 2nd",
  "Bench Sales Recruiter at Summit Talent Solutions",
  "45m",
  "SYNTHETIC: We provide staffing support with 4 consultants available immediately. Contact cvega (at) summittalent (dot) example",
  "Like",
  "Reply",
  "Neha Kapoor • 2nd",
  "Recruiter",
  "20m",
  "SYNTHETIC: Consultancy with engineers available.",
  "Like",
  "Reply",
  "Load more comments",
].join("\n");

export default function AnalysePostPage() {
  const urlId = useId();
  const captureBoxRef = useRef<HTMLTextAreaElement | null>(null);

  const [mode, setMode] = useState<AcquireMode>("paste");
  const [postUrl, setPostUrl] = useState("");
  const [urlError, setUrlError] = useState<string | null>(null);

  const [rawBlobMode, setRawBlobMode] = useState(true);
  const [rawBlob, setRawBlob] = useState("");
  const [postText, setPostText] = useState("");
  const [commentsText, setCommentsText] = useState("");
  const [authorName, setAuthorName] = useState("");
  const [authorCompany, setAuthorCompany] = useState("");
  const [authorProfileUrl, setAuthorProfileUrl] = useState("");
  const [authorContactInfo, setAuthorContactInfo] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [ocrReviewedText, setOcrReviewedText] = useState("");
  const [ocrConfirmed, setOcrConfirmed] = useState(false);

  const [loading, setLoading] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [acquired, setAcquired] = useState<AcquiredContent | null>(null);
  const [splitData, setSplitData] = useState<SplitParseData | null>(null);
  const [analysisResult, setAnalysisResult] =
    useState<AnalyseResponseData | null>(null);
  const [resultTab, setResultTab] = useState<"employer" | "partners">(
    "employer"
  );
  const [postCollapsed, setPostCollapsed] = useState(true);
  const [duplicateNotice, setDuplicateNotice] = useState<{
    message: string;
    postId: string;
  } | null>(null);
  const [replaceExisting, setReplaceExisting] = useState(false);

  const loadSavedPost = useCallback(async (postId: string) => {
    const res = await fetch(`/api/posts/${postId}`);
    if (!res.ok) return;
    const post = (await res.json()) as PostDetailItem;
    setAnalysisResult({
      status: post.status,
      comments_notice: post.access_note || null,
      partners_notice:
        post.recruitment_partners.length === 0
          ? "No recruitment partners identified in the available comments."
          : null,
      post,
    });
  }, []);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const pid = params.get("post_id");
    const reanalyseId = params.get("reanalyse_post_id");
    let cancelled = false;
    if (pid) {
      fetch(`/api/posts/${pid}`)
        .then((res) => (res.ok ? res.json() : null))
        .then((post: PostDetailItem | null) => {
          if (!post || cancelled) return;
          setAnalysisResult({
            status: post.status,
            comments_notice: post.access_note || null,
            partners_notice:
              post.recruitment_partners.length === 0
                ? "No recruitment partners identified in the available comments."
                : null,
            post,
          });
        })
        .catch(() => {});
    } else if (reanalyseId) {
      fetch(`/api/posts/${reanalyseId}`)
        .then((res) => (res.ok ? res.json() : null))
        .then((post: PostDetailItem | null) => {
          if (!post || cancelled) return;
          setMode("paste");
          setRawBlobMode(false);
          setPostUrl(post.url);
          setAuthorName(post.author_name === "Can't Find" ? "" : post.author_name);
          setPostText(post.post_content);
          setReplaceExisting(true);
        })
        .catch(() => {});
    }
    return () => {
      cancelled = true;
    };
  }, []);

  // Keyboard shortcut: Ctrl+V on Analyse page focuses Capture Box and pastes
  useEffect(() => {
    const isEditableTarget = (target: EventTarget | null) => {
      if (!(target instanceof HTMLElement)) return false;
      const tag = target.tagName.toLowerCase();
      return (
        tag === "input" ||
        tag === "textarea" ||
        tag === "select" ||
        target.isContentEditable
      );
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.key.toLowerCase() === "v" && !isEditableTarget(e.target)) {
        setMode("paste");
        setRawBlobMode(true);
        requestAnimationFrame(() => {
          captureBoxRef.current?.focus();
        });
        if (navigator.clipboard?.readText) {
          navigator.clipboard
            .readText()
            .then((clip) => {
              if (clip) {
                setRawBlob((prev) => (prev ? `${prev}\n${clip}` : clip));
              }
            })
            .catch(() => {});
        }
      }
    };

    const handlePaste = (e: ClipboardEvent) => {
      if (isEditableTarget(e.target)) return;
      const clip = e.clipboardData?.getData("text/plain");
      if (!clip) return;
      e.preventDefault();
      setMode("paste");
      setRawBlobMode(true);
      setRawBlob((prev) => (prev ? `${prev}\n${clip}` : clip));
      requestAnimationFrame(() => {
        captureBoxRef.current?.focus();
      });
    };

    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("paste", handlePaste);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("paste", handlePaste);
    };
  }, []);

  const handleLoadSynthetic = () => {
    setMode("paste");
    setRawBlobMode(true);
    setUrlError(null);
    setApiError(null);
    setPostUrl(
      "https://www.linkedin.com/posts/maya-lin-synthetic_hiring-backend-activity-724891234567890?utm_source=share"
    );
    setRawBlob(SYNTHETIC_PAGE_BLOB);
    setAuthorName("");
    setAuthorCompany("");
    setAuthorProfileUrl("");
    setAuthorContactInfo("");
    setPostText("");
    setCommentsText("");
    setAcquired(null);
    setSplitData(null);
    setAnalysisResult(null);
  };

  const runDeterministicSplit = async (blobText: string) => {
    const res = await fetch("/api/posts/parse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw_blob: blobText }),
    });
    if (!res.ok) {
      throw new Error(`Parse failed (${res.status})`);
    }
    const parsed = (await res.json()) as SplitParseData;
    setSplitData(parsed);
    return parsed;
  };

  const handleAcquireAndParse = async (e: React.FormEvent) => {
    e.preventDefault();
    setApiError(null);
    setAnalysisResult(null);

    const check = validateLinkedInPostUrl(postUrl);
    if (!check.valid) {
      setUrlError(check.error || "Invalid LinkedIn post URL.");
      return;
    }
    setUrlError(null);
    setLoading(true);
    setOcrConfirmed(false);

    try {
      const normalizedUrl = check.normalizedUrl || postUrl.trim();

      if (mode === "paste" && rawBlobMode && rawBlob.trim()) {
        const parsed = await runDeterministicSplit(rawBlob.trim());
        const res = await fetch("/api/posts/acquire", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            post_url: normalizedUrl,
            mode: "paste",
            post_text: parsed.post_body || undefined,
            author_name: parsed.author_name || authorName.trim() || undefined,
            author_company:
              parsed.author_company || authorCompany.trim() || undefined,
            author_profile_url: authorProfileUrl.trim() || undefined,
            author_contact_info: authorContactInfo.trim() || undefined,
            comments_text:
              parsed.comments.length > 0
                ? parsed.comments
                    .map((c) =>
                      [c.author_name, c.headline, c.text]
                        .filter(Boolean)
                        .join("\n")
                    )
                    .join("\n---\n")
                : undefined,
          }),
        });
        if (!res.ok) throw new Error(`Acquire failed (${res.status})`);
        setAcquired((await res.json()) as AcquiredContent);
        return;
      }

      let res: Response;
      if (mode === "file" || (mode === "screenshot" && selectedFile)) {
        const fd = new FormData();
        fd.append("post_url", normalizedUrl);
        fd.append("mode", mode);
        if (authorName.trim()) fd.append("author_name", authorName.trim());
        if (authorCompany.trim()) fd.append("author_company", authorCompany.trim());
        if (authorProfileUrl.trim())
          fd.append("author_profile_url", authorProfileUrl.trim());
        if (authorContactInfo.trim())
          fd.append("author_contact_info", authorContactInfo.trim());
        if (commentsText.trim()) fd.append("comments_text", commentsText.trim());
        if (ocrReviewedText.trim())
          fd.append("ocr_reviewed_text", ocrReviewedText.trim());
        if (selectedFile) fd.append("file", selectedFile);

        res = await fetch("/api/posts/acquire", { method: "POST", body: fd });
      } else {
        res = await fetch("/api/posts/acquire", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            post_url: normalizedUrl,
            mode,
            post_text: postText.trim() || undefined,
            comments_text: commentsText.trim() || undefined,
            author_name: authorName.trim() || undefined,
            author_company: authorCompany.trim() || undefined,
            author_profile_url: authorProfileUrl.trim() || undefined,
            author_contact_info: authorContactInfo.trim() || undefined,
            ocr_reviewed_text: ocrReviewedText.trim() || undefined,
          }),
        });
      }

      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(
          typeof errBody?.detail === "string"
            ? errBody.detail
            : `Acquire failed (${res.status})`
        );
      }

      const data = (await res.json()) as AcquiredContent;
      setAcquired(data);
      if (data.access.mode === "screenshot" && data.post_text) {
        setOcrReviewedText(data.post_text);
      }

      if (data.post_text) {
        const parseRes = await fetch("/api/posts/parse", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            post_body: data.post_text,
            author_name: data.author_name,
            author_company: data.author_company,
            comments: data.comments.map((c) => ({
              index: c.index,
              author_name: c.author_name,
              headline: c.headline,
              text: c.text,
              author_profile_url: c.author_profile_url,
            })),
          }),
        });
        if (parseRes.ok) {
          setSplitData((await parseRes.json()) as SplitParseData);
        }
      } else {
        setSplitData(null);
      }
    } catch (err) {
      setApiError(
        err instanceof Error ? err.message : "Failed to acquire & parse post."
      );
    } finally {
      setLoading(false);
    }
  };

  const handleRunExtraction = async (forceReplace?: boolean) => {
    if (!splitData || !acquired) return;
    if (acquired.access.requires_review && !ocrConfirmed) {
      setApiError("Please confirm the OCR text review before running extraction.");
      return;
    }

    setApiError(null);
    setDuplicateNotice(null);
    setExtracting(true);
    try {
      const res = await fetch("/api/analyse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          post_url: acquired.post_url,
          post_content: splitData.post_body,
          author_name: splitData.author_name || authorName.trim() || undefined,
          author_company:
            splitData.author_company || authorCompany.trim() || undefined,
          author_profile_url: authorProfileUrl.trim() || undefined,
          author_contact_info: authorContactInfo.trim() || undefined,
          replace_existing: forceReplace ?? replaceExisting,
          comments: splitData.comments.map((c) => ({
            author_name: c.author_name || undefined,
            author_headline: c.headline || undefined,
            author_profile_url: c.author_profile_url || undefined,
            text: c.text,
          })),
        }),
      });

      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(
          typeof errBody?.detail === "string"
            ? errBody.detail
            : `Extraction failed (${res.status})`
        );
      }

      const data = (await res.json()) as AnalyseResponseData;
      if (data.status === "already_analysed" && data.existing_post_id) {
        setDuplicateNotice({
          message: data.message || "You analysed this post earlier.",
          postId: data.existing_post_id,
        });
        return;
      }
      setReplaceExisting(false);
      setAnalysisResult(data);
    } catch (err) {
      setApiError(
        err instanceof Error ? err.message : "Extraction pipeline failed."
      );
    } finally {
      setExtracting(false);
    }
  };

  const refreshActivePost = async () => {
    if (analysisResult?.post?.id) {
      await loadSavedPost(analysisResult.post.id);
    }
  };

  const handleUpdateEmployer = async (id: string, patch: EditableFieldsPatch) => {
    const res = await fetch(`/api/employers/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    if (!res.ok) throw new Error("Failed to update employer.");
    await refreshActivePost();
  };

  const handleDeleteEmployer = async (id: string) => {
    const res = await fetch(`/api/employers/${id}`, { method: "DELETE" });
    if (!res.ok) throw new Error("Failed to delete employer.");
    await refreshActivePost();
  };

  const handleUpdatePartner = async (id: string, patch: EditableFieldsPatch) => {
    const res = await fetch(`/api/partners/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    if (!res.ok) throw new Error("Failed to update partner.");
    await refreshActivePost();
  };

  const handleDeletePartner = async (id: string) => {
    const res = await fetch(`/api/partners/${id}`, { method: "DELETE" });
    if (!res.ok) throw new Error("Failed to delete partner.");
    await refreshActivePost();
  };

  const handleReviewStateChange = async (id: string, nextState: ReviewState) => {
    const res = await fetch(`/api/partners/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ review_state: nextState }),
    });
    if (!res.ok) throw new Error("Failed to update review state.");
    await refreshActivePost();
  };

  const bannerTone =
    acquired?.access.post === "missing"
      ? "warning"
      : acquired?.access.comments === "missing"
        ? "info"
        : "success";

  const activePost = analysisResult?.post || null;
  const needsReviewCount = activePost
    ? activePost.recruitment_partners.filter(
        (p) => p.review_state === "needs_review"
      ).length
    : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-[#1F1B2E]">
            Analyse Post
          </h1>
          <p className="mt-1 text-sm text-[#6B6880]">
            Acquire content, check the deterministic split, edit extracted leads, and inspect source evidence. Press{" "}
            <kbd className="rounded border border-[#ECE9F3] bg-[#FFFFFF] px-1.5 py-0.5 font-mono text-[11px] text-[#1F1B2E]">
              Ctrl+V
            </kbd>{" "}
            to focus &amp; paste into the Capture Box.
          </p>
        </div>

        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={handleLoadSynthetic}
        >
          Load SYNTHETIC Page Blob
        </Button>
      </div>

      <Card>
        <CardHeader className="border-b border-[#ECE9F3]">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div
              role="tablist"
              aria-label="Content access mode"
              className="inline-flex rounded-xl border border-[#ECE9F3] bg-[#FAFAF7] p-1"
            >
              {(
                [
                  { id: "paste", label: "Paste", icon: ClipboardPaste },
                  { id: "file", label: "Import file", icon: FileUp },
                  { id: "screenshot", label: "Screenshot", icon: ImageIcon },
                ] as const
              ).map((tab) => {
                const Icon = tab.icon;
                const active = mode === tab.id;
                return (
                  <button
                    key={tab.id}
                    role="tab"
                    type="button"
                    aria-selected={active}
                    onClick={() => {
                      setMode(tab.id);
                      setSelectedFile(null);
                      setApiError(null);
                    }}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-medium transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF]",
                      active
                        ? "bg-[#FFFFFF] text-[#4C2EC4] shadow-2xs border border-[#ECE9F3]"
                        : "text-[#6B6880] hover:text-[#1F1B2E]"
                    )}
                  >
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                    {tab.label}
                  </button>
                );
              })}
            </div>

            <Badge tone="neutral">Evidence Guard Active</Badge>
          </div>
        </CardHeader>

        <CardContent className="pt-5">
          <form onSubmit={handleAcquireAndParse} noValidate className="space-y-4">
            <div>
              <label
                htmlFor={urlId}
                className="mb-1.5 block text-xs font-semibold text-[#1F1B2E]"
              >
                LinkedIn Post URL
              </label>
              <div className="relative">
                <Link2
                  className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#6B6880]"
                  aria-hidden="true"
                />
                <Input
                  id={urlId}
                  type="url"
                  value={postUrl}
                  onChange={(e) => {
                    setPostUrl(e.target.value);
                    if (urlError) setUrlError(null);
                  }}
                  placeholder="https://www.linkedin.com/posts/... or /feed/update/urn:li:activity:..."
                  className="pl-10 font-mono text-xs"
                  aria-invalid={Boolean(urlError)}
                />
              </div>
              {urlError && (
                <p role="alert" className="mt-1.5 text-xs font-medium text-[#9A2D0C]">
                  {urlError}
                </p>
              )}
            </div>

            {mode === "paste" && (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setRawBlobMode(true)}
                    className={cn(
                      "rounded-lg border px-3 py-1.5 text-xs font-medium cursor-pointer",
                      rawBlobMode
                        ? "border-[#DDD6FE] bg-[#EDE9FE] text-[#4C2EC4]"
                        : "border-[#ECE9F3] bg-[#FFFFFF] text-[#6B6880]"
                    )}
                  >
                    Full Page Blob (Capture Box)
                  </button>
                  <button
                    type="button"
                    onClick={() => setRawBlobMode(false)}
                    className={cn(
                      "rounded-lg border px-3 py-1.5 text-xs font-medium cursor-pointer",
                      !rawBlobMode
                        ? "border-[#DDD6FE] bg-[#EDE9FE] text-[#4C2EC4]"
                        : "border-[#ECE9F3] bg-[#FFFFFF] text-[#6B6880]"
                    )}
                  >
                    Separate Post &amp; Comments
                  </button>
                </div>

                {rawBlobMode ? (
                  <div>
                    <label
                      htmlFor="capture-box"
                      className="mb-1 block text-xs font-medium text-[#1F1B2E]"
                    >
                      Capture Box — Copied LinkedIn Post + Comments Blob
                    </label>
                    <Textarea
                      id="capture-box"
                      ref={captureBoxRef}
                      rows={6}
                      value={rawBlob}
                      onChange={(e) => setRawBlob(e.target.value)}
                      placeholder="Paste the full text copied from the LinkedIn post page (Ctrl+V focuses here)..."
                    />
                  </div>
                ) : (
                  <div className="space-y-3">
                    <div>
                      <label className="mb-1 block text-xs font-medium text-[#1F1B2E]">
                        Post Content
                      </label>
                      <Textarea
                        rows={4}
                        value={postText}
                        onChange={(e) => setPostText(e.target.value)}
                        placeholder="Paste the accessible LinkedIn post text here..."
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-[#1F1B2E]">
                        Comments (separate blocks with --- or a blank line)
                      </label>
                      <Textarea
                        rows={5}
                        value={commentsText}
                        onChange={(e) => setCommentsText(e.target.value)}
                        placeholder={"Name\nHeadline\nComment text...\n---\nNext comment..."}
                      />
                    </div>
                  </div>
                )}
              </div>
            )}

            {mode === "file" && (
              <div className="rounded-2xl border border-dashed border-[#ECE9F3] bg-[#FAFAF7] p-5 space-y-2">
                <label className="block text-xs font-semibold text-[#1F1B2E]">
                  Import Saved File (.txt, .md, .json, .csv, .html)
                </label>
                <input
                  type="file"
                  accept=".txt,.md,.json,.csv,.html,.htm"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-[#6B6880] file:mr-3 file:rounded-lg file:border file:border-[#ECE9F3] file:bg-[#FFFFFF] file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-[#1F1B2E]"
                />
                {selectedFile && (
                  <p className="font-mono text-[11px] text-[#4C2EC4]">
                    Selected: {selectedFile.name}
                  </p>
                )}
              </div>
            )}

            {mode === "screenshot" && (
              <div className="rounded-2xl border border-dashed border-[#ECE9F3] bg-[#FAFAF7] p-5 space-y-3">
                <div>
                  <label className="block text-xs font-semibold text-[#1F1B2E]">
                    Upload Screenshot for OCR (.png, .jpg, .webp)
                  </label>
                  <p className="mt-0.5 text-[11px] text-[#6B6880]">
                    OCR output always passes through a manual review step before extraction.
                  </p>
                </div>
                <input
                  type="file"
                  accept=".png,.jpg,.jpeg,.webp"
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-[#6B6880] file:mr-3 file:rounded-lg file:border file:border-[#ECE9F3] file:bg-[#FFFFFF] file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-[#1F1B2E]"
                />
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#1F1B2E]">
                    OCR Text Review Box
                  </label>
                  <Textarea
                    rows={4}
                    value={ocrReviewedText}
                    onChange={(e) => {
                      setOcrReviewedText(e.target.value);
                      setOcrConfirmed(false);
                    }}
                    placeholder="Extracted OCR text will appear here for you to review..."
                  />
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#1F1B2E]">
                  Author Name Override (optional)
                </label>
                <Input
                  value={authorName}
                  onChange={(e) => setAuthorName(e.target.value)}
                  placeholder="e.g. Maya Lin"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#1F1B2E]">
                  Accessible Profile Contact Info (optional)
                </label>
                <Input
                  value={authorContactInfo}
                  onChange={(e) => setAuthorContactInfo(e.target.value)}
                  placeholder="Email or phone from profile Contact Info"
                />
              </div>
            </div>

            {apiError && <AccessBanner tone="warning" message={apiError} />}

            <Button type="submit" disabled={loading}>
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Parsing...
                </>
              ) : (
                <>
                  <Split className="h-4 w-4" aria-hidden="true" />
                  Acquire &amp; Parse Split
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </>
              )}
            </Button>
          </form>
        </CardContent>
      </Card>

      {acquired && (
        <AccessBanner
          tone={bannerTone}
          title={acquired.access.summary_text}
          message={
            acquired.access.notes.length > 0
              ? acquired.access.notes.join(" ")
              : "Content acquired and deterministically split. Review below, then run extraction."
          }
        />
      )}

      {acquired?.access.requires_review && (
        <Card className="border-[#DDD6FE] bg-[#EDE9FE]/30">
          <CardContent className="pt-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="text-xs text-[#1F1B2E]">
              <p className="font-semibold">Screenshot OCR User Review Required</p>
              <p className="mt-0.5 text-[#6B6880]">
                Verify the OCR text before running AI extraction.
              </p>
            </div>
            <Button
              type="button"
              variant={ocrConfirmed ? "secondary" : "primary"}
              size="sm"
              onClick={() => setOcrConfirmed(true)}
            >
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              {ocrConfirmed ? "OCR Text Reviewed" : "Confirm Reviewed Text"}
            </Button>
          </CardContent>
        </Card>
      )}

      {duplicateNotice && (
        <AccessBanner
          tone="info"
          title={duplicateNotice.message}
          message="Open the existing analysis or re-analyse to replace its records."
          action={
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => {
                  loadSavedPost(duplicateNotice.postId);
                  setDuplicateNotice(null);
                }}
              >
                Open
              </Button>
              <Button
                type="button"
                variant="primary"
                size="sm"
                onClick={() => {
                  if (
                    window.confirm(
                      "Re-analysing will replace this post's existing extracted records. Continue?"
                    )
                  ) {
                    handleRunExtraction(true);
                  }
                }}
              >
                Re-analyse
              </Button>
            </div>
          }
        />
      )}

      {splitData && !activePost && (
        <div className="space-y-4">
          <SplitReviewEditor value={splitData} onChange={setSplitData} />

          <div className="flex justify-end">
            <Button
              type="button"
              size="lg"
              disabled={extracting || !splitData.post_body.trim()}
              onClick={() => handleRunExtraction()}
            >
              {extracting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Running Extraction...
                </>
              ) : (
                <>
                  Run Extraction &amp; Save
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </>
              )}
            </Button>
          </div>
        </div>
      )}

      {activePost && (
        <div className="space-y-5">
          <Card>
            <CardHeader className="border-b border-[#ECE9F3]">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base font-semibold text-[#1F1B2E]">
                      Post Analysis Summary
                    </h2>
                    {analysisResult?.extraction_summary && (
                      <>
                        <Badge tone="lavender">
                          {analysisResult.extraction_summary.engine_label}
                        </Badge>
                        {analysisResult.extraction_summary.duplicates_removed_count >
                          0 && (
                          <Badge tone="peach">
                            {analysisResult.extraction_summary.duplicates_removed_count}{" "}
                            {analysisResult.extraction_summary.duplicates_removed_count ===
                            1
                              ? "duplicate removed"
                              : "duplicates removed"}
                          </Badge>
                        )}
                      </>
                    )}
                    <Badge tone="neutral">{activePost.content_mode}</Badge>
                  </div>
                  <a
                    href={activePost.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 font-mono text-xs text-[#4C2EC4] hover:underline break-all"
                  >
                    {activePost.url}
                    <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  </a>
                </div>
                <ExportExcelControl
                  currentPostId={activePost.id}
                  defaultScope="current"
                />
              </div>
            </CardHeader>

            <CardContent className="pt-5 space-y-4">
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <StatCard
                  label="Post Author"
                  value={activePost.author_name}
                  icon={<Briefcase className="h-4 w-4" aria-hidden="true" />}
                  tone="lavender"
                />
                <StatCard
                  label="Accessible Comments"
                  value={activePost.comments_count}
                  icon={<MessageSquare className="h-4 w-4" aria-hidden="true" />}
                  tone="surface"
                />
                <StatCard
                  label="Employer Count"
                  value={activePost.employers.length}
                  icon={<Briefcase className="h-4 w-4" aria-hidden="true" />}
                  tone="surface"
                />
                <StatCard
                  label="Partner Count"
                  value={activePost.recruitment_partners.length}
                  icon={<Users className="h-4 w-4" aria-hidden="true" />}
                  tone="mint"
                />
              </div>

              {(analysisResult?.comments_notice ||
                analysisResult?.partners_notice) && (
                <AccessBanner
                  tone="info"
                  message={
                    [
                      analysisResult.comments_notice,
                      analysisResult.partners_notice,
                    ]
                      .filter(Boolean)
                      .join(" ") || ""
                  }
                />
              )}

              <div className="rounded-2xl border border-[#ECE9F3] bg-[#FAFAF7]">
                <button
                  type="button"
                  onClick={() => setPostCollapsed((c) => !c)}
                  aria-expanded={!postCollapsed}
                  className="flex w-full items-center justify-between px-4 py-3 text-xs font-semibold text-[#1F1B2E] cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] rounded-2xl"
                >
                  <span>Original Post Content</span>
                  {postCollapsed ? (
                    <ChevronDown className="h-4 w-4 text-[#6B6880]" aria-hidden="true" />
                  ) : (
                    <ChevronUp className="h-4 w-4 text-[#6B6880]" aria-hidden="true" />
                  )}
                </button>
                {!postCollapsed && (
                  <div className="border-t border-[#ECE9F3] px-4 py-3 text-xs leading-relaxed text-[#1F1B2E] whitespace-pre-wrap">
                    {activePost.post_content}
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          <div className="space-y-4">
            <div
              role="tablist"
              aria-label="Extracted lead categories"
              className="inline-flex rounded-xl border border-[#ECE9F3] bg-[#FFFFFF] p-1"
            >
              <button
                type="button"
                role="tab"
                aria-selected={resultTab === "employer"}
                onClick={() => setResultTab("employer")}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg px-4 py-1.5 text-xs font-medium cursor-pointer",
                  resultTab === "employer"
                    ? "bg-[#EDE9FE] text-[#4C2EC4]"
                    : "text-[#6B6880] hover:text-[#1F1B2E]"
                )}
              >
                Employer ({activePost.employers.length})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={resultTab === "partners"}
                onClick={() => setResultTab("partners")}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg px-4 py-1.5 text-xs font-medium cursor-pointer",
                  resultTab === "partners"
                    ? "bg-[#DDF5E8] text-[#145A38]"
                    : "text-[#6B6880] hover:text-[#1F1B2E]"
                )}
              >
                Recruitment Partners ({activePost.recruitment_partners.length})
              </button>
            </div>

            {resultTab === "employer" ? (
              <EditableLeadTable
                title="Employers"
                subtitle="Post author extracted for this LinkedIn post (Enter saves edit, Esc cancels)"
                category="EMPLOYERS"
                records={activePost.employers}
                exportUrl={`/api/export/excel?post_id=${activePost.id}`}
                onUpdate={handleUpdateEmployer}
                onDelete={handleDeleteEmployer}
              />
            ) : (
              <div className="space-y-3">
                {needsReviewCount > 0 && (
                  <div className="flex items-center gap-2 rounded-2xl border border-[#F8CBB6] bg-[#FFE8DC]/75 px-4 py-2.5 text-xs text-[#5C1F08]">
                    <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>
                      <strong>Needs review ({needsReviewCount})</strong> — medium-confidence matches (0.4–0.75). Accept or Reject below.
                    </span>
                  </div>
                )}
                <EditableLeadTable
                  title="Recruitment Partners"
                  subtitle="Click any SourceChip to inspect full evidence; expand rows for confidence & signals"
                  category="RECRUITMENT PARTNERS"
                  records={activePost.recruitment_partners}
                  exportUrl={`/api/export/excel?post_id=${activePost.id}`}
                  emptyMessage={
                    activePost.comments_count === 0
                      ? "Comments are not accessible. You can paste or upload the comments to continue."
                      : "No recruitment partners identified in the available comments."
                  }
                  onUpdate={handleUpdatePartner}
                  onDelete={handleDeletePartner}
                  onReviewStateChange={handleReviewStateChange}
                />
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
