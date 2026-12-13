"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Button, Card, Empty, ErrorAlert, Field, GuaranteeBadge, Input, LinkButton, Loading, Modal, NotPermitted, PageHeader, Select, StatusBadge, Table, Td } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { hasRole, useMe } from "@/lib/session";
import type { Defect, Equipment, EquipmentType, Vendor, Vessel } from "@/lib/types";
import { daysUntil, formatDate, guaranteeState, vesselLabel } from "@/lib/workflow";

export default function VesselDetailPage() {
  const me = useMe();
  const { id } = useParams<{ id: string }>();
  const allowed = hasRole(me, "GuaranteeDept", "OverseeingTeam");
  const vessel = useApi<Vessel>(allowed ? `/vessels/${id}` : null);
  const equipment = useApi<Equipment[]>(allowed ? `/equipment/vessel/${id}` : null);
  const types = useApi<EquipmentType[]>(allowed ? "/equipment/types" : null);
  const vendors = useApi<Vendor[]>(allowed ? "/vendors?limit=100" : null);
  const defects = useApi<Defect[]>(allowed ? "/defects?limit=200" : null);
  const [adding, setAdding] = useState(false);

  if (!allowed) return <NotPermitted />;
  if (vessel.loading) return <Loading />;
  if (vessel.error || !vessel.data) return <ErrorAlert error={vessel.error ?? "Vessel not found"} />;

  const v = vessel.data;
  const state = guaranteeState(v.date_till_guarantee_period);
  const vesselDefects = (defects.data ?? []).filter((d) => d.vessel_id === v.vessel_id);
  const typeName = (tid: number) => types.data?.find((t) => t.equipment_type_id === tid)?.name ?? `Type #${tid}`;
  const vendorName = (vid: number) => vendors.data?.find((x) => x.vendor_id === vid)?.name ?? `Vendor #${vid}`;

  return (
    <>
      <PageHeader
        back={{ href: "/vessels", label: "Vessels" }}
        title={<span className="flex flex-wrap items-center gap-3">{vesselLabel(v)} <GuaranteeBadge state={state} /></span>}
        subtitle={v.organisation}
        actions={me.role === "OverseeingTeam" && <LinkButton href={`/defects/new?vessel=${v.vessel_id}`}>＋ Report defect</LinkButton>}
      />

      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Status", v.status ?? "—"],
          ["Delivered", formatDate(v.delivery_date)],
          ["Guarantee until", formatDate(v.date_till_guarantee_period)],
          ["Guarantee days left", v.date_till_guarantee_period ? Math.max(0, daysUntil(v.date_till_guarantee_period)) : "—"],
        ].map(([label, value]) => (
          <div key={label as string} className="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
            <p className="mt-1 text-lg font-semibold text-slate-900">{value}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Equipment" padded={false} actions={me.role === "GuaranteeDept" && <Button size="sm" onClick={() => setAdding(true)}>＋ Add equipment</Button>}>
          {equipment.loading ? <Loading /> : equipment.error ? <div className="p-4"><ErrorAlert error={equipment.error} /></div> : !equipment.data?.length ? (
            <div className="p-5"><Empty title="No equipment registered" /></div>
          ) : (
            <Table head={["Equipment", "Serial no.", "Vendor"]}>
              {equipment.data.map((e) => (
                <tr key={e.equipment_id}>
                  <Td className="font-medium text-slate-900">{typeName(e.equipment_type_id)}</Td>
                  <Td>{e.serial_no ?? "—"}</Td>
                  <Td>{vendorName(e.vendor_id)}</Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>

        <Card title={`Defects (${vesselDefects.length})`} padded={false}>
          {defects.loading ? <Loading /> : vesselDefects.length === 0 ? (
            <div className="p-5"><Empty title="No defects reported for this vessel" /></div>
          ) : (
            <Table head={["#", "Description", "Status"]}>
              {vesselDefects.map((d) => (
                <tr key={d.defect_id} className="hover:bg-slate-50">
                  <Td className="text-slate-500">{d.defect_id}</Td>
                  <Td><Link href={`/defects/${d.defect_id}`} className="font-medium text-slate-900 hover:text-sky-700">{d.description.length > 70 ? `${d.description.slice(0, 70)}…` : d.description}</Link></Td>
                  <Td><StatusBadge status={d.status} /></Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      </div>

      <AddEquipmentModal
        open={adding}
        vesselId={v.vessel_id}
        types={types.data ?? []}
        vendors={vendors.data ?? []}
        onClose={() => setAdding(false)}
        onCreated={() => { setAdding(false); equipment.reload(); }}
      />
    </>
  );
}

function AddEquipmentModal({ open, vesselId, types, vendors, onClose, onCreated }: {
  open: boolean; vesselId: number; types: EquipmentType[]; vendors: Vendor[]; onClose: () => void; onCreated: () => void;
}) {
  const action = useAction();
  const [typeId, setTypeId] = useState("");
  const [vendorId, setVendorId] = useState("");
  const [serial, setSerial] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const ok = await action.run(() => api("/equipment", {
      method: "POST",
      json: { vessel_id: vesselId, equipment_type_id: Number(typeId), vendor_id: Number(vendorId), serial_no: serial },
    }));
    if (ok) { setSerial(""); onCreated(); }
  }

  return (
    <Modal open={open} title="Add equipment" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Equipment type" hint={types.length === 0 ? <Link href="/equipment" className="text-sky-700">Create an equipment type first</Link> : undefined}>
          <Select required value={typeId} onChange={(e) => setTypeId(e.target.value)}>
            <option value="">Select type…</option>
            {types.map((t) => <option key={t.equipment_type_id} value={t.equipment_type_id}>{t.name}{t.manufacturer ? ` — ${t.manufacturer} ${t.model_no ?? ""}` : ""}</option>)}
          </Select>
        </Field>
        <Field label="Supplying vendor">
          <Select required value={vendorId} onChange={(e) => setVendorId(e.target.value)}>
            <option value="">Select vendor…</option>
            {vendors.map((x) => <option key={x.vendor_id} value={x.vendor_id}>{x.name}</option>)}
          </Select>
        </Field>
        <Field label="Serial number"><Input required maxLength={100} value={serial} onChange={(e) => setSerial(e.target.value)} /></Field>
        <ErrorAlert error={action.error} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={action.busy}>Add equipment</Button>
        </div>
      </form>
    </Modal>
  );
}
