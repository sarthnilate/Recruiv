"use client";

import { useMemo } from "react";
import {
  GitMerge,
  MessageSquare,
  Plus,
  Scissors,
  Trash2,
} from "lucide-react";
import { AccessBanner } from "./AccessBanner";
import { SourceChip } from "./SourceChip";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader } from "./ui/card";
import { Input, Textarea } from "./ui/input";

export interface SplitCommentItem {
  index: number;
  author_name?: string | null;
  headline?: string | null;
  text: string;
  author_profile_url?: string | null;
}

export interface SplitParseData {
  author_name?: string | null;
  author_headline?: string | null;
  author_company?: string | null;
  post_body: string;
  comments: SplitCommentItem[];
  parse_confidence: number;
  warnings: string[];
  needs_review: boolean;
}

interface HighlightToken {
  start: number;
  end: number;
  kind: "email" | "phone" | "url";
  text: string;
}

const LIVE_EMAIL_RE = /\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b/g;
const LIVE_OBF_EMAIL_RE =
  /\b([A-Za-z0-9._%+\-]+)(?:\s*(?:\[at\]|\(at\))\s*|\s+at\s+)([A-Za-z0-9\-]+(?:(?:\s*(?:\[dot\]|\(dot\))\s*|\s+dot\s+|\.(?=[A-Za-z0-9\-]))[A-Za-z0-9\-]+)+)\b/gi;
const LIVE_URL_RE =
  /https?:\/\/(?:[a-z0-9-]+\.)?linkedin\.com\/in\/[A-Za-z0-9\-_%]+(?:\/|\?[^\s)>\"']*)?/gi;
const LIVE_PHONE_RE =
  /(?<![A-Za-z0-9_])(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,5}\)[\s.-]?|\d{2,5}[\s.-])(?:\d{2,5}[\s.-]?){1,4}\d{2,5}(?![A-Za-z0-9_])|(?<![A-Za-z0-9_])\+\d{8,15}(?![A-Za-z0-9_])|(?<![A-Za-z0-9_])0?[6-9]\d{9}(?![A-Za-z0-9_])/g;

function detectLiveContacts(text: string): HighlightToken[] {
  if (!text) return [];
  const tokens: HighlightToken[] = [];
  const overlaps = (s: number, e: number) =>
    tokens.some((t) => !(e <= t.start || s >= t.end));

  for (const m of text.matchAll(LIVE_EMAIL_RE)) {
    const start = m.index ?? 0;
    tokens.push({ start, end: start + m[0].length, kind: "email", text: m[0] });
  }
  for (const m of text.matchAll(LIVE_OBF_EMAIL_RE)) {
    const start = m.index ?? 0;
    const end = start + m[0].length;
    if (!overlaps(start, end)) {
      tokens.push({ start, end, kind: "email", text: m[0] });
    }
  }
  for (const m of text.matchAll(LIVE_URL_RE)) {
    const start = m.index ?? 0;
    const end = start + m[0].length;
    if (!overlaps(start, end)) {
      tokens.push({ start, end, kind: "url", text: m[0] });
    }
  }
  for (const m of text.matchAll(LIVE_PHONE_RE)) {
    const start = m.index ?? 0;
    const raw = m[0].trim();
    const end = start + raw.length;
    if (overlaps(start, end)) continue;
    // Skip dates & version numbers & currency/order prefixes
    if (/^\d+\.\d+(?:\.\d+)+$/.test(raw)) continue;
    if (/^(?:\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}[-./]\d{1,2}[-./]\d{2,4})$/.test(raw))
      continue;
    const prefix = text.slice(Math.max(0, start - 20), start);
    if (/(?:order|ord|inv|ticket|ref|id|urn:li:activity:|activity-|v)\s*[:#-]?\s*$/i.test(prefix))
      continue;
    if (/[$€£₹]\s*$/.test(prefix)) continue;
    const digits = raw.replace(/\D/g, "");
    const valid = raw.startsWith("+")
      ? digits.length >= 8 && digits.length <= 15
      : digits.length >= 10 && digits.length <= 13;
    if (valid) {
      tokens.push({ start, end, kind: "phone", text: raw });
    }
  }

  return tokens.sort((a, b) => a.start - b.start);
}

function HighlightedPreview({ text }: { text: string }) {
  const tokens = useMemo(() => detectLiveContacts(text), [text]);
  if (!text) {
    return <span className="italic text-[#6B6880]">Empty</span>;
  }
  if (tokens.length === 0) {
    return <span>{text}</span>;
  }

  const nodes: React.ReactNode[] = [];
  let cursor = 0;
  tokens.forEach((tok, idx) => {
    if (tok.start > cursor) {
      nodes.push(<span key={`t-${idx}`}>{text.slice(cursor, tok.start)}</span>);
    }
    const cls =
      tok.kind === "email"
        ? "bg-[#EDE9FE] text-[#4C2EC4] border-[#DDD6FE]"
        : tok.kind === "phone"
          ? "bg-[#DDF5E8] text-[#145A38] border-[#BEEAD2]"
          : "bg-[#FFE8DC] text-[#8F3412] border-[#F8CBB6]";
    nodes.push(
      <mark
        key={`m-${idx}`}
        className={`inline-block rounded border px-1 py-0.2 font-mono text-[11px] font-medium ${cls}`}
        title={`Detected ${tok.kind}`}
      >
        {text.slice(tok.start, tok.end)}
      </mark>
    );
    cursor = tok.end;
  });
  if (cursor < text.length) {
    nodes.push(<span key="tail">{text.slice(cursor)}</span>);
  }
  return <>{nodes}</>;
}

interface SplitReviewEditorProps {
  value: SplitParseData;
  onChange: (next: SplitParseData) => void;
}

export function SplitReviewEditor({ value, onChange }: SplitReviewEditorProps) {
  const reindex = (list: SplitCommentItem[]) =>
    list.map((c, idx) => ({ ...c, index: idx + 1 }));

  const updateComment = (idx: number, patch: Partial<SplitCommentItem>) => {
    const next = value.comments.map((c, i) => (i === idx ? { ...c, ...patch } : c));
    onChange({ ...value, comments: reindex(next) });
  };

  const mergeWithPrevious = (idx: number) => {
    if (idx <= 0) return;
    const prev = value.comments[idx - 1];
    const cur = value.comments[idx];
    const mergedText = [
      prev.text,
      [cur.author_name, cur.headline, cur.text].filter(Boolean).join("\n"),
    ]
      .filter(Boolean)
      .join("\n");
    const next = value.comments
      .map((c, i) => (i === idx - 1 ? { ...c, text: mergedText } : c))
      .filter((_, i) => i !== idx);
    onChange({ ...value, comments: reindex(next) });
  };

  const splitComment = (idx: number) => {
    const cur = value.comments[idx];
    const text = cur.text.trim();
    if (!text) return;

    let partA = text;
    let partB = "";

    if (text.includes("---")) {
      const [a, ...rest] = text.split(/\n?\s*---+\s*\n?/);
      partA = a.trim();
      partB = rest.join("\n---\n").trim();
    } else if (text.includes("\n\n")) {
      const [a, ...rest] = text.split(/\n\s*\n/);
      partA = a.trim();
      partB = rest.join("\n\n").trim();
    } else if (text.includes("\n")) {
      const lines = text.split("\n");
      const mid = Math.max(1, Math.floor(lines.length / 2));
      partA = lines.slice(0, mid).join("\n").trim();
      partB = lines.slice(mid).join("\n").trim();
    }

    if (!partB) return;

    const first: SplitCommentItem = { ...cur, text: partA };
    const second: SplitCommentItem = {
      index: cur.index + 1,
      author_name: "",
      headline: "",
      text: partB,
    };
    const next = [
      ...value.comments.slice(0, idx),
      first,
      second,
      ...value.comments.slice(idx + 1),
    ];
    onChange({ ...value, comments: reindex(next) });
  };

  const removeComment = (idx: number) => {
    const next = value.comments.filter((_, i) => i !== idx);
    onChange({ ...value, comments: reindex(next) });
  };

  const addEmptyComment = () => {
    const next = [
      ...value.comments,
      {
        index: value.comments.length + 1,
        author_name: "",
        headline: "",
        text: "",
      },
    ];
    onChange({ ...value, comments: reindex(next) });
  };

  const postMatches = useMemo(
    () => detectLiveContacts(value.post_body),
    [value.post_body]
  );

  const commentMatchesCount = useMemo(
    () =>
      value.comments.reduce(
        (acc, c) =>
          acc +
          detectLiveContacts(`${c.headline || ""}\n${c.text}`).length,
        0
      ),
    [value.comments]
  );

  const confidencePct = Math.round(value.parse_confidence * 100);

  return (
    <Card className="border-[#DDD6FE]">
      <CardHeader className="border-b border-[#ECE9F3]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-[#1F1B2E]">
              Check the Split (Deterministic Preview)
            </h2>
            <Badge tone={value.needs_review ? "peach" : "mint"}>
              Confidence: {confidencePct}%
            </Badge>
            <Badge tone="lavender">
              Comments: {value.comments.length}
            </Badge>
            <Badge tone="neutral">
              Detected contacts: {postMatches.length + commentMatchesCount}
            </Badge>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="rounded bg-[#EDE9FE] px-1.5 py-0.5 text-[#4C2EC4] font-mono">
              Email
            </span>
            <span className="rounded bg-[#DDF5E8] px-1.5 py-0.5 text-[#145A38] font-mono">
              Phone
            </span>
            <span className="rounded bg-[#FFE8DC] px-1.5 py-0.5 text-[#8F3412] font-mono">
              LinkedIn URL
            </span>
          </div>
        </div>
      </CardHeader>

      <CardContent className="pt-5 space-y-5">
        {value.warnings.length > 0 && (
          <AccessBanner
            tone="warning"
            title="Check the split before analysis"
            message={value.warnings.join(" · ")}
          />
        )}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-[#1F1B2E]">
              Detected Author Name
            </label>
            <Input
              value={value.author_name || ""}
              onChange={(e) =>
                onChange({ ...value, author_name: e.target.value })
              }
              placeholder="Post author name"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#1F1B2E]">
              Detected Author Headline
            </label>
            <Input
              value={value.author_headline || ""}
              onChange={(e) =>
                onChange({ ...value, author_headline: e.target.value })
              }
              placeholder="Author title / company"
            />
          </div>
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <label className="text-xs font-semibold text-[#1F1B2E]">
              Post Body (Editable)
            </label>
            <SourceChip sourceRef="post" />
          </div>
          <Textarea
            rows={4}
            value={value.post_body}
            onChange={(e) => onChange({ ...value, post_body: e.target.value })}
          />
          <div className="rounded-xl border border-[#ECE9F3] bg-[#FAFAF7] p-3 text-xs leading-relaxed text-[#1F1B2E] whitespace-pre-wrap">
            <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#6B6880]">
              Live Contact Highlight Preview
            </p>
            <HighlightedPreview text={value.post_body} />
          </div>
        </div>

        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <MessageSquare className="h-4 w-4 text-[#7C5CFF]" aria-hidden="true" />
              <span className="text-xs font-semibold text-[#1F1B2E]">
                Split Comments ({value.comments.length})
              </span>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={addEmptyComment}
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              Add Comment
            </Button>
          </div>

          {value.comments.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#ECE9F3] bg-[#FAFAF7] p-4 text-center text-xs text-[#6B6880]">
              No comments separated. Click &ldquo;Add Comment&rdquo; or adjust your pasted text.
            </div>
          ) : (
            <div className="space-y-3">
              {value.comments.map((comment, idx) => (
                <div
                  key={`split-c-${comment.index}`}
                  className="rounded-2xl border border-[#ECE9F3] bg-[#FAFAF7] p-4 space-y-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <SourceChip sourceRef={`comment:${comment.index}`} />
                      <span className="text-xs font-semibold text-[#1F1B2E]">
                        Comment #{comment.index}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {idx > 0 && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => mergeWithPrevious(idx)}
                          title="Merge this comment into the previous one"
                        >
                          <GitMerge className="h-3 w-3" aria-hidden="true" />
                          Merge ↑
                        </Button>
                      )}
                      {comment.text.includes("\n") && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => splitComment(idx)}
                          title="Split this comment block into two comments"
                        >
                          <Scissors className="h-3 w-3" aria-hidden="true" />
                          Split
                        </Button>
                      )}
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => removeComment(idx)}
                        aria-label={`Remove comment ${comment.index}`}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-[#9A2D0C]" aria-hidden="true" />
                      </Button>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <Input
                      value={comment.author_name || ""}
                      onChange={(e) =>
                        updateComment(idx, { author_name: e.target.value })
                      }
                      placeholder="Commenter name"
                      className="h-8 text-xs"
                    />
                    <Input
                      value={comment.headline || ""}
                      onChange={(e) =>
                        updateComment(idx, { headline: e.target.value })
                      }
                      placeholder="Headline (if present)"
                      className="h-8 text-xs"
                    />
                  </div>

                  <Textarea
                    rows={3}
                    value={comment.text}
                    onChange={(e) =>
                      updateComment(idx, { text: e.target.value })
                    }
                    className="text-xs"
                  />

                  <div className="rounded-xl border border-[#ECE9F3] bg-[#FFFFFF] px-3 py-2 text-xs text-[#1F1B2E] whitespace-pre-wrap">
                    <HighlightedPreview
                      text={[comment.headline, comment.text]
                        .filter(Boolean)
                        .join("\n")}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
