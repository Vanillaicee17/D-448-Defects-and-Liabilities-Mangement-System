"use client";

import Link from "next/link";
import { useState } from "react";
import { Button, Card, Empty, ErrorAlert, Field, Input, Loading, Modal, NotPermitted, PageHeader, Table, Td } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { hasRole, useMe } from "@/lib/session";
import type { Equipment, EquipmentType, Vendor, Vessel } from "@/lib/types";
import { vesselLabel } from "@/lib/workflow";

export default function EquipmentPage() {
  const me = useMe();
  const allowed = hasRole(me, "Admin", "GuaranteeDept", "OverseeingTeam");
  const fleet = hasRole(me, "GuaranteeDept", "OverseeingTeam");
  const canCreateType = hasRole(me, "Admin", "GuaranteeDept");

  const types = useApi<EquipmentType[]>(allowed ? "/equipment/types" : null);
  const equipment = useApi<Equipment[]>(fleet ? "/equipment" : null);
  const vessels = useApi<Vessel[]>(fleet ? "/vessels" : null);
  const vendors = useApi<Vendor[]>(fleet ? "/vendors?limit=100" : null);
  const [creating, setCreating] = useState(false);

  if (!allowed) return <NotPermitted />;

  const typeName = (id: number) => types.data?.find((t) => t.equipment_type_id === id)?.name ?? `Type #${id}`;
  const vessel = (id: number) => vessels.data?.find((v) => v.vessel_id === id);
  const vendorName = (id: number) => vendors.data?.find((v) => v.vendor_id === id)?.name ?? `Vendor #${id}`;

  return (
    <>
      <PageHeader title="Equipment" subtitle="Equipment catalogue and installed equipment across the fleet" />
      <div className="space-y-6">
        <Card title="Equipment types" padded={false} actions={canCreateType && <Button size="sm" onClick={() => setCreating(true)}>＋ New type</Button>}>
          {types.loading ? <Loading /> : types.error ? <div className="p-4"><ErrorAlert error={types.error} /></div> : !types.data?.length ? (
            <div className="p-5"><Empty title="No equipment types yet" /></div>
          ) : (
            <Table head={["Name", "Manufacturer", "Model"]}>
              {types.data.map((t) => (
                <tr key={t.equipment_type_id}>
                  <Td className="font-medium text-slate-900">{t.name}</Td>
                  <Td>{t.manufacturer ?? "—"}</Td>
                  <Td>{t.model_no ?? "—"}</Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>

        {fleet && (
          <Card title="Installed equipment" padded={false}>
            {equipment.loading ? <Loading /> : equipment.error ? <div className="p-4"><ErrorAlert error={equipment.error} /></div> : !equipment.data?.length ? (
              <div className="p-5"><Empty title="No equipment installed yet">Add equipment from a vessel&apos;s page.</Empty></div>
            ) : (
              <Table head={["Equipment", "Serial no.", "Vessel", "Vendor"]}>
                {equipment.data.map((e) => {
                  const v = vessel(e.vessel_id);
                  return (
                    <tr key={e.equipment_id}>
                      <Td className="font-medium text-slate-900">{typeName(e.equipment_type_id)}</Td>
                      <Td>{e.serial_no ?? "—"}</Td>
                      <Td>{v ? <Link href={`/vessels/${v.vessel_id}`} className="hover:text-sky-700">{vesselLabel(v)}</Link> : `#${e.vessel_id}`}</Td>
                      <Td>{vendorName(e.vendor_id)}</Td>
                    </tr>
                  );
                })}
              </Table>
            )}
          </Card>
        )}
      </div>
      <CreateTypeModal open={creating} onClose={() => setCreating(false)} onCreated={() => { setCreating(false); types.reload(); }} />
    </>
  );
}

function CreateTypeModal({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: () => void }) {
  const action = useAction();
  const [form, setForm] = useState({ name: "", manufacturer: "", model_no: "" });
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const ok = await action.run(() => api("/equipment/types", { method: "POST", json: form }));
    if (ok) { setForm({ name: "", manufacturer: "", model_no: "" }); onCreated(); }
  }

  return (
    <Modal open={open} title="New equipment type" onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Name"><Input required maxLength={100} value={form.name} onChange={set("name")} placeholder="e.g. Main Engine" /></Field>
        <Field label="Manufacturer"><Input required maxLength={100} value={form.manufacturer} onChange={set("manufacturer")} /></Field>
        <Field label="Model number"><Input required maxLength={100} value={form.model_no} onChange={set("model_no")} /></Field>
        <ErrorAlert error={action.error} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={action.busy}>Create type</Button>
        </div>
      </form>
    </Modal>
  );
}
