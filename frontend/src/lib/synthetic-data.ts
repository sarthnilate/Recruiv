import type { LeadRow } from "@/components/DataTable";

export const SYNTHETIC_STATS = {
  totalPostsAnalysed: 2,
  totalEmployers: 2,
  totalRecruitmentPartners: 3,
  totalRecords: 5,
};

export const SYNTHETIC_EMPLOYERS: LeadRow[] = [
  {
    id: "syn-emp-1",
    name: "Maya Lin (SYNTHETIC)",
    email: "maya.lin@novapay.example",
    contact_number: "+1-415-555-0188",
    company_name: "NovaPay Systems",
    linkedin_profile_url: "https://www.linkedin.com/in/maya-lin-synthetic",
    post_url:
      "https://www.linkedin.com/posts/maya-lin-synthetic_hiring-backend-activity-724891234567890",
    remark: "EMPLOYERS",
    source_ref: "post",
    is_synthetic: true,
  },
  {
    id: "syn-emp-2",
    name: "Arjun Mehta (SYNTHETIC)",
    email: "Can't Find",
    contact_number: "Can't Find",
    company_name: "FinGrid Cloud",
    linkedin_profile_url: "https://www.linkedin.com/in/arjun-mehta-synthetic",
    post_url:
      "https://www.linkedin.com/feed/update/urn:li:activity:724891234567999",
    remark: "EMPLOYERS",
    source_ref: "author_profile",
    is_synthetic: true,
  },
];

export const SYNTHETIC_PARTNERS: LeadRow[] = [
  {
    id: "syn-part-1",
    name: "Daniel Brooks (SYNTHETIC)",
    email: "daniel@apextechstaffing.example",
    contact_number: "+1-312-555-0142",
    company_name: "Apex Tech Staffing",
    linkedin_profile_url: "https://www.linkedin.com/in/daniel-brooks-synthetic",
    post_url:
      "https://www.linkedin.com/posts/maya-lin-synthetic_hiring-backend-activity-724891234567890",
    remark: "RECRUITMENT PARTNERS",
    source_ref: "comment:1",
    is_synthetic: true,
  },
  {
    id: "syn-part-2",
    name: "Carlos Vega (SYNTHETIC)",
    email: "cvega@summittalent.example",
    contact_number: "Can't Find",
    company_name: "Summit Talent Solutions",
    linkedin_profile_url: "Can't Find",
    post_url:
      "https://www.linkedin.com/posts/maya-lin-synthetic_hiring-backend-activity-724891234567890",
    remark: "RECRUITMENT PARTNERS",
    source_ref: "comment:3",
    is_synthetic: true,
  },
  {
    id: "syn-part-3",
    name: "Neha Kapoor (SYNTHETIC)",
    email: "neha.k@talentorbit.example",
    contact_number: "+91-98200-00123",
    company_name: "TalentOrbit Consulting",
    linkedin_profile_url: "https://www.linkedin.com/in/neha-kapoor-synthetic",
    post_url:
      "https://www.linkedin.com/feed/update/urn:li:activity:724891234567999",
    remark: "RECRUITMENT PARTNERS",
    source_ref: "comment:2",
    is_synthetic: true,
  },
];
