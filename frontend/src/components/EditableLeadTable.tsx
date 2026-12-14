"use client";

import { Fragment, useId, useMemo, useState } from "react";
import {
  ArrowUpDown,
  Check,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Pencil,
  Search,
  Trash2,
  Undo2,
  X,
} from "lucide-react";
import {
  CANT_FIND,
  type EmployerRow,
  type ExtractionSourceItem,
  type PostSummaryItem,
  type RecruitmentPartnerRow,
  type ReviewState,
} from "@/lib/types";
import { cn, isUrl } from "@/lib/utils";
import { ExportExcelControl } from "./ExportExcelControl";
import { SourceChip } from "./SourceChip";
import { SourceSideSheet } from "./SourceSideSheet";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader } from "./ui/card";
import { Input } from "./ui/input";

export type EditableRecord = EmployerRow | RecruitmentPartnerRow;

export interface EditableFieldsPatch {
  name: string;
  email: string;
  contact_number: string;
  company_name: string;
  linkedin_profile_url: string;
}

interface UndoEntry {
  id: string;
  label: string;
  previous: EditableFieldsPatch;
}

interface EditableLeadTableProps {
  title: string;
  subtitle?: string;
  category: "EMPLOYERS" | "RECRUITMENT PARTNERS";
  records: EditableRecord[];
  loading?: boolean;
  emptyMessage?: string;
  exportUrl?: string;
  postFilterOptions?: PostSummaryItem[];
  selectedPostFilter?: string;
  onPostFilterChange?: (postId: string) => void;
  onUpdate: (id: string, patch: EditableFieldsPatch) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
  onBulkDelete?: (ids: string[]) => Promise<void>;
  onReviewStateChange?: (id: string, nextState: ReviewState) => Promise<void>;
}

type SortField = "name" | "email" | "company_name" | "created_at";

const EMAIL_VALIDATION_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const PHONE_VALIDATION_RE = /^[+\d()\s.\-]{7,24}$/;

function validateFieldFormats(draft: EditableFieldsPatch): string | null {
  const email = draft.email.trim();
  if (email && email !== CANT_FIND && !EMAIL_VALIDATION_RE.test(email)) {
    return 'Email must be a valid email address or "Can\'t Find".';
  }

  const phone = draft.contact_number.trim();
  if (phone && phone !== CANT_FIND) {
    const digits = phone.replace(/\D/g, "");
    if (!PHONE_VALIDATION_RE.test(phone) || digits.length < 7 || digits.length > 15) {
      return 'Contact Number must be a valid phone number (7–15 digits) or "Can\'t Find".';
    }
  }

  const profile = draft.linkedin_profile_url.trim();
  if (profile && profile !== CANT_FIND) {
    try {
      const parsed = new URL(profile);
      if (!["http:", "https:"].includes(parsed.protocol)) {
        return 'LinkedIn Profile URL must start with http:// or https://, or be "Can\'t Find".';
      }
    } catch {
      return 'LinkedIn Profile URL must be a valid URL or "Can\'t Find".';
    }
  }

  return null;
}

function parseSignals(signalsJson?: string): string[] {
  if (!signalsJson) return [];
  try {
    const arr = JSON.parse(signalsJson);
    return Array.isArray(arr) ? arr.map(String) : [];
  } catch {
    return [];
  }
}

export function EditableLeadTable({
  title,
  subtitle,
  category,
  records,
  loading = false,
  emptyMessage,
  exportUrl,
  postFilterOptions,
  selectedPostFilter = "",
  onPostFilterChange,
  onUpdate,
  onDelete,
  onBulkDelete,
  onReviewStateChange,
}: EditableLeadTableProps) {
  const searchId = useId();
  const filterId = useId();

  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<SortField>("created_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<EditableFieldsPatch>({
    name: "",
    email: "",
    contact_number: "",
    company_name: "",
    linkedin_profile_url: "",
  });
  const [editError, setEditError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [lastUndo, setLastUndo] = useState<UndoEntry | null>(null);

  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [expandedIds, setExpandedIds] = useState<string[]>([]);
  const [activeSheet, setActiveSheet] = useState<{
    source: ExtractionSourceItem;
    value: string;
  } | null>(null);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = q
      ? records.filter((r) =>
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
      : [...records];

    list.sort((a, b) => {
      const av = String(a[sortBy] || "").toLowerCase();
      const bv = String(b[sortBy] || "").toLowerCase();
      if (av < bv) return sortDir === "asc" ? -1 : 1;
      if (av > bv) return sortDir === "asc" ? 1 : -1;
      return 0;
    });
    return list;
  }, [records, search, sortBy, sortDir]);

  const toggleSort = (field: SortField) => {
    if (sortBy === field) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(field);
      setSortDir("asc");
    }
  };

  const startEdit = (row: EditableRecord) => {
    setEditError(null);
    setEditingId(row.id);
    setDraft({
      name: row.name,
      email: row.email,
      contact_number: row.contact_number,
      company_name: row.company_name,
      linkedin_profile_url: row.linkedin_profile_url,
    });
  };

  const cancelEdit = () => {
    setEditingId(null);
    setEditError(null);
  };

  const saveEdit = async (row: EditableRecord) => {
    const normalized: EditableFieldsPatch = {
      name: draft.name.trim() || CANT_FIND,
      email: draft.email.trim() || CANT_FIND,
      contact_number: draft.contact_number.trim() || CANT_FIND,
      company_name: draft.company_name.trim() || CANT_FIND,
      linkedin_profile_url: draft.linkedin_profile_url.trim() || CANT_FIND,
    };
    const validationErr = validateFieldFormats(normalized);
    if (validationErr) {
      setEditError(validationErr);
      return;
    }

    setSaving(true);
    setEditError(null);
    try {
      const prev: EditableFieldsPatch = {
        name: row.name,
        email: row.email,
        contact_number: row.contact_number,
        company_name: row.company_name,
        linkedin_profile_url: row.linkedin_profile_url,
      };
      await onUpdate(row.id, normalized);
      setLastUndo({ id: row.id, label: prev.name, previous: prev });
      setEditingId(null);
    } finally {
      setSaving(false);
    }
  };

  const handleUndo = async () => {
    if (!lastUndo) return;
    setSaving(true);
    try {
      await onUpdate(lastUndo.id, lastUndo.previous);
      setLastUndo(null);
    } finally {
      setSaving(false);
    }
  };

  const handleEditKeyDown = (
    e: React.KeyboardEvent,
    row: EditableRecord
  ) => {
    if (e.key === "Enter") {
      e.preventDefault();
      saveEdit(row);
    } else if (e.key === "Escape") {
      e.preventDefault();
      cancelEdit();
    }
  };

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const toggleSelectAll = () => {
    if (selectedIds.length === filtered.length && filtered.length > 0) {
      setSelectedIds([]);
    } else {
      setSelectedIds(filtered.map((r) => r.id));
    }
  };

  const handleBulkDeleteClick = async () => {
    if (!onBulkDelete || selectedIds.length === 0) return;
    await onBulkDelete(selectedIds);
    setSelectedIds([]);
  };

  const toggleExpand = (id: string) => {
    setExpandedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const isEmployer = category === "EMPLOYERS";
  const isPartnerRow = (row: EditableRecord): row is RecruitmentPartnerRow =>
    row.remark === "RECRUITMENT PARTNERS";

  const findSource = (row: EditableRecord, field: string): ExtractionSourceItem | undefined =>
    row.sources?.find((s) => s.field === field);

  const renderSourceCellChip = (
    row: EditableRecord,
    field: string,
    value: string
  ) => {
    if (!value || value === CANT_FIND) return null;
    const src = findSource(row, field);
    if (!src) return null;
    const sourceRef =
      src.source_type === "comment" && src.comment_index
        ? (`comment:${src.comment_index}` as const)
        : src.source_type === "comment"
          ? ("comment:1" as const)
          : src.source_type;

    return (
      <button
        type="button"
        onClick={() => setActiveSheet({ source: src, value })}
        className="mt-1 block text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF] rounded cursor-pointer"
        title="Inspect source evidence"
      >
        <SourceChip sourceRef={sourceRef} />
      </button>
    );
  };

  return (
    <>
      <Card className="overflow-hidden">
        <CardHeader className="border-b border-[#ECE9F3] bg-[#FFFFFF]">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold text-[#1F1B2E]">
                  {title}
                </h2>
                <Badge tone={isEmployer ? "lavender" : "mint"}>
                  {filtered.length}
                </Badge>
              </div>
              {subtitle && (
                <p className="mt-0.5 text-xs text-[#6B6880]">{subtitle}</p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative w-full sm:w-52">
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
                  placeholder="Search records..."
                  className="h-9 pl-8 text-xs"
                />
              </div>

              {postFilterOptions && onPostFilterChange && (
                <div>
                  <label htmlFor={filterId} className="sr-only">
                    Filter by post
                  </label>
                  <select
                    id={filterId}
                    value={selectedPostFilter}
                    onChange={(e) => onPostFilterChange(e.target.value)}
                    className="h-9 max-w-[200px] rounded-xl border border-[#ECE9F3] bg-[#FFFFFF] px-3 text-xs text-[#1F1B2E] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF]"
                  >
                    <option value="">All analysed posts</option>
                    {postFilterOptions.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.author_name} ({p.url.split("/").pop()?.slice(0, 26)})
                      </option>
                    ))}
                  </select>
                </div>
              )}

              {lastUndo && (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  className="h-9"
                  disabled={saving}
                  onClick={handleUndo}
                >
                  <Undo2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Undo Edit
                </Button>
              )}

              {onBulkDelete && selectedIds.length > 0 && (
                <Button
                  type="button"
                  variant="danger"
                  size="sm"
                  className="h-9"
                  onClick={handleBulkDeleteClick}
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Delete Selected ({selectedIds.length})
                </Button>
              )}

              {exportUrl && (
                <ExportExcelControl
                  currentPostId={
                    selectedPostFilter ||
                    (exportUrl.includes("post_id=")
                      ? exportUrl.split("post_id=")[1]
                      : undefined)
                  }
                  selectedPostIds={Array.from(
                    new Set(
                      records
                        .filter((r) => selectedIds.includes(r.id))
                        .map((r) => r.post_id)
                    )
                  )}
                />
              )}
            </div>
          </div>

          {editError && (
            <p role="alert" className="mt-2 text-xs font-medium text-[#9A2D0C]">
              {editError}
            </p>
          )}
        </CardHeader>

        <CardContent className="p-0">
          {loading ? (
            <div className="px-6 py-10 text-center text-xs text-[#6B6880]">
              Loading {title.toLowerCase()}...
            </div>
          ) : filtered.length === 0 ? (
            <div className="px-6 py-10 text-center text-xs text-[#6B6880]">
              {emptyMessage ||
                (search
                  ? "No matching records found."
                  : `No ${title.toLowerCase()} records available yet.`)}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#ECE9F3] bg-[#FAFAF7] text-[11px] font-semibold uppercase tracking-wider text-[#6B6880]">
                    {onBulkDelete && (
                      <th className="px-3 py-3 w-10">
                        <input
                          type="checkbox"
                          aria-label="Select all visible rows"
                          checked={
                            filtered.length > 0 &&
                            selectedIds.length === filtered.length
                          }
                          onChange={toggleSelectAll}
                          className="h-3.5 w-3.5 accent-[#7C5CFF] cursor-pointer"
                        />
                      </th>
                    )}
                    <th className="px-3 py-3 w-12">S.No.</th>
                    <th className="px-3 py-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("name")}
                        className="inline-flex items-center gap-1 hover:text-[#1F1B2E] cursor-pointer"
                      >
                        Name <ArrowUpDown className="h-3 w-3" aria-hidden="true" />
                      </button>
                    </th>
                    <th className="px-3 py-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("email")}
                        className="inline-flex items-center gap-1 hover:text-[#1F1B2E] cursor-pointer"
                      >
                        Email <ArrowUpDown className="h-3 w-3" aria-hidden="true" />
                      </button>
                    </th>
                    <th className="px-3 py-3">Contact Number</th>
                    <th className="px-3 py-3">
                      <button
                        type="button"
                        onClick={() => toggleSort("company_name")}
                        className="inline-flex items-center gap-1 hover:text-[#1F1B2E] cursor-pointer"
                      >
                        Company Name{" "}
                        <ArrowUpDown className="h-3 w-3" aria-hidden="true" />
                      </button>
                    </th>
                    <th className="px-3 py-3">LinkedIn Profile URL</th>
                    <th className="px-3 py-3">Post URL</th>
                    <th className="px-3 py-3">Remark</th>
                    <th className="px-3 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#ECE9F3]">
                  {filtered.map((row, idx) => {
                    const isEditing = editingId === row.id;
                    const partner = isPartnerRow(row) ? row : null;
                    const signals = partner ? parseSignals(partner.signals_json) : [];
                    const isExpanded = expandedIds.includes(row.id);

                    return (
                      <Fragment key={row.id}>
                        <tr
                          className="hover:bg-[#EDE9FE]/15 transition-colors align-top"
                          title={
                            partner
                              ? `Confidence: ${Math.round(partner.confidence * 100)}% | Signals: ${signals.join(", ") || "none"}`
                              : undefined
                          }
                        >
                          {onBulkDelete && (
                            <td className="px-3 py-3">
                              <input
                                type="checkbox"
                                aria-label={`Select ${row.name}`}
                                checked={selectedIds.includes(row.id)}
                                onChange={() => toggleSelect(row.id)}
                                className="h-3.5 w-3.5 accent-[#7C5CFF] cursor-pointer"
                              />
                            </td>
                          )}
                          <td className="px-3 py-3 font-medium text-[#6B6880]">
                            {idx + 1}
                          </td>

                          {/* Name */}
                          <td className="px-3 py-3">
                            {isEditing ? (
                              <Input
                                value={draft.name}
                                onChange={(e) =>
                                  setDraft({ ...draft, name: e.target.value })
                                }
                                onKeyDown={(e) => handleEditKeyDown(e, row)}
                                className="h-8 text-xs min-w-[130px]"
                              />
                            ) : (
                              <div>
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <CellText value={row.name} strong />
                                  {row.seen_in_posts_count > 1 && (
                                    <Badge tone="lavender">
                                      Seen in {row.seen_in_posts_count} posts
                                    </Badge>
                                  )}
                                </div>
                                {renderSourceCellChip(row, "name", row.name)}
                              </div>
                            )}
                          </td>

                          {/* Email */}
                          <td className="px-3 py-3">
                            {isEditing ? (
                              <Input
                                value={draft.email}
                                onChange={(e) =>
                                  setDraft({ ...draft, email: e.target.value })
                                }
                                onKeyDown={(e) => handleEditKeyDown(e, row)}
                                className="h-8 font-mono text-xs min-w-[165px]"
                              />
                            ) : (
                              <div>
                                <MonoCellText value={row.email} />
                                {renderSourceCellChip(row, "email", row.email)}
                              </div>
                            )}
                          </td>

                          {/* Contact Number */}
                          <td className="px-3 py-3">
                            {isEditing ? (
                              <Input
                                value={draft.contact_number}
                                onChange={(e) =>
                                  setDraft({
                                    ...draft,
                                    contact_number: e.target.value,
                                  })
                                }
                                onKeyDown={(e) => handleEditKeyDown(e, row)}
                                className="h-8 font-mono text-xs min-w-[130px]"
                              />
                            ) : (
                              <div>
                                <MonoCellText value={row.contact_number} />
                                {renderSourceCellChip(
                                  row,
                                  "contact_number",
                                  row.contact_number
                                )}
                              </div>
                            )}
                          </td>

                          {/* Company Name */}
                          <td className="px-3 py-3">
                            {isEditing ? (
                              <Input
                                value={draft.company_name}
                                onChange={(e) =>
                                  setDraft({
                                    ...draft,
                                    company_name: e.target.value,
                                  })
                                }
                                onKeyDown={(e) => handleEditKeyDown(e, row)}
                                className="h-8 text-xs min-w-[140px]"
                              />
                            ) : (
                              <div>
                                <CellText value={row.company_name} />
                                {renderSourceCellChip(
                                  row,
                                  "company_name",
                                  row.company_name
                                )}
                              </div>
                            )}
                          </td>

                          {/* LinkedIn Profile URL */}
                          <td className="px-3 py-3 max-w-[190px]">
                            {isEditing ? (
                              <Input
                                value={draft.linkedin_profile_url}
                                onChange={(e) =>
                                  setDraft({
                                    ...draft,
                                    linkedin_profile_url: e.target.value,
                                  })
                                }
                                onKeyDown={(e) => handleEditKeyDown(e, row)}
                                className="h-8 font-mono text-xs min-w-[160px]"
                              />
                            ) : (
                              <div>
                                {isUrl(row.linkedin_profile_url) ? (
                                  <a
                                    href={row.linkedin_profile_url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex items-center gap-1 font-mono text-[11px] text-[#4C2EC4] hover:underline truncate max-w-[165px]"
                                    title={row.linkedin_profile_url}
                                  >
                                    <span className="truncate">
                                      {row.linkedin_profile_url.replace(
                                        /^https?:\/\/(www\.)?/,
                                        ""
                                      )}
                                    </span>
                                    <ExternalLink
                                      className="h-3 w-3 shrink-0"
                                      aria-hidden="true"
                                    />
                                  </a>
                                ) : (
                                  <MonoCellText value={row.linkedin_profile_url} />
                                )}
                                {renderSourceCellChip(
                                  row,
                                  "linkedin_profile_url",
                                  row.linkedin_profile_url
                                )}
                              </div>
                            )}
                          </td>

                          {/* Post URL */}
                          <td className="px-3 py-3 max-w-[160px]">
                            <a
                              href={row.post_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 font-mono text-[11px] text-[#6B6880] hover:text-[#4C2EC4] hover:underline truncate max-w-[145px]"
                              title={row.post_url}
                            >
                              <span className="truncate">View Post</span>
                              <ExternalLink
                                className="h-3 w-3 shrink-0"
                                aria-hidden="true"
                              />
                            </a>
                          </td>

                          {/* Remark (strictly read-only) */}
                          <td className="px-3 py-3">
                            <div className="flex flex-col gap-1 items-start">
                              <Badge tone={isEmployer ? "lavender" : "mint"}>
                                {row.remark}
                              </Badge>
                              {partner && (
                                <Badge
                                  tone={
                                    partner.review_state === "accepted"
                                      ? "neutral"
                                      : partner.review_state === "needs_review"
                                        ? "peach"
                                        : "neutral"
                                  }
                                >
                                  {partner.review_state} ·{" "}
                                  {Math.round(partner.confidence * 100)}%
                                </Badge>
                              )}
                            </div>
                          </td>

                          {/* Actions */}
                          <td className="px-3 py-3 text-right whitespace-nowrap">
                            {isEditing ? (
                              <div className="inline-flex items-center gap-1">
                                <button
                                  type="button"
                                  disabled={saving}
                                  onClick={() => saveEdit(row)}
                                  className="rounded-lg bg-[#DDF5E8] p-1.5 text-[#145A38] hover:bg-[#C6EDD9] cursor-pointer"
                                  title="Save (Enter)"
                                  aria-label="Save changes"
                                >
                                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                                </button>
                                <button
                                  type="button"
                                  onClick={cancelEdit}
                                  className="rounded-lg p-1.5 text-[#6B6880] hover:bg-[#FAFAF7] cursor-pointer"
                                  title="Cancel (Esc)"
                                  aria-label="Cancel editing"
                                >
                                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                                </button>
                              </div>
                            ) : (
                              <div className="inline-flex items-center gap-1">
                                {partner &&
                                  partner.review_state === "needs_review" &&
                                  onReviewStateChange && (
                                    <>
                                      <Button
                                        type="button"
                                        variant="secondary"
                                        size="sm"
                                        onClick={() =>
                                          onReviewStateChange(row.id, "accepted")
                                        }
                                      >
                                        Accept
                                      </Button>
                                      <Button
                                        type="button"
                                        variant="danger"
                                        size="sm"
                                        onClick={() =>
                                          onReviewStateChange(row.id, "rejected")
                                        }
                                      >
                                        Reject
                                      </Button>
                                    </>
                                  )}
                                {partner && (
                                  <button
                                    type="button"
                                    onClick={() => toggleExpand(row.id)}
                                    className="rounded-lg p-1.5 text-[#6B6880] hover:bg-[#FAFAF7] cursor-pointer"
                                    title="Show confidence & signals"
                                    aria-label="Toggle signals"
                                  >
                                    {isExpanded ? (
                                      <ChevronUp
                                        className="h-3.5 w-3.5"
                                        aria-hidden="true"
                                      />
                                    ) : (
                                      <ChevronDown
                                        className="h-3.5 w-3.5"
                                        aria-hidden="true"
                                      />
                                    )}
                                  </button>
                                )}
                                <button
                                  type="button"
                                  onClick={() => startEdit(row)}
                                  className="rounded-lg p-1.5 text-[#6B6880] hover:bg-[#EDE9FE]/50 hover:text-[#4C2EC4] cursor-pointer"
                                  title="Edit row"
                                  aria-label={`Edit ${row.name}`}
                                >
                                  <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => onDelete(row.id)}
                                  className="rounded-lg p-1.5 text-[#6B6880] hover:bg-[#FFE8DC] hover:text-[#8F3412] cursor-pointer"
                                  title="Delete row"
                                  aria-label={`Delete ${row.name}`}
                                >
                                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                                </button>
                              </div>
                            )}
                          </td>
                        </tr>

                        {partner && isExpanded && (
                          <tr className="bg-[#FAFAF7]">
                            <td
                              colSpan={onBulkDelete ? 10 : 9}
                              className="px-4 py-3 text-xs text-[#1F1B2E]"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-3">
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="font-semibold text-[#6B6880]">
                                    Confidence:
                                  </span>
                                  <Badge tone="lavender">
                                    {Math.round(partner.confidence * 100)}%
                                  </Badge>
                                  <span className="font-semibold text-[#6B6880]">
                                    Matched Signals:
                                  </span>
                                  {signals.length > 0 ? (
                                    signals.map((sig, sIdx) => (
                                      <Badge key={sIdx} tone="mint">
                                        {sig}
                                      </Badge>
                                    ))
                                  ) : (
                                    <span className="italic text-[#6B6880]">
                                      None recorded
                                    </span>
                                  )}
                                </div>

                                {onReviewStateChange && (
                                  <div className="flex items-center gap-2">
                                    <Button
                                      type="button"
                                      variant="secondary"
                                      size="sm"
                                      onClick={() =>
                                        onReviewStateChange(row.id, "accepted")
                                      }
                                    >
                                      Accept
                                    </Button>
                                    <Button
                                      type="button"
                                      variant="danger"
                                      size="sm"
                                      onClick={() =>
                                        onReviewStateChange(row.id, "rejected")
                                      }
                                    >
                                      Reject
                                    </Button>
                                  </div>
                                )}
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <SourceSideSheet
        source={activeSheet?.source || null}
        fieldValue={activeSheet?.value}
        onClose={() => setActiveSheet(null)}
      />
    </>
  );
}

function CellText({ value, strong = false }: { value: string; strong?: boolean }) {
  if (!value || value === CANT_FIND) {
    return <span className="italic text-[#6B6880]">{CANT_FIND}</span>;
  }
  return (
    <span className={cn("text-[#1F1B2E]", strong && "font-semibold")}>
      {value}
    </span>
  );
}

function MonoCellText({ value }: { value: string }) {
  if (!value || value === CANT_FIND) {
    return (
      <span className="font-mono text-[11px] italic text-[#6B6880]">
        {CANT_FIND}
      </span>
    );
  }
  return (
    <span className="font-mono text-[11px] text-[#1F1B2E]">{value}</span>
  );
}
