"use client";

import { FileSpreadsheet, UploadCloud } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Checkbox } from "@/components/ui/Fields";
import { Banner } from "@/components/ui/Misc";
import { Modal } from "@/components/ui/Overlay";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/lib/api";
import { cn } from "@/lib/format";
import { refreshLeadViews, useSettings } from "@/lib/hooks";
import type { ImportResult } from "@/lib/types";

export function ImportModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const toast = useToast();
  const { data: settings } = useSettings();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [analyze, setAnalyze] = useState(true);
  const [enrich, setEnrich] = useState(false);
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const close = () => {
    setFile(null);
    setError("");
    onClose();
  };

  const pick = (f: File | undefined | null) => {
    if (!f) return;
    if (!/\.csv$/i.test(f.name)) return setError("Choose a .csv file. In Apollo, use Export, then CSV.");
    setError("");
    setFile(f);
  };

  const submit = async () => {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("analyze", String(analyze));
      form.append("enrich", String(enrich && !!settings?.apollo_configured));
      const res = await api.upload<ImportResult>("/leads/import", form);
      await refreshLeadViews();
      const bits = [`${res.created} added`];
      if (res.skipped_duplicates) bits.push(`${res.skipped_duplicates} duplicates skipped`);
      toast.success(bits.join(", "));
      close();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The import failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={close}
      title="Import leads from a CSV"
      description="Works with Apollo exports and most spreadsheets."
      footer={
        <>
          <Button variant="ghost" onClick={close}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!file} onClick={submit}>
            Import
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]); }}
          onClick={() => input.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
          className={cn("flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed px-4 py-9 text-center transition", drag ? "border-accent bg-accent/5" : "border-line2 hover:bg-sunken/60")}
        >
          {file ? <FileSpreadsheet className="h-6 w-6 text-emerald-600" aria-hidden /> : <UploadCloud className="h-6 w-6 text-ink3" aria-hidden />}
          <p className="text-sm font-medium text-ink">{file ? file.name : "Drop a CSV here, or click to choose"}</p>
          <p className="text-xs text-ink3">{file ? `${(file.size / 1024).toFixed(0)} KB · click to change` : "Up to 500 rows. We read name, title, company, email, LinkedIn URL and website."}</p>
          <input ref={input} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
        </div>
        <Checkbox checked={analyze} onChange={setAnalyze} label="Analyze every lead now" hint="Uses your AI key once per lead. Turn off to review the list first and analyze later." />
        <Checkbox checked={enrich && !!settings?.apollo_configured} disabled={!settings?.apollo_configured} onChange={setEnrich} label="Look up missing emails with Apollo" hint={settings?.apollo_configured ? "Uses Apollo credits for each person without an email." : "Add your Apollo key in Settings to turn this on."} />
        {error && <Banner tone="error">{error}</Banner>}
      </div>
    </Modal>
  );
}
