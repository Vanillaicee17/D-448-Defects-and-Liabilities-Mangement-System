"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import { Card, Empty, ErrorAlert, Input, LinkButton, Loading, NotPermitted, PageHeader, Select, StatusBadge, Table, Td } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { hasRole, useMe } from "@/lib/session";
import type { Defect, DefectStatus, Vessel } from "@/lib/types";
import { STATUSES, STATUS_LABEL, formatDate, needsAction, vesselLabel } from "@/lib/workflow";

function DefectList() {
  const me = useMe();
  const router = useRouter();
  const params = useSearchParams();
  const status = (params.get("status") ?? "") as DefectStatus | "";
  const vesselId = params.get("vessel") ?? "";
  const [text, setText] = useState("");

  const canSeeVessels = hasRole(me, "GuaranteeDept", "OverseeingTeam");
  const defects = useApi<Defect[]>("/defects?limit=200");
  const vessels = useApi<Vessel[]>(canSeeVessels ? "/vessels" : null);
  const vesselMap = useMemo(() => new Map((vessels.data ?? []).map((v) => [v.vessel_id, v])), [vessels.data]);

  function setParam(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    router.replace(`/defects${next.size ? `?${next}` : ""}`);
  }

  const rows = (defects.data ?? []).filter(
    (d) =>
      (!status || d.status === status) &&
      (!vesselId || String(d.vessel_id) === vesselId) &&
      (!text || d.description.toLowerCase().includes(text.toLowerCase()) || String(d.defect_id) === text.trim()),
  );

  return (
    <>
      <PageHeader
        title="Defects"
        subtitle={me.role === "Vendor" ? `Defects assigned to ${me.vendor_name ?? "your company"}` : "Guarantee defects across your fleet"}
        actions={me.role === "OverseeingTeam" && <LinkButton href="/defects/new">＋ Report defect</LinkButton>}
      />

      <Card padded={false}>
        <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4">
          <Input placeholder="Search description or #id…" value={text} onChange={(e) => setText(e.target.value)} className="max-w-xs" />
          <Select value={status} onChange={(e) => setParam("status", e.target.value)} className="max-w-[12rem]" aria-label="Status">
            <option value="">All statuses</option>
            {STATUSES.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
          </Select>
          {canSeeVessels && (
            <Select value={vesselId} onChange={(e) => setParam("vessel", e.target.value)} className="max-w-[16rem]" aria-label="Vessel">
              <option value="">All vessels</option>
              {(vessels.data ?? []).map((v) => <option key={v.vessel_id} value={v.vessel_id}>{vesselLabel(v)}</option>)}
            </Select>
          )}
        </div>

        {defects.loading ? <Loading /> : defects.error ? <div className="p-4"><ErrorAlert error={defects.error} /></div> : rows.length === 0 ? (
          <div className="p-5"><Empty title="No defects match these filters" /></div>
        ) : (
          <Table head={["#", "Description", ...(canSeeVessels ? ["Vessel"] : []), "Reported", "Status", ""]}>
            {rows.map((d) => (
              <tr key={d.defect_id} className="cursor-pointer hover:bg-slate-50" onClick={() => router.push(`/defects/${d.defect_id}`)}>
                <Td className="text-slate-500">{d.defect_id}</Td>
                <Td className="max-w-xl">
                  <Link href={`/defects/${d.defect_id}`} className="font-medium text-slate-900 hover:text-sky-700" onClick={(e) => e.stopPropagation()}>
                    {d.description.length > 110 ? `${d.description.slice(0, 110)}…` : d.description}
                  </Link>
                </Td>
                {canSeeVessels && <Td>{vesselMap.get(d.vessel_id) ? vesselLabel(vesselMap.get(d.vessel_id)!) : `#${d.vessel_id}`}</Td>}
                <Td className="whitespace-nowrap">{formatDate(d.created_at)}</Td>
                <Td><StatusBadge status={d.status} /></Td>
                <Td className="whitespace-nowrap text-xs font-medium text-amber-700">{needsAction(d.status, me.role) ? "Action needed" : ""}</Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </>
  );
}

export default function DefectsPage() {
  const me = useMe();
  if (me.role === "Admin") return <NotPermitted />;
  return (
    <Suspense fallback={<Loading />}>
      <DefectList />
    </Suspense>
  );
}
