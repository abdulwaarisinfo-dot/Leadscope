// Clickable ideas for the onboarding pills. The AI adds tailored ones on top of these.

export const SERVICES = [
  "Web design", "UI/UX design", "Landing pages", "SaaS development", "Mobile apps", "AI chatbots", "AI voice agents",
  "WhatsApp automation", "Workflow automation", "CRM setup", "Custom software", "E-commerce stores", "SEO",
  "Content writing", "Social media management", "Performance marketing", "Branding", "Video editing",
  "Data dashboards", "Consulting", "IT support", "Lead generation", "Cold email outreach", "Recruitment",
];

export const OFFERS = ["Free 2-week pilot", "Free audit of your current setup", "Free 15-minute demo", "Free design mockup", "Free strategy call"];

export const INDUSTRIES = [
  "Clinics and dental", "Healthcare", "Real estate", "E-commerce", "SaaS", "Restaurants", "Education", "Logistics and transport",
  "Manufacturing", "Textile", "Travel and tourism", "Hospitality", "Law firms", "Accounting", "Construction", "Agencies",
  "Fintech", "Retail", "Automotive", "Non-profits",
];

export const ROLES = [
  "Founder", "Owner", "CEO", "Managing Director", "COO", "Head of Operations", "Operations Manager", "Marketing Manager",
  "Head of Growth", "CTO", "Product Manager", "Sales Manager", "Practice Manager", "Clinic Manager", "HR Manager",
];

export const SIZES = ["Solo", "2 to 10", "11 to 50", "51 to 200", "201 to 1,000", "1,000+"];

export const REGIONS = ["Pakistan", "Saudi Arabia", "UAE", "United Kingdom", "United States", "Canada", "Europe", "Australia", "Middle East", "South Asia", "Global"];

export const PAINS = [
  "Missed calls and leads", "Slow replies to customers", "Manual, repetitive work", "Low website conversions", "Outdated website",
  "Not enough qualified leads", "No-shows and cancellations", "Too much admin", "Poor online visibility", "Support does not scale",
  "Scattered tools and data", "High support costs",
];

export const DISQUALIFIERS = [
  "Sells the same service as us", "Students or job seekers", "No website or online presence", "Fewer than 2 employees",
  "Large company with an in-house team", "Government bodies",
];

export const TONES = [
  "Direct, warm, short. No hype.", "Friendly and casual", "Professional and polished", "Confident and bold", "Calm and consultative",
];

export const TITLES = ["Founder", "Co-Founder", "CEO", "Consultant", "Freelancer", "Account Executive", "Product Builder"];

/** AI suggestions first, then the library, without repeats or items already chosen. */
export function mergeSuggestions(ai: string[] | undefined, library: string[], chosen: string[]): string[] {
  const taken = new Set(chosen.map((c) => c.toLowerCase()));
  const out: string[] = [];
  for (const item of [...(ai ?? []), ...library]) {
    const key = item.toLowerCase();
    if (!taken.has(key)) {
      taken.add(key);
      out.push(item);
    }
  }
  return out;
}
