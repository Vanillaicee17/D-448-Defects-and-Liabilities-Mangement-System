"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Alert, Badge, Button, Card, ErrorAlert, Field, Input, Loading, NotPermitted, PageHeader, Select, Textarea, cx } from "@/components/ui";
import { api, fileToBase64 } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { useMe } from "@/lib/session";
import { REPORT_FIELDS, type Defect, type Equipment, type EquipmentType, type IngestionResult, type Report, type ReportField, type Vessel } from "@/lib/types";
import { vesselLabel } from "@/lib/workflow";

type Source = "pdf" | "email" | "manual";

const EMPTY_REPORT = Object.fromEntries(REPORT_FIELDS.map((f) => [f.name, ""])) as Report;
const MAX_DESCRIPTION = 4000;

/** Turn the reviewed report into the defect description stored on the record. */
function composeDescription(r: Report): string {
  const lines = [r.defect_description.trim()];
  const extra: [string, string][] = [
    ["Guarantee defect no.", r.guarantee_defect_number],
    ["Department", r.department],
    ["System / equipment", r.system_equipment],
    ["Subsystem", r.subsystem_subassembly],
    ["Assistance required", r.assistance_required],
    ["Spares required", r.spares_required],
  ];
  const details = extra.filter(([, v]) => v.trim()).map(([k, v]) => `${k}: ${v.trim()}`);
  if (details.length) lines.push("", ...details);
  return lines.join("\n").trim().slice(0, MAX_DESCRIPTION);
}

/** Suggest the vessel the extracted report refers to (the user still confirms it). */
function matchVessel(report: Report, vessels: Vessel[]): Vessel | undefined {
  const yard = report.shipyard_yard_number.replace(/\D/g, "");
  const name = report.vessel_name.toLowerCase();
  return (
    vessels.find((v) => yard && String(v.shipyard_yard_number) === yard) ??
    vessels.find((v) => name && v.series_name && name.includes(v.series_name.toLowerCase()))
  );
}

function NewDefect() {
  const router = useRouter();
  const params = useSearchParams();
  const vessels = useApi<Vessel[]>("/vessels");
  const types = useApi<EquipmentType[]>("/equipment/types");

  const [source, setSource] = useState<Source>("pdf");
  const [stage, setStage] = useState<"source" | "review">("source");
  const [extraction, setExtraction] = useState<IngestionResult | null>(null);
  const [report, setReport] = useState<Report>(EMPTY_REPORT);
  const [vesselId, setVesselId] = useState(params.get("vessel") ?? "");
  const [equipmentId, setEquipmentId] = useState("");
  const [description, setDescription] = useState("");
  const [matchedVessel, setMatchedVessel] = useState(false);

  const equipment = useApi<Equipment[]>(vesselId ? `/equipment/vessel/${vesselId}` : null);
  const extract = useAction();
  const create = useAction();

  // Email source state
  const [file, setFile] = useState<File | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [attachments, setAttachments] = useState<File[]>([]);

  function startReview(result: IngestionResult | null) {
    const next = { ...EMPTY_REPORT };
    if (result) {
      for (const f of REPORT_FIELDS) {
        const v = result.extracted_fields[f.name];
        if (typeof v === "string") next[f.name] = v;
      }
    }
    setExtraction(result);
    setReport(next);
    setDescription(composeDescription(next));
    const match = result && !vesselId ? matchVessel(next, vessels.data ?? []) : undefined;
    if (match) {
      setVesselId(String(match.vessel_id));
      setEquipmentId("");
    }
    setMatchedVessel(Boolean(match));
    setStage("review");
  }

  async function runExtraction(e: React.FormEvent) {
    e.preventDefault();
    const result = await extract.run(async () => {
      if (source === "pdf") {
        if (!file) throw new Error("Choose a PDF first");
        const form = new FormData();
        form.append("file", file);
        return api<IngestionResult>("/ingestion/pdf", { method: "POST", body: form });
      }
      const encoded = await Promise.all(attachments.map(fileToBase64));
      return api<IngestionResult>("/ingestion/email", { method: "POST", json: { subject, body, attachments: encoded } });
    });
    if (result) startReview(result);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const created = await create.run(() =>
      api<Defect>("/defects", {
        method: "POST",
        json: { vessel_id: Number(vesselId), equipment_id: Number(equipmentId), description: description.trim() },
      }),
    );
    if (created) router.push(`/defects/${created.defect_id}`);
  }

  const setField = (name: ReportField, value: string) => setReport((r) => ({ ...r, [name]: value }));
  const typeName = (id: number) => types.data?.find((t) => t.equipment_type_id === id)?.name ?? `Type #${id}`;

  if (stage === "source") {
    return (
      <>
        <PageHeader back={{ href: "/defects", label: "Defects" }} title="Report a defect" subtitle="Import a defect report or enter it manually. You'll review everything before it's saved." />
        <Card>
          <div className="mb-5 grid gap-3 sm:grid-cols-3">
            {([
              ["pdf", "Upload report PDF", "Digital or scanned — OCR + AI extract the fields"],
              ["email", "From an email", "Paste the email; PDF attachments are read too"],
              ["manual", "Enter manually", "Fill in the report form yourself"],
            ] as const).map(([key, title, hint]) => (
              <button
                key={key}
                type="button"
                onClick={() => setSource(key)}
                className={cx(
                  "rounded-lg p-4 text-left ring-1 transition",
                  source === key ? "bg-sky-50 ring-2 ring-sky-600" : "ring-slate-200 hover:ring-slate-300",
                )}
              >
                <p className="text-sm font-semibold text-slate-900">{title}</p>
                <p className="mt-1 text-xs text-slate-500">{hint}</p>
              </button>
            ))}
          </div>

          {source === "manual" ? (
            <Button onClick={() => startReview(null)}>Continue to report form</Button>
          ) : (
            <form onSubmit={runExtraction} className="space-y-4">
              {source === "pdf" ? (
                <Field label="Defect report (PDF)" hint="Max 10 MB, 10 pages.">
                  <Input type="file" accept="application/pdf,.pdf" required onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
                </Field>
              ) : (
                <>
                  <Field label="Subject"><Input required maxLength={500} value={subject} onChange={(e) => setSubject(e.target.value)} /></Field>
                  <Field label="Body"><Textarea required rows={8} maxLength={50000} value={body} onChange={(e) => setBody(e.target.value)} /></Field>
                  <Field label="PDF attachments (optional)" hint="Up to 5 files.">
                    <Input type="file" multiple accept="application/pdf,.pdf" onChange={(e) => setAttachments(Array.from(e.target.files ?? []).slice(0, 5))} />
                  </Field>
                </>
              )}
              <ErrorAlert error={extract.error} />
              <div className="flex items-center gap-3">
                <Button type="submit" busy={extract.busy}>{extract.busy ? "Extracting…" : "Extract report"}</Button>
                {extract.busy && <span className="text-sm text-slate-500">Running OCR and AI extraction — this can take up to a minute.</span>}
              </div>
            </form>
          )}
        </Card>
      </>
    );
  }

  const officers = extraction
    ? (["hod", "ship_commanding_officer", "overseeing_team", "guarantee_department"] as const)
        .map((k) => [k, extraction.extracted_fields[k]] as const)
        .filter(([, v]) => v && typeof v === "object" && Object.values(v as object).some(Boolean))
    : [];

  return (
    <>
      <PageHeader
        back={{ href: "/defects", label: "Defects" }}
        title="Review & create defect"
        actions={<Button variant="secondary" onClick={() => setStage("source")}>← Change source</Button>}
      />

      {extraction && (
        <div className="mb-6">
          <Alert
            tone={extraction.status === "failed" ? "rose" : extraction.review_required ? "amber" : "emerald"}
            title={
              extraction.status === "failed"
                ? "Automatic extraction failed — please fill in the report manually."
                : `AI extraction ${extraction.review_required ? "needs review" : "complete"} · confidence ${Math.round(extraction.confidence_score * 100)}%`
            }
          >
            {extraction.status !== "failed" && <p>Extracted values are suggestions. Check each field against the original document.</p>}
            {extraction.warnings.length > 0 && (
              <ul className="mt-2 list-disc space-y-0.5 pl-5">{extraction.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
            )}
          </Alert>
        </div>
      )}

      <form onSubmit={submit} className="grid gap-6 lg:grid-cols-5">
        <Card title="Report fields" className="lg:col-span-3">
          <div className="grid gap-4 sm:grid-cols-2">
            {REPORT_FIELDS.map((f) => {
              const filled = Boolean(extraction?.extracted_fields[f.name]);
              const label = filled ? `${f.label} ✦` : f.label;
              return "long" in f ? (
                <Field key={f.name} label={label} className="sm:col-span-2">
                  <Textarea rows={3} maxLength={4000} value={report[f.name]} onChange={(e) => setField(f.name, e.target.value)} />
                </Field>
              ) : (
                <Field key={f.name} label={label}>
                  <Input maxLength={200} value={report[f.name]} onChange={(e) => setField(f.name, e.target.value)} />
                </Field>
              );
            })}
          </div>
          {extraction && <p className="mt-4 text-xs text-slate-500">✦ = filled in by AI extraction</p>}
          {officers.length > 0 && (
            <div className="mt-5 border-t border-slate-100 pt-4">
              <p className="mb-2 text-sm font-medium text-slate-700">Signatories found in the document</p>
              <ul className="space-y-1 text-sm text-slate-600">
                {officers.map(([k, v]) => {
                  const o = v as Record<string, string | null>;
                  return (
                    <li key={k}>
                      <span className="capitalize text-slate-500">{k.replaceAll("_", " ")}:</span>{" "}
                      {[o.rank ?? o.grade, o.name, o.number ?? o.employee_number].filter(Boolean).join(" · ")}
                      {o.remarks && <span className="text-slate-500"> — “{o.remarks}”</span>}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </Card>

        <div className="space-y-6 lg:col-span-2">
          <Card title="Link to the fleet record">
            <div className="space-y-4">
              <Field label="Vessel" hint={matchedVessel ? <Badge tone="sky">Suggested from the report — please confirm</Badge> : undefined}>
                <Select required value={vesselId} onChange={(e) => { setVesselId(e.target.value); setEquipmentId(""); setMatchedVessel(false); }}>
                  <option value="">Select vessel…</option>
                  {(vessels.data ?? []).map((v) => <option key={v.vessel_id} value={v.vessel_id}>{vesselLabel(v)}</option>)}
                </Select>
              </Field>
              <Field label="Equipment" hint={vesselId && equipment.data?.length === 0 ? "No equipment registered on this vessel yet." : undefined}>
                <Select required value={equipmentId} onChange={(e) => setEquipmentId(e.target.value)} disabled={!vesselId || equipment.loading}>
                  <option value="">{vesselId ? "Select equipment…" : "Select a vessel first"}</option>
                  {(equipment.data ?? []).map((eq) => (
                    <option key={eq.equipment_id} value={eq.equipment_id}>
                      {typeName(eq.equipment_type_id)}{eq.serial_no ? ` · S/N ${eq.serial_no}` : ""}
                    </option>
                  ))}
                </Select>
              </Field>
              {report.system_equipment && <p className="text-xs text-slate-500">Report mentions: “{report.system_equipment}”</p>}
            </div>
          </Card>

          <Card title="Defect description" actions={<Button type="button" size="sm" variant="ghost" onClick={() => setDescription(composeDescription(report))}>Rebuild from fields</Button>}>
            <Textarea required minLength={3} maxLength={MAX_DESCRIPTION} rows={9} value={description} onChange={(e) => setDescription(e.target.value)} />
            <p className="mt-1 text-right text-xs text-slate-400">{description.length}/{MAX_DESCRIPTION}</p>
          </Card>

          <ErrorAlert error={create.error ?? vessels.error} />
          <Button type="submit" className="w-full" busy={create.busy} disabled={!vesselId || !equipmentId || description.trim().length < 3}>
            Create defect
          </Button>
        </div>
      </form>
    </>
  );
}

export default function NewDefectPage() {
  const me = useMe();
  if (me.role !== "OverseeingTeam") return <NotPermitted />;
  return (
    <Suspense fallback={<Loading />}>
      <NewDefect />
    </Suspense>
  );
}
