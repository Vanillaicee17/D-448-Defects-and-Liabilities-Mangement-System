"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Alert, Button, Card, Empty, GuaranteeBadge, NotPermitted, PageHeader, Spinner, StatusBadge, Table, Td, Textarea } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useMe } from "@/lib/session";
import type { AssistantAnswer, DefectStatus, Role } from "@/lib/types";
import { formatDate, formatDateTime, guaranteeState } from "@/lib/workflow";

const EXAMPLES: Record<Exclude<Role, "Admin">, string[]> = {
  GuaranteeDept: [
    "How many defects are there in each status?",
    "Which defects are resolved and waiting for review?",
    "Which vessels have a guarantee ending in the next 60 days?",
    "Count defects by equipment type",
  ],
  OverseeingTeam: [
    "Show open defects on my vessels",
    "Which of my vessels' guarantees expire within 90 days?",
    "Defects mentioning 'leak' reported this year",
    "How many defects per vessel?",
  ],
  Vendor: [
    "Which defects are assigned to us and not started?",
    "Show defects that were rejected",
    "How many of our defects are in progress?",
  ],
};

interface Turn {
  question: string;
  answer?: AssistantAnswer;
  error?: string;
}

type Row = Record<string, unknown>;

function describeCall(tool: string, args: Record<string, unknown> = {}) {
  const parts = Object.entries(args).map(([k, v]) => `${k}=${typeof v === "string" ? `"${v}"` : String(v)}`);
  return `${tool}(${parts.join(", ")})`;
}

function DefectRows({ defects }: { defects: Row[] }) {
  if (!defects.length) return <Empty title="No matching defects" />;
  return (
    <Table head={["#", "Description", "Vessel", "Reported", "Status"]}>
      {defects.map((d) => (
        <tr key={String(d.defect_id)}>
          <Td className="text-slate-500">{String(d.defect_id)}</Td>
          <Td><Link href={`/defects/${d.defect_id}`} className="font-medium text-slate-900 hover:text-sky-700">{String(d.description).slice(0, 90)}</Link></Td>
          <Td>#{String(d.vessel_id)}</Td>
          <Td className="whitespace-nowrap">{formatDate(d.created_at as string | null)}</Td>
          <Td><StatusBadge status={d.status as DefectStatus} /></Td>
        </tr>
      ))}
    </Table>
  );
}

function VesselRows({ vessels }: { vessels: Row[] }) {
  if (!vessels.length) return <Empty title="No matching vessels" />;
  return (
    <Table head={["Vessel", "Yard no.", "Organisation", "Guarantee ends", ""]}>
      {vessels.map((v) => (
        <tr key={String(v.vessel_id)}>
          <Td><Link href={`/vessels/${v.vessel_id}`} className="font-medium text-slate-900 hover:text-sky-700">{String(v.series_name ?? `#${v.vessel_id}`)}</Link></Td>
          <Td>{String(v.shipyard_yard_number ?? "—")}</Td>
          <Td>{String(v.organisation)}</Td>
          <Td>{formatDate(v.guarantee_end as string | null)}</Td>
          <Td><GuaranteeBadge state={guaranteeState(v.guarantee_end as string | null)} /></Td>
        </tr>
      ))}
    </Table>
  );
}

function ResultView({ answer }: { answer: AssistantAnswer }) {
  const r = answer.result ?? {};
  switch (answer.tool) {
    case "list_defects":
      return <DefectRows defects={(r.defects as Row[]) ?? []} />;
    case "list_vessels":
    case "expiring_guarantees":
      return <VesselRows vessels={(r.vessels as Row[]) ?? []} />;
    case "defect_stats": {
      const groups = (r.groups as Row[]) ?? [];
      const max = Math.max(1, ...groups.map((g) => Number(g.count)));
      if (!groups.length) return <Empty title="No defects to count" />;
      return (
        <ul className="space-y-2.5">
          {groups.map((g, i) => {
            const label = String(g.status ?? g.vessel ?? g.equipment_type ?? "—");
            return (
              <li key={i}>
                <div className="flex justify-between text-sm"><span className="text-slate-600">{label}</span><span className="font-medium">{String(g.count)}</span></div>
                <div className="mt-1 h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-sky-600" style={{ width: `${(Number(g.count) / max) * 100}%` }} /></div>
              </li>
            );
          })}
          <li className="pt-1 text-xs text-slate-500">Total: {String(r.total)}</li>
        </ul>
      );
    }
    case "get_defect":
      return (
        <div className="space-y-3 text-sm">
          <div className="flex items-center gap-3">
            <Link href={`/defects/${r.defect_id}`} className="font-semibold text-slate-900 hover:text-sky-700">Defect #{String(r.defect_id)}</Link>
            <StatusBadge status={r.status as DefectStatus} />
          </div>
          <p className="whitespace-pre-wrap text-slate-700">{String(r.description)}</p>
          <ul className="space-y-1 text-slate-600">
            {((r.history as Row[]) ?? []).map((h, i) => (
              <li key={i}>{formatDateTime(h.timestamp as string)} — {String(h.action)}{h.new_value ? `: ${h.new_value}` : ""}</li>
            ))}
          </ul>
        </div>
      );
    default:
      return <pre className="overflow-x-auto text-xs">{JSON.stringify(r, null, 2)}</pre>;
  }
}

export default function AssistantPage() {
  const me = useMe();
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Block body on purpose: newer browsers return a Promise from scrollIntoView,
    // which React would otherwise try to call as the effect's cleanup.
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns]);

  if (me.role === "Admin") return <NotPermitted />;

  async function ask(q: string) {
    const text = q.trim();
    if (text.length < 3 || busy) return;
    setQuestion("");
    setBusy(true);
    setTurns((t) => [...t, { question: text }]);
    let result: Turn;
    try {
      result = { question: text, answer: await api<AssistantAnswer>("/assistant/query", { method: "POST", json: { question: text } }) };
    } catch (e) {
      const msg = e instanceof ApiError && e.status === 503
        ? "The AI assistant is unavailable right now (is the Ollama model running?)."
        : e instanceof Error ? e.message : "Something went wrong";
      result = { question: text, error: msg };
    }
    setTurns((t) => [...t.slice(0, -1), result]);
    setBusy(false);
  }

  return (
    <>
      <PageHeader
        title="AI assistant"
        subtitle="Ask about defects and vessels in plain English. Answers come straight from the database and only include records you're allowed to see."
      />

      <div className="space-y-4">
        {turns.length === 0 && (
          <Card title="Try asking">
            <div className="flex flex-wrap gap-2">
              {EXAMPLES[me.role].map((ex) => (
                <button key={ex} onClick={() => ask(ex)} className="rounded-full bg-slate-100 px-3 py-1.5 text-sm text-slate-700 hover:bg-sky-50 hover:text-sky-800">
                  {ex}
                </button>
              ))}
            </div>
          </Card>
        )}

        {turns.map((t, i) => (
          <div key={i} className="space-y-3">
            <div className="flex justify-end">
              <div className="max-w-xl rounded-2xl rounded-br-sm bg-sky-700 px-4 py-2.5 text-sm text-white">{t.question}</div>
            </div>
            <Card padded>
              {!t.answer && !t.error ? (
                <div className="flex items-center gap-2 text-sm text-slate-500"><Spinner className="h-4 w-4" /> Working out the query…</div>
              ) : t.error ? (
                <Alert>{t.error}</Alert>
              ) : t.answer && !t.answer.answered ? (
                <div className="space-y-2 text-sm">
                  <p className="text-slate-700">{t.answer.message}</p>
                  <p className="text-slate-500">I can:</p>
                  <ul className="list-disc space-y-0.5 pl-5 text-slate-600">
                    {Object.values(t.answer.supported_queries ?? {}).map((d) => <li key={d}>{d}</li>)}
                  </ul>
                </div>
              ) : t.answer ? (
                <div className="space-y-3">
                  <p className="text-xs text-slate-500">
                    Interpreted as <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-slate-700">{describeCall(t.answer.tool!, t.answer.arguments)}</code>
                  </p>
                  <ResultView answer={t.answer} />
                </div>
              ) : null}
            </Card>
          </div>
        ))}
        <div ref={bottom} />

        <form
          onSubmit={(e) => { e.preventDefault(); ask(question); }}
          className="sticky bottom-4 flex items-end gap-2 rounded-xl bg-white p-3 shadow-lg ring-1 ring-slate-200"
        >
          <Textarea
            rows={2}
            maxLength={500}
            placeholder="e.g. Which defects on vessel 3 are still open?"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(question); } }}
            className="resize-none shadow-none ring-0 focus:ring-0"
          />
          <Button type="submit" busy={busy} disabled={question.trim().length < 3}>Ask</Button>
        </form>
      </div>
    </>
  );
}
