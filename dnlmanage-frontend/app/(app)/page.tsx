"use client";

import Link from "next/link";
import { Card, Empty, ErrorAlert, GuaranteeBadge, LinkButton, Loading, PageHeader, Stat, StatusBadge, Table, Td } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { ROLE_LABEL, hasRole, useMe } from "@/lib/session";
import type { Defect, User, Vendor, Vessel } from "@/lib/types";
import { STATUSES, STATUS_LABEL, daysUntil, formatDate, guaranteeState, needsAction, vesselLabel } from "@/lib/workflow";

export default function DashboardPage() {
  const me = useMe();
  const greeting = `Welcome back${me.name ? `, ${me.name}` : ""}`;
  return (
    <>
      <PageHeader title={greeting} subtitle={ROLE_LABEL[me.role]} />
      {me.role === "Admin" ? <AdminDashboard /> : <OperationsDashboard />}
    </>
  );
}

function AdminDashboard() {
  const users = useApi<User[]>("/users?limit=200");
  const vendors = useApi<Vendor[]>("/vendors?limit=100");
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <Stat label="Users" value={users.data?.length ?? "…"} tone="sky" href="/users" hint="Manage accounts and roles" />
      <Stat label="Vendors" value={vendors.data?.length ?? "…"} tone="violet" href="/vendors" hint="Vendor companies" />
      <Stat label="Equipment types" value="Catalogue" tone="teal" href="/equipment" hint="Equipment master data" />
    </div>
  );
}

function OperationsDashboard() {
  const me = useMe();
  const canSeeVessels = hasRole(me, "GuaranteeDept", "OverseeingTeam");
  const defects = useApi<Defect[]>("/defects?limit=200");
  const vessels = useApi<Vessel[]>(canSeeVessels ? "/vessels" : null);

  if (defects.loading) return <Loading />;
  if (defects.error) return <ErrorAlert error={defects.error} />;

  const list = defects.data ?? [];
  const counts = Object.fromEntries(STATUSES.map((s) => [s, list.filter((d) => d.status === s).length]));
  const active = list.filter((d) => d.status !== "CLOSED").length;
  const waiting = list.filter((d) => needsAction(d.status, me.role));
  const vesselMap = new Map((vessels.data ?? []).map((v) => [v.vessel_id, v]));
  const expiring = (vessels.data ?? [])
    .filter((v) => guaranteeState(v.date_till_guarantee_period) === "expiring")
    .sort((a, b) => (a.date_till_guarantee_period ?? "").localeCompare(b.date_till_guarantee_period ?? ""));

  return (
    <div className="space-y-6">
      {me.role === "OverseeingTeam" && (
        <div className="flex justify-end">
          <LinkButton href="/defects/new">＋ Report a defect</LinkButton>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Active defects" value={active} tone="sky" href="/defects" hint={`${list.length} total`} />
        <Stat label="Awaiting you" value={waiting.length} tone="amber" hint="Defects needing your action" />
        <Stat label="Resolved, pending review" value={counts.RESOLVED} tone="teal" href="/defects?status=RESOLVED" />
        {canSeeVessels ? (
          <Stat label="Guarantees expiring" value={expiring.length} tone="rose" href="/vessels" hint="Within 90 days" />
        ) : (
          <Stat label="Closed" value={counts.CLOSED} tone="slate" href="/defects?status=CLOSED" />
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Defects by status" className="lg:col-span-1">
          <ul className="space-y-2.5">
            {STATUSES.map((s) => {
              const pct = list.length ? (counts[s] / list.length) * 100 : 0;
              return (
                <li key={s}>
                  <Link href={`/defects?status=${s}`} className="group block">
                    <div className="flex justify-between text-sm">
                      <span className="text-slate-600 group-hover:text-slate-900">{STATUS_LABEL[s]}</span>
                      <span className="font-medium text-slate-900">{counts[s]}</span>
                    </div>
                    <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                      <div className="h-1.5 rounded-full bg-sky-600" style={{ width: `${pct}%` }} />
                    </div>
                  </Link>
                </li>
              );
            })}
          </ul>
        </Card>

        <Card title="Needs your action" className="lg:col-span-2" padded={false}>
          {waiting.length === 0 ? (
            <div className="p-5"><Empty title="You're all caught up">No defects are waiting on you.</Empty></div>
          ) : (
            <Table head={["#", "Defect", "Vessel", "Status"]}>
              {waiting.slice(0, 8).map((d) => (
                <tr key={d.defect_id} className="hover:bg-slate-50">
                  <Td className="text-slate-500">{d.defect_id}</Td>
                  <Td>
                    <Link href={`/defects/${d.defect_id}`} className="font-medium text-slate-900 hover:text-sky-700">
                      {d.description.length > 80 ? `${d.description.slice(0, 80)}…` : d.description}
                    </Link>
                  </Td>
                  <Td>{vesselMap.get(d.vessel_id) ? vesselLabel(vesselMap.get(d.vessel_id)!) : `#${d.vessel_id}`}</Td>
                  <Td><StatusBadge status={d.status} /></Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      </div>

      {canSeeVessels && (
        <Card title="Guarantee periods ending in the next 90 days" padded={false}>
          {expiring.length === 0 ? (
            <div className="p-5"><Empty title="No guarantees expiring soon" /></div>
          ) : (
            <Table head={["Vessel", "Organisation", "Guarantee ends", "Days left", ""]}>
              {expiring.map((v) => (
                <tr key={v.vessel_id} className="hover:bg-slate-50">
                  <Td><Link href={`/vessels/${v.vessel_id}`} className="font-medium text-slate-900 hover:text-sky-700">{vesselLabel(v)}</Link></Td>
                  <Td>{v.organisation}</Td>
                  <Td>{formatDate(v.date_till_guarantee_period)}</Td>
                  <Td className="font-medium">{daysUntil(v.date_till_guarantee_period!)}</Td>
                  <Td><GuaranteeBadge state="expiring" /></Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      )}
    </div>
  );
}
