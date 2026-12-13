"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Alert, Button, Card, Empty, ErrorAlert, Field, Loading, NotPermitted, PageHeader, Select, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { hasRole, useMe } from "@/lib/session";
import type { Defect, DefectHistory, Equipment, EquipmentType, Vendor, Vessel } from "@/lib/types";
import { STATUSES, STATUS_LABEL, actionsFor, formatDate, formatDateTime, vesselLabel } from "@/lib/workflow";

const ACTION_LABEL: Record<string, string> = {
  CREATED: "Defect reported",
  STATUS_UPDATE: "Status changed",
  VENDOR_ASSIGNED: "Vendor assigned",
};

export default function DefectDetailPage() {
  const me = useMe();
  const { id } = useParams<{ id: string }>();
  const defect = useApi<Defect>(`/defects/${id}`);
  const history = useApi<DefectHistory[]>(`/defects/${id}/history`);
  const action = useAction();
  const [notice, setNotice] = useState<string | null>(null);

  const canSeeFleet = hasRole(me, "GuaranteeDept", "OverseeingTeam");
  const d = defect.data;
  const vessel = useApi<Vessel>(canSeeFleet && d ? `/vessels/${d.vessel_id}` : null);
  const equipment = useApi<Equipment[]>(canSeeFleet && d ? `/equipment/vessel/${d.vessel_id}` : null);
  const types = useApi<EquipmentType[]>(canSeeFleet ? "/equipment/types" : null);

  if (me.role === "Admin") return <NotPermitted />;
  if (defect.loading) return <Loading />;
  if (defect.error || !d) return <ErrorAlert error={defect.error ?? "Defect not found"} />;

  const eq = equipment.data?.find((e) => e.equipment_id === d.equipment_id);
  const eqType = eq && types.data?.find((t) => t.equipment_type_id === eq.equipment_type_id);
  const transitions = actionsFor(d.status, me.role);

  async function transition(to: string, label: string) {
    const ok = await action.run(() => api(`/defects/${id}/status`, { method: "PATCH", json: { status: to } }));
    if (ok) {
      setNotice(`${label}: status is now ${STATUS_LABEL[to as keyof typeof STATUS_LABEL]}.`);
      defect.reload();
      history.reload();
    }
  }

  const stepIndex = STATUSES.indexOf(d.status);

  return (
    <>
      <PageHeader
        back={{ href: "/defects", label: "All defects" }}
        title={<span className="flex flex-wrap items-center gap-3">Defect #{d.defect_id} <StatusBadge status={d.status} /></span>}
        subtitle={`Reported ${formatDate(d.created_at)}`}
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card title="Description">
            <p className="whitespace-pre-wrap text-sm leading-6 text-slate-700">{d.description}</p>
          </Card>

          <Card title="Workflow">
            <ol className="flex flex-wrap gap-y-3 text-xs">
              {(["OPEN", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "ACCEPTED", "CLOSED"] as const).map((s, i, all) => {
                const reached = d.status === "REJECTED" ? i <= 3 : i <= stepIndex;
                return (
                  <li key={s} className="flex items-center">
                    <span className={`rounded-full px-2.5 py-1 font-medium ${d.status === s ? "bg-sky-700 text-white" : reached ? "bg-sky-100 text-sky-800" : "bg-slate-100 text-slate-500"}`}>
                      {STATUS_LABEL[s]}
                    </span>
                    {i < all.length - 1 && <span className="mx-1.5 text-slate-300">→</span>}
                  </li>
                );
              })}
            </ol>
            {d.status === "REJECTED" && (
              <p className="mt-3 text-sm text-rose-700">The fix was rejected by the Guarantee Department and needs further work by the vendor.</p>
            )}
          </Card>

          <Card title="History">
            {history.loading ? <Loading /> : history.error ? <ErrorAlert error={history.error} /> : !history.data?.length ? (
              <Empty title="No history yet" />
            ) : (
              <ol className="relative space-y-5 border-l border-slate-200 pl-6">
                {history.data.map((h) => (
                  <li key={h.history_id} className="relative">
                    <span className="absolute -left-[29px] top-1 h-3 w-3 rounded-full border-2 border-white bg-sky-600 ring-1 ring-slate-200" />
                    <p className="text-sm font-medium text-slate-900">
                      {ACTION_LABEL[h.action] ?? h.action}
                      {h.action === "STATUS_UPDATE" && h.new_value && (
                        <span className="font-normal text-slate-600">
                          {" "}— {h.old_value ? `${STATUS_LABEL[h.old_value as keyof typeof STATUS_LABEL] ?? h.old_value} → ` : ""}
                          {STATUS_LABEL[h.new_value as keyof typeof STATUS_LABEL] ?? h.new_value}
                        </span>
                      )}
                      {h.action === "VENDOR_ASSIGNED" && h.new_value && <span className="font-normal text-slate-600"> — {h.new_value}</span>}
                    </p>
                    <p className="text-xs text-slate-500">
                      {formatDateTime(h.timestamp)}{h.changed_by ? ` · user #${h.changed_by}` : ""}
                    </p>
                  </li>
                ))}
              </ol>
            )}
          </Card>
        </div>

        <div className="space-y-6">
          <Card title="Actions">
            <div className="space-y-3">
              {notice && <Alert tone="emerald">{notice}</Alert>}
              <ErrorAlert error={action.error} />
              {transitions.map((t) => (
                <Button key={t.to} variant={t.variant} className="w-full" busy={action.busy} onClick={() => transition(t.to, t.label)}>
                  {t.label}
                </Button>
              ))}
              {d.status === "OPEN" && me.role === "GuaranteeDept" && (
                <AssignVendor defectId={d.defect_id} onAssigned={() => { setNotice("Vendor assigned."); defect.reload(); history.reload(); }} />
              )}
              {transitions.length === 0 && !(d.status === "OPEN" && me.role === "GuaranteeDept") && (
                <p className="text-sm text-slate-500">
                  {d.status === "CLOSED" ? "This defect is closed." : "No actions are available to you at this stage."}
                </p>
              )}
            </div>
          </Card>

          <Card title="Details">
            <dl className="space-y-3 text-sm">
              <div>
                <dt className="text-slate-500">Vessel</dt>
                <dd className="font-medium text-slate-900">
                  {vessel.data ? <Link href={`/vessels/${d.vessel_id}`} className="hover:text-sky-700">{vesselLabel(vessel.data)}</Link> : `#${d.vessel_id}`}
                </dd>
                {vessel.data && <dd className="text-xs text-slate-500">{vessel.data.organisation} · guarantee until {formatDate(vessel.data.date_till_guarantee_period)}</dd>}
              </div>
              <div>
                <dt className="text-slate-500">Equipment</dt>
                <dd className="font-medium text-slate-900">
                  {eqType ? eqType.name : `#${d.equipment_id}`}
                  {eq?.serial_no && <span className="font-normal text-slate-500"> · S/N {eq.serial_no}</span>}
                </dd>
                {eqType?.manufacturer && <dd className="text-xs text-slate-500">{eqType.manufacturer} {eqType.model_no}</dd>}
              </div>
              {d.cost_to_shipyard != null && (
                <div><dt className="text-slate-500">Cost to shipyard</dt><dd className="font-medium">{d.cost_to_shipyard.toLocaleString()}</dd></div>
              )}
              {d.date_of_liquidation && (
                <div><dt className="text-slate-500">Liquidated on</dt><dd className="font-medium">{formatDate(d.date_of_liquidation)}</dd></div>
              )}
            </dl>
          </Card>
        </div>
      </div>
    </>
  );
}

function AssignVendor({ defectId, onAssigned }: { defectId: number; onAssigned: () => void }) {
  const vendors = useApi<Vendor[]>("/vendors?limit=100");
  const [vendorId, setVendorId] = useState("");
  const action = useAction();

  async function assign(e: React.FormEvent) {
    e.preventDefault();
    const ok = await action.run(() => api("/assignments", { method: "POST", json: { defect_id: defectId, vendor_id: Number(vendorId) } }));
    if (ok) onAssigned();
  }

  return (
    <form onSubmit={assign} className="space-y-3 rounded-lg bg-slate-50 p-3">
      <Field label="Assign a vendor" hint="Moves the defect to Assigned and gives the vendor access to it.">
        <Select required value={vendorId} onChange={(e) => setVendorId(e.target.value)} disabled={vendors.loading}>
          <option value="">Select vendor…</option>
          {(vendors.data ?? []).map((v) => <option key={v.vendor_id} value={v.vendor_id}>{v.name}</option>)}
        </Select>
      </Field>
      <ErrorAlert error={action.error ?? vendors.error} />
      <Button type="submit" className="w-full" busy={action.busy} disabled={!vendorId}>Assign vendor</Button>
    </form>
  );
}
