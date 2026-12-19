"use client";

import type { ReactNode } from "react";
import { SectionTitle } from "@/components/ui/Misc";
import type { FullProfile, LinkedInData } from "@/lib/types";

const OLD_LISTS: [keyof LinkedInData, string][] = [
  ["experience", "Experience"],
  ["education", "Education"],
  ["certifications", "Certifications"],
  ["projects", "Projects"],
  ["honors", "Honors and awards"],
  ["volunteering", "Volunteer experience"],
  ["organizations", "Organizations"],
];

const num = (v: string) => (/^\d+$/.test(v) ? Number(v).toLocaleString("en-US") : v);
const range = (a: string, b: string) => [a, b].filter(Boolean).join(" to ");

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <SectionTitle>{title}</SectionTitle>
      {children}
    </section>
  );
}

function Chip({ children }: { children: ReactNode }) {
  return <span className="rounded-md bg-sunken px-2 py-0.5 text-xs text-ink2">{children}</span>;
}

/** What the Actor returned for the skill list, said plainly when the same skills came back more than once. */
function skillsNote(names: string[]): string {
  const counts = new Map<string, number>();
  names.forEach((n) => counts.set(n, (counts.get(n) ?? 0) + 1));
  const repeated = [...counts.values()].filter((c) => c > 1);
  if (repeated.length === 0) return "";
  if (repeated.every((c) => c === 2)) return `Actor returned ${repeated.length} skills twice.`;
  return `Actor returned ${repeated.length} skills more than once.`;
}

function hasFull(f: FullProfile): boolean {
  return Boolean(
    f.headline || f.about || f.location || f.followers || f.connections || f.current_company.name || f.positions.length ||
      f.educations.length || f.skills.length || f.certifications.length || f.other.length,
  );
}

function FullView({ f }: { f: FullProfile }) {
  const audience = [f.followers && `${num(f.followers)} followers`, f.connections && `${num(f.connections)} connections`].filter(Boolean).join(" · ");
  const place = f.location || f.country_code;
  const badges = [f.verified && "Verified", f.premium && "Premium", f.creator && "Creator", f.influencer && "Influencer"].filter(Boolean) as string[];
  const names = f.skills.map((s) => s.name);
  const note = skillsNote(names);
  const co = f.current_company;
  return (
    <>
      {f.headline && (
        <Block title="Headline">
          <p className="text-sm text-ink">{f.headline}</p>
        </Block>
      )}
      {f.about && (
        <Block title="About">
          <p className="whitespace-pre-line text-sm leading-relaxed text-ink2">{f.about}</p>
        </Block>
      )}
      {(place || audience || f.profile_created) && (
        <Block title="Location and audience">
          <p className="text-sm text-ink2">{[place, audience].filter(Boolean).join(" · ")}</p>
          {f.profile_created && <p className="mt-1 text-xs text-ink3">LinkedIn profile created {f.profile_created}</p>}
        </Block>
      )}
      {badges.length > 0 && (
        <Block title="Profile status">
          <div className="flex flex-wrap gap-1.5">
            {badges.map((b) => (
              <Chip key={b}>{b}</Chip>
            ))}
          </div>
        </Block>
      )}
      {co.name && (
        <Block title="Current company">
          <p className="text-sm text-ink2">
            {co.url ? (
              <a href={co.url} target="_blank" rel="noreferrer" className="text-accent hover:underline">{co.name}</a>
            ) : (
              co.name
            )}
          </p>
        </Block>
      )}
      {f.positions.length > 0 && (
        <Block title="Experience">
          <ul className="space-y-3">
            {f.positions.map((p, i) => (
              <li key={i} className="text-sm text-ink2">
                <div className="font-medium text-ink">
                  {[p.title, p.company].filter(Boolean).join(", ")}
                </div>
                <div className="text-xs text-ink3">
                  {[range(p.start, p.end), p.duration, p.location].filter(Boolean).join(" · ")}
                </div>
                {p.insights && <div className="mt-0.5 text-xs text-ink3">{p.insights}</div>}
                {p.description && <p className="mt-1 whitespace-pre-line leading-relaxed">{p.description}</p>}
              </li>
            ))}
          </ul>
        </Block>
      )}
      {f.educations.length > 0 && (
        <Block title="Education">
          <ul className="space-y-2">
            {f.educations.map((e, i) => (
              <li key={i} className="text-sm text-ink2">
                <div className="font-medium text-ink">{e.school}</div>
                <div className="text-xs text-ink3">
                  {[[e.degree, e.field].filter((x, j, a) => x && a.indexOf(x) === j).join(", "), range(e.start, e.end)].filter(Boolean).join(" · ")}
                </div>
              </li>
            ))}
          </ul>
        </Block>
      )}
      {f.skills.length > 0 && (
        <Block title={`Skills (${f.skills.length})`}>
          <div className="flex flex-wrap gap-1.5">
            {f.skills.map((s, i) => (
              <Chip key={i}>
                {s.name}
                {s.endorsements ? ` · ${s.endorsements}` : ""}
              </Chip>
            ))}
          </div>
          {note && <p className="mt-2 text-xs text-ink3">{note}</p>}
        </Block>
      )}
      {f.certifications.length > 0 && (
        <Block title="Certifications">
          <ul className="space-y-1 text-sm text-ink2">
            {f.certifications.map((c, i) => (
              <li key={i}>
                {[c.name, [c.issuer, c.authority].filter((x, j, a) => x && a.indexOf(x) === j).join(", ")].filter(Boolean).join(", ")}
                {range(c.start, c.end) && <span className="text-xs text-ink3"> ({range(c.start, c.end)})</span>}
              </li>
            ))}
          </ul>
        </Block>
      )}
      {f.other.map((s) => (
        <Block key={s.key} title={s.label}>
          <ul className="list-disc space-y-1 pl-5 text-sm text-ink2">
            {s.items.map((it, i) => (
              <li key={i} className="whitespace-pre-line">{it}</li>
            ))}
          </ul>
        </Block>
      ))}
    </>
  );
}

function partsInFull(f: FullProfile): number {
  return (
    [f.headline, f.about, f.location || f.followers || f.connections, f.current_company.name].filter(Boolean).length +
    [f.positions, f.educations, f.skills, f.certifications, f.other].filter((x) => x.length > 0).length
  );
}

/** What was read from the person's LinkedIn profile. Uses the complete copy when there is one, else the older short lists. */
export function LinkedInSection({ data }: { data?: LinkedInData | null }) {
  if (!data) return null;
  if (data.full && hasFull(data.full)) {
    const parts = partsInFull(data.full);
    return (
      <details className="group rounded-xl border border-line bg-surface">
        <summary className="flex cursor-pointer list-none items-center justify-between px-4 py-3 text-sm font-semibold text-ink">
          Read from LinkedIn
          <span className="text-xs font-normal text-ink3 group-open:hidden">{parts} {parts === 1 ? "part" : "parts"} found</span>
        </summary>
        <div className="space-y-4 border-t border-line p-4">
          <FullView f={data.full} />
        </div>
      </details>
    );
  }

  const place = data.country && !data.location.toLowerCase().includes(data.country.toLowerCase()) ? [data.location, data.country].filter(Boolean).join(", ") : data.location;
  const audience = [data.followers && `${data.followers} followers`, data.connections && `${data.connections} connections`].filter(Boolean).join(" · ");
  const lists = OLD_LISTS.map(([key, title]) => [title, data[key] as string[]] as const).filter(([, items]) => items.length > 0);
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
          <Block title="Headline">
            <p className="text-sm text-ink">{data.headline}</p>
          </Block>
        )}
        {data.about && (
          <Block title="About">
            <p className="whitespace-pre-line text-sm leading-relaxed text-ink2">{data.about}</p>
          </Block>
        )}
        {(place || audience) && (
          <Block title="Location and audience">
            <p className="text-sm text-ink2">{[place, audience].filter(Boolean).join(" · ")}</p>
          </Block>
        )}
        {lists.map(([title, items]) => (
          <Block key={title} title={title}>
            <ul className="list-disc space-y-1 pl-5 text-sm text-ink2">
              {items.map((it, i) => (
                <li key={`${i}-${it}`}>{it}</li>
              ))}
            </ul>
          </Block>
        ))}
        {shownChips.map(([title, items]) => (
          <Block key={title} title={title}>
            <div className="flex flex-wrap gap-1.5">
              {items.map((it, i) => (
                <Chip key={`${i}-${it}`}>{it}</Chip>
              ))}
            </div>
          </Block>
        ))}
      </div>
    </details>
  );
}
