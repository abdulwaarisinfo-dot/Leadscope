"use client";

import { useEffect, useState } from "react";
import { Textarea } from "@/components/ui/Fields";
import { CopyButton } from "@/components/ui/Misc";

interface Props {
  title: string;
  hint?: string;
  note?: string;
  subject?: string;
  body: string;
  onSave: (field: "subject" | "body", value: string) => Promise<void> | void;
}

/** A message you can tweak in place. Saves when you click away; copy buttons for fast sending. */
export function DraftEditor({ title, hint, note, subject, body, onSave }: Props) {
  const [subj, setSubj] = useState(subject ?? "");
  const [text, setText] = useState(body);
  const [saved, setSaved] = useState(false);

  useEffect(() => setText(body), [body]);
  useEffect(() => setSubj(subject ?? ""), [subject]);

  const commit = async (field: "subject" | "body", value: string, original: string) => {
    if (value === original) return;
    await onSave(field, value);
    setSaved(true);
    setTimeout(() => setSaved(false), 1500);
  };

  return (
    <div className="rounded-xl border border-line bg-surface">
      <div className="flex items-center justify-between border-b border-line px-3 py-1.5">
        <div className="flex items-baseline gap-2">
          <span className="text-sm font-medium text-ink">{title}</span>
          {hint && <span className="text-xs text-ink3">{hint}</span>}
        </div>
        <div className="flex items-center gap-1">
          {saved && <span className="text-xs text-emerald-700">Saved</span>}
          {subject !== undefined && subject !== "" && <CopyButton text={subj} label="Subject" />}
          <CopyButton text={text} label={subject ? "Body" : "Copy"} />
        </div>
      </div>
      {note && <p className="border-b border-line bg-amber-50 px-3 py-1.5 text-xs text-amber-900">{note}</p>}
      {subject !== undefined && subject !== "" && (
        <input
          value={subj}
          onChange={(e) => setSubj(e.target.value)}
          onBlur={() => commit("subject", subj, subject)}
          aria-label={`${title} subject`}
          className="w-full border-b border-line bg-transparent px-3 py-2 text-sm font-medium text-ink outline-none focus:bg-sunken/50"
        />
      )}
      <Textarea
        autoGrow
        minRows={2}
        value={text}
        aria-label={`${title} text`}
        onChange={(e) => setText(e.target.value)}
        onBlur={() => commit("body", text, body)}
        className="rounded-none border-0 bg-transparent focus:ring-0"
      />
      {text.length > 0 && title.toLowerCase().includes("request") && (
        <div className={`px-3 pb-2 text-right text-xs ${text.length > 300 ? "text-bad" : "text-ink3"}`}>{text.length}/300</div>
      )}
    </div>
  );
}
