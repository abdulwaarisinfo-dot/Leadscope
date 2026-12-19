"use client";

import { SectionTitle } from "@/components/ui/Misc";
import type { LinkedInData } from "@/lib/types";

const LISTS: [keyof LinkedInData, string][] = [
  ["experience", "Experience"],
  ["education", "Education"],
  ["certifications", "Certifications"],
  ["projects", "Projects"],
  ["honors", "Honors and awards"],
  ["volunteering", "Volunteer experience"],
  ["organizations", "Organizations"],
];

/** What was read from the person's LinkedIn profile, exactly as saved. Empty parts are left out; nothing is filled in. */
export function LinkedInSection({ data }: { data?: LinkedInData | null }) {
  if (!data) return null;
  const place = data.country && !data.location.toLowerCase().includes(data.country.toLowerCase()) ? [data.location, data.country].filter(Boolean).join(", ") : data.location;
  const audience = [data.followers && `${data.followers} followers`, data.connections && `${data.connections} connections`].filter(Boolean).join(" · ");
  const lists = LISTS.map(([key, title]) => [title, data[key] as string[]] as const).filter(([, items]) => items.length > 0);
  const chips: [string, string[]][] = [["Skills", data.skills], ["Languages", data.languages]];
  const shownChips = chips.filter(([, items]) => items.length > 0);
  const parts = [data.headline, data.about, place, audience].filter(Boolean).length + lists.length + shownChips.length;
  if (parts === 0) return null;

  return (
    <details className="group rounded-xl border border-line bg-surface">
      <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-semibold text-ink">
        Read from LinkedIn
        <span className="text-xs font-normal text-ink3 group-open:hidden">{parts} {parts === 1 ? "part" : "parts"} found</span>
      </summary>
      <div className="space-y-4 border-t border-line p-4">
        {data.headline && (
          <section>
            <SectionTitle>Headline</SectionTitle>
            <p className="text-sm text-ink">{data.headline}</p>
          </section>
        )}
        {data.about && (
          <section>
            <SectionTitle>About</SectionTitle>
            <p className="whitespace-pre-line text-sm leading-relaxed text-ink2">{data.about}</p>
          </section>
        )}
        {(place || audience) && (
          <section>
            <SectionTitle>Location and audience</SectionTitle>
            <p className="text-sm text-ink2">{[place, audience].filter(Boolean).join(" · ")}</p>
          </section>
        )}
        {lists.map(([title, items]) => (
          <section key={title}>
            <SectionTitle>{title}</SectionTitle>
            <ul className="list-disc space-y-1 pl-5 text-sm text-ink2">
              {items.map((it, i) => (
                <li key={`${i}-${it}`}>{it}</li>
              ))}
            </ul>
          </section>
        ))}
        {shownChips.map(([title, items]) => (
          <section key={title}>
            <SectionTitle>{title}</SectionTitle>
            <div className="flex flex-wrap gap-1.5">
              {items.map((it, i) => (
                <span key={`${i}-${it}`} className="rounded-md bg-sunken px-2 py-0.5 text-xs text-ink2">{it}</span>
              ))}
            </div>
          </section>
        ))}
      </div>
    </details>
  );
}
