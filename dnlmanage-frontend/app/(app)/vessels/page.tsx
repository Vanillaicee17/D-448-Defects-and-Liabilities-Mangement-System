"use client";

import Link from "next/link";
import { useState } from "react";
import { Button, Card, Empty, ErrorAlert, Field, GuaranteeBadge, Input, Loading, Modal, NotPermitted, PageHeader, Table, Td } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { hasRole, useMe } from "@/lib/session";
import type { Defect, Vessel } from "@/lib/types";
import { formatDate, guaranteeState } from "@/lib/workflow";

export default function VesselsPage() {
  const me = useMe();
  const allowed = hasRole(me, "GuaranteeDept", "OverseeingTeam");
  const vessels = useApi<Vessel[]>(allowed ? "/vessels" : null);
  const defects = useApi<Defect[]>(allowed ? "/defects?limit=200" : null);
  const [creating, setCreating] = useState(false);
  const [query, setQuery] = useState("");

  if (!allowed) return <NotPermitted />;

  const openCount = (id: number) => (defects.data ?? []).filter((d) => d.vessel_id === id && d.status !== "CLOSED").length;
  const rows = (vessels.data ?? []).filter((v) =>
    !query || [v.series_name, v.organisation, String(v.shipyard_yard_number)].some((s) => s?.toLowerCase().includes(query.toLowerCase())),
  );

  return (
    <>
      <PageHeader
        title="Vessels"
        subtitle={me.role === "OverseeingTeam" ? `Vessels of ${me.organisation}` : "All delivered vessels and their guarantee periods"}
        actions={me.role === "GuaranteeDept" && <Button onClick={() => setCreating(true)}>＋ Add vessel</Button>}
      />
      <Card padded={false}>
        <div className="border-b border-slate-100 p-4">
          <Input placeholder="Search name, yard number or organisation…" value={query} onChange={(e) => setQuery(e.target.value)} className="max-w-sm" />
        </div>
        {vessels.loading ? <Loading /> : vessels.error ? <div className="p-4"><ErrorAlert error={vessels.error} /></div> : rows.length === 0 ? (
          <div className="p-5"><Empty title="No vessels found" /></div>
        ) : (
          <Table head={["Vessel", "Yard no.", "Organisation", "Delivered", "Guarantee until", "Open defects", ""]}>
            {rows.map((v) => (
              <tr key={v.vessel_id} className="hover:bg-slate-50">
                <Td><Link href={`/vessels/${v.vessel_id}`} className="font-medium text-slate-900 hover:text-sky-700">{v.series_name ?? `Vessel #${v.vessel_id}`}</Link><div className="text-xs text-slate-500">{v.status}</div></Td>
                <Td>{v.shipyard_yard_number ?? "—"}</Td>
                <Td>{v.organisation}</Td>
                <Td className="whitespace-nowrap">{formatDate(v.delivery_date)}</Td>
                <Td className="whitespace-nowrap">{formatDate(v.date_till_guarantee_period)}</Td>
                <Td>{defects.data ? openCount(v.vessel_id) : "…"}</Td>
                <Td><GuaranteeBadge state={guaranteeState(v.date_till_guarantee_period)} /></Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      <CreateVesselModal open={creating} onClose={() => setCreating(false)} onCreated={() => { setCreating(false); vessels.reload(); }} />
    </>
  );
}

function CreateVesselModal({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: () => void }) {
  const action = useAction();
  const [form, setForm] = useState({ series_name: "", shipyard_yard_number: "", delivery_date: "", date_till_guarantee_period: "", status: "Delivered", organisation: "" });
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const ok = await action.run(() => api("/vessels", { method: "POST", json: { ...form, shipyard_yard_number: Number(form.shipyard_yard_number) } }));
    if (ok) onCreated();
  }

  return (
    <Modal open={open} title="Add vessel" onClose={onClose}>
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
        <Field label="Series / name" className="sm:col-span-2"><Input required maxLength={100} value={form.series_name} onChange={set("series_name")} /></Field>
        <Field label="Shipyard yard number"><Input required type="number" min={1} value={form.shipyard_yard_number} onChange={set("shipyard_yard_number")} /></Field>
        <Field label="Status"><Input required maxLength={100} value={form.status} onChange={set("status")} /></Field>
        <Field label="Delivery date"><Input required type="date" value={form.delivery_date} onChange={set("delivery_date")} /></Field>
        <Field label="Guarantee until"><Input required type="date" min={form.delivery_date || undefined} value={form.date_till_guarantee_period} onChange={set("date_till_guarantee_period")} /></Field>
        <Field label="Owning organisation" hint="Overseeing teams of this organisation will see the vessel." className="sm:col-span-2">
          <Input required maxLength={100} value={form.organisation} onChange={set("organisation")} />
        </Field>
        <div className="sm:col-span-2 space-y-3">
          <ErrorAlert error={action.error} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
            <Button type="submit" busy={action.busy}>Add vessel</Button>
          </div>
        </div>
      </form>
    </Modal>
  );
}
