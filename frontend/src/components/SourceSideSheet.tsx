"use client";

import { useEffect } from "react";
import { FileText, X } from "lucide-react";
import type { ExtractionSourceItem } from "@/lib/types";
import { SourceChip } from "./SourceChip";
import { Badge } from "./ui/badge";

interface SourceSideSheetProps {
  source: ExtractionSourceItem | null;
  fieldValue?: string;
  onClose: () => void;
}

export function SourceSideSheet({
  source,
  fieldValue,
  onClose,
}: SourceSideSheetProps) {
  useEffect(() => {
    if (!source) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [source, onClose]);

  if (!source) return null;

  const fullText = source.full_text || source.snippet || "";
  const sourceRef =
    source.source_type === "comment" && source.comment_index
      ? (`comment:${source.comment_index}` as const)
      : source.source_type === "comment"
        ? ("comment:1" as const)
        : source.source_type;

  const renderHighlightedFullText = () => {
    if (!fullText) {
      return <span className="italic text-[#6B6880]">No source text stored.</span>;
    }

    let start = source.start_offset ?? -1;
    let end = source.end_offset ?? -1;

    if (
      start < 0 ||
      end <= start ||
      end > fullText.length
    ) {
      const needle = fieldValue || source.snippet;
      if (needle) {
        const idx = fullText.toLowerCase().indexOf(needle.toLowerCase());
        if (idx !== -1) {
          start = idx;
          end = idx + needle.length;
        }
      }
    }

    if (start >= 0 && end > start && end <= fullText.length) {
      return (
        <>
          <span>{fullText.slice(0, start)}</span>
          <mark className="rounded border border-[#DDD6FE] bg-[#EDE9FE] px-1 py-0.5 font-semibold text-[#4C2EC4]">
            {fullText.slice(start, end)}
          </mark>
          <span>{fullText.slice(end)}</span>
        </>
      );
    }

    return <span>{fullText}</span>;
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label="Source evidence drawer"
    >
      <div
        className="fixed inset-0 bg-[#1F1B2E]/25 backdrop-blur-[1px]"
        onClick={onClose}
      />

      <div className="relative z-10 flex h-full w-full max-w-lg flex-col border-l border-[#ECE9F3] bg-[#FFFFFF] shadow-xl">
        <div className="flex items-center justify-between border-b border-[#ECE9F3] px-6 py-4">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-[#7C5CFF]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[#1F1B2E]">
              Source Evidence
            </h2>
            <SourceChip sourceRef={sourceRef} />
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#6B6880] hover:bg-[#EDE9FE]/50 hover:text-[#1F1B2E] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] cursor-pointer"
            aria-label="Close source evidence"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6 space-y-5 text-xs">
          <div className="grid grid-cols-2 gap-3 rounded-xl border border-[#ECE9F3] bg-[#FAFAF7] p-3.5">
            <div>
              <span className="block text-[11px] text-[#6B6880]">Field</span>
              <span className="font-semibold text-[#1F1B2E] capitalize">
                {source.field.replace(/_/g, " ")}
              </span>
            </div>
            <div>
              <span className="block text-[11px] text-[#6B6880]">Offsets</span>
              <span className="font-mono text-[#1F1B2E]">
                {source.start_offset !== null && source.start_offset !== undefined
                  ? `${source.start_offset}–${source.end_offset}`
                  : "Matched text"}
              </span>
            </div>
            {fieldValue && (
              <div className="col-span-2">
                <span className="block text-[11px] text-[#6B6880]">
                  Extracted Value
                </span>
                <span className="font-mono font-medium text-[#4C2EC4] break-all">
                  {fieldValue}
                </span>
              </div>
            )}
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[#6B6880]">
                Full Source Text
              </span>
              <Badge tone="lavender">Exact snippet highlighted</Badge>
            </div>
            <div className="rounded-2xl border border-[#ECE9F3] bg-[#FAFAF7] p-4 text-xs leading-relaxed text-[#1F1B2E] whitespace-pre-wrap break-words">
              {renderHighlightedFullText()}
            </div>
          </div>

          {source.snippet && (
            <div className="space-y-1.5">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-[#6B6880]">
                Stored Snippet
              </span>
              <div className="rounded-xl border border-[#ECE9F3] bg-[#FFFFFF] px-3.5 py-2.5 font-mono text-[11px] text-[#1F1B2E]">
                {source.snippet}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
