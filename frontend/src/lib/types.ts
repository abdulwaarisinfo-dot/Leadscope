export type Stage =
  | "new"
  | "ready"
  | "invite_sent"
  | "connected"
  | "contacted"
  | "replied"
  | "call_booked"
  | "lost";

export type EvidenceSource = "profile" | "website" | "apollo" | "your_profile" | "inferred";

export interface Analysis {
  extracted: { full_name: string; job_title: string; company_name: string; company_website: string; location: string };
  summary: string;
  fit_score: number;
  fit_label: "strong" | "possible" | "weak";
  scorecard: { key: string; label: string; level: "strong" | "partial" | "weak" | "unknown"; note: string; weight: number }[];
  disqualifier_hit: string;
  prospect_type: "buyer" | "peer" | "";
  confidence: "high" | "medium" | "low" | "";
  score_notes: string[];
  why_fit: string;
  pros: string[];
  cons: string[];
  pains: string[];
  approach: string;
  offer: string;
  linkedin_invite_note: string;
  first_message: { subject: string; body: string };
  follow_ups: { angle: string; body: string }[];
  evidence: { claim: string; source: EvidenceSource }[];
  data_gaps: string[];
  demo: boolean;
}

export interface ActionButton {
  action: string;
  label: string;
  tone: "primary" | "default" | "danger";
  days: number | null;
}

export interface Draft {
  key: string;
  title: string;
  subject: string;
  body: string;
  note?: string;
}

export interface Lead {
  id: number;
  created_at: string;
  updated_at: string;
  full_name: string;
  job_title: string;
  company_name: string;
  employment?: string;
  company_website: string;
  linkedin_url: string;
  location: string;
  email: string;
  phone: string;
  enrich_status: "none" | "found" | "not_found" | "failed";
  source: string;
  notes: string;
  analysis: Analysis | null;
  analysis_status: "none" | "running" | "done" | "failed";
  analysis_error: string;
  fit_feedback: "" | "high" | "right" | "low";
  fit_feedback_note: string;
  stage: Stage;
  next_action: string | null;
  next_action_label: string;
  next_action_at: string | null;
  followups_sent: number;
  invite_sent_at: string | null;
  accepted_at: string | null;
  email_sent_at: string | null;
  linkedin_message_sent_at: string | null;
  contact_path: "email_and_linkedin" | "linkedin_only";
  buttons: ActionButton[];
  more_actions: ActionButton[];
  drafts: Draft[];
}

export interface Activity {
  id: number;
  created_at: string;
  kind: string;
  note: string;
}

export interface FullProfile {
  headline: string;
  about: string;
  location: string;
  country_code: string;
  followers: string;
  connections: string;
  verified: boolean | null;
  premium: boolean | null;
  creator: boolean | null;
  influencer: boolean | null;
  profile_created: string;
  current_company: { name: string; url: string; public_id: string };
  positions: {
    title: string; company: string; company_url: string; location: string; start: string; end: string;
    duration: string; description: string; insights: string;
  }[];
  educations: { school: string; school_url: string; degree: string; field: string; start: string; end: string }[];
  skills: { name: string; endorsements: number | null }[];
  certifications: { name: string; issuer: string; authority: string; start: string; end: string }[];
  other: { key: string; label: string; items: string[] }[];
}

export interface ConnectionsResult {
  marked_accepted: number;
  already_connected: number;
  in_file: number;
}

export interface LinkedInData {
  headline: string;
  about: string;
  location: string;
  country: string;
  followers: string;
  connections: string;
  experience: string[];
  education: string[];
  skills: string[];
  certifications: string[];
  languages: string[];
  honors: string[];
  volunteering: string[];
  organizations: string[];
  projects: string[];
  full?: FullProfile | null;
}

export interface LeadDetail extends Lead {
  profile_text: string;
  profile_data?: LinkedInData | null;
  activities: Activity[];
}

export interface ICP {
  industries: string[];
  roles: string[];
  company_size: string;
  regions: string[];
  pains: string[];
  disqualifiers: string[];
}

export interface Profile {
  business_name: string;
  website_url: string;
  sender_name: string;
  what_we_do: string;
  services: string[];
  offer_notes: string;
  tone: string;
  icp: ICP;
  onboarded: boolean;
  outreach_template: string;
  sender_title: string;
  whatsapp: string;
  booking_url: string;
  video_url: string;
  postal_address: string;
  pricing_notes: string;
  playbook_notes: string;
}

export interface CoachAdvice {
  read: string;
  answer: string;
  reply: string;
  ask_them: string[];
  pricing: string;
  next_step: string;
  watch_out: string[];
}

export interface ChatMessage {
  id: number;
  created_at: string;
  role: "user" | "assistant";
  kind: "client_reply" | "question" | "coach";
  content: string;
  data: CoachAdvice | null;
}

export interface Queue {
  overdue: Lead[];
  today: Lead[];
  upcoming: Lead[];
  counts: { overdue: number; today: number; upcoming: number; due: number };
}

export interface Settings {
  llm_provider: "openai" | "anthropic" | "";
  llm_model: string;
  llm_configured: boolean;
  llm_key_hint: string;
  apollo_configured: boolean;
  apollo_key_hint: string;
  followup_gaps: number[];
  invite_check_days: number;
  closeout_days: number;
  auth_required: boolean;
  demo_mode: boolean;
  uses_server_key: boolean;
  // Today's use of what the server pays for. A limit of null means no limit (the owner, or an account with its own AI key).
  linkedin_reads_used: number;
  linkedin_reads_limit: number | null;
  ai_actions_used: number;
  ai_actions_limit: number | null;
}

export interface ImportResult {
  created: number;
  skipped_duplicates: number;
  skipped_empty: number;
  errors: string[];
}

export interface AuthUser {
  id: number;
  email: string;
  name: string;
  is_admin: boolean;
}

export interface AuthStatus {
  authenticated: boolean;
  user: AuthUser | null;
  first_user: boolean;
  signup_open: boolean;
}

export interface Suggestions {
  services: string[];
  industries: string[];
  roles: string[];
  regions: string[];
  pains: string[];
  disqualifiers: string[];
}

export interface ProfileAnalysis {
  profile: Profile;
  demo: boolean;
  notes: string[];
  read: string[];
  suggestions: Suggestions;
}
