export const CANT_FIND = "Can't Find";

export type SourceType = "post" | "comment" | "author_profile" | "user_provided";
export type ReviewState = "accepted" | "needs_review" | "rejected";

export interface ExtractionSourceItem {
  id: string;
  post_id: string;
  owner_type: "employer" | "recruitment_partner";
  owner_id: string;
  field: string;
  source_type: SourceType;
  comment_index?: number | null;
  snippet: string;
  full_text: string;
  start_offset?: number | null;
  end_offset?: number | null;
}

export interface EmployerRow {
  id: string;
  post_id: string;
  name: string;
  email: string;
  contact_number: string;
  company_name: string;
  linkedin_profile_url: string;
  post_url: string;
  remark: "EMPLOYERS";
  seen_in_posts_count: number;
  sources: ExtractionSourceItem[];
  created_at: string;
  updated_at: string;
}

export interface RecruitmentPartnerRow {
  id: string;
  post_id: string;
  name: string;
  email: string;
  contact_number: string;
  company_name: string;
  linkedin_profile_url: string;
  post_url: string;
  remark: "RECRUITMENT PARTNERS";
  confidence: number;
  signals_json: string;
  review_state: ReviewState;
  seen_in_posts_count: number;
  sources: ExtractionSourceItem[];
  created_at: string;
  updated_at: string;
}

export interface PostSummaryItem {
  id: string;
  url: string;
  author_name: string;
  author_profile_url: string;
  post_content: string;
  content_mode: "paste" | "file" | "screenshot" | "api";
  comments_count: number;
  analysed_at: string;
  status: string;
  access_note?: string | null;
  employer_count: number;
  partner_count: number;
}

export interface PostDetailItem extends PostSummaryItem {
  employers: EmployerRow[];
  recruitment_partners: RecruitmentPartnerRow[];
  extraction_sources: ExtractionSourceItem[];
}
