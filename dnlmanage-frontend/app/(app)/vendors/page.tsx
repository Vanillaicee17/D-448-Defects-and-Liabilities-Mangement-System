"use client";

import { useState } from "react";
import { Button, Card, Empty, ErrorAlert, Field, Input, Loading, Modal, NotPermitted, PageHeader, Table, Td } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { hasRole, useMe } from "@/lib/session";
import type { Vendor } from "@/lib/types";

type Editing = { mode: "create" } | { mode: "edit"; vendor: Vendor } | null;

export default function VendorsPage() {
  const me = useMe();
  const allowed = hasRole(me, "Admin", "GuaranteeDept", "OverseeingTeam");
  const canEdit = hasRole(me, "Admin", "GuaranteeDept");
  const vendors = useApi<Vendor[]>(allowed ? "/vendors?limit=100" : null);
  const [editing, setEditing] = useState<Editing>(null);
  const [query, setQuery] = useState("");
  const remove = useAction();

  if (!allowed) return <NotPermitted />;

  async function deleteVendor(v: Vendor) {
    if (!window.confirm(`Delete vendor "${v.name}"? This cannot be undone.`)) return;
    const ok = await remove.run(() => api(`/vendors/${v.vendor_id}`, { method: "DELETE" }));
    if (ok) vendors.reload();
  }

  const rows = (vendors.data ?? []).filter((v) =>
    !query || [v.name, v.email, v.phone].some((s) => s?.toLowerCase().includes(query.toLowerCase())),
  );

  return (
    <>
      <PageHeader
        title="Vendors"
        subtitle="Companies that supply equipment and carry out guarantee repairs"
        actions={canEdit && <Button onClick={() => setEditing({ mode: "create" })}>＋ Add vendor</Button>}
      />
      <Card padded={false}>
        <div className="space-y-3 border-b border-slate-100 p-4">
          <Input placeholder="Search vendors…" value={query} onChange={(e) => setQuery(e.target.value)} className="max-w-sm" />
          <ErrorAlert error={remove.error} />
        </div>
        {vendors.loading ? <Loading /> : vendors.error ? <div className="p-4"><ErrorAlert error={vendors.error} /></div> : rows.length === 0 ? (
          <div className="p-5"><Empty title="No vendors found" /></div>
        ) : (
          <Table head={["Name", "Email", "Phone", "Address", ...(canEdit ? [""] : [])]}>
            {rows.map((v) => (
              <tr key={v.vendor_id}>
                <Td className="font-medium text-slate-900">{v.name}</Td>
                <Td>{v.email ? <a href={`mailto:${v.email}`} className="hover:text-sky-700">{v.email}</a> : "—"}</Td>
                <Td className="whitespace-nowrap">{v.phone ?? "—"}</Td>
                <Td className="max-w-xs">{v.address ?? "—"}</Td>
                {canEdit && (
                  <Td className="whitespace-nowrap text-right">
                    <Button size="sm" variant="ghost" onClick={() => setEditing({ mode: "edit", vendor: v })}>Edit</Button>
                    {me.role === "Admin" && <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => deleteVendor(v)}>Delete</Button>}
                  </Td>
                )}
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {editing && (
        <VendorModal
          key={editing.mode === "edit" ? editing.vendor.vendor_id : "new"}
          editing={editing}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); vendors.reload(); }}
        />
      )}
    </>
  );
}

function VendorModal({ editing, onClose, onSaved }: { editing: NonNullable<Editing>; onClose: () => void; onSaved: () => void }) {
  const initial = editing.mode === "edit" ? editing.vendor : null;
  const [form, setForm] = useState({
    name: initial?.name ?? "", email: initial?.email ?? "", phone: initial?.phone ?? "", address: initial?.address ?? "",
  });
  const action = useAction();
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const ok = await action.run(() =>
      initial
        ? api(`/vendors/${initial.vendor_id}`, { method: "PATCH", json: form })
        : api("/vendors", { method: "POST", json: form }),
    );
    if (ok) onSaved();
  }

  return (
    <Modal open title={initial ? "Edit vendor" : "Add vendor"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Company name"><Input required maxLength={100} value={form.name} onChange={set("name")} /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Email"><Input required type="email" value={form.email} onChange={set("email")} /></Field>
          <Field label="Phone" hint="Digits, spaces, + ( ) -"><Input required pattern="^\+?[0-9 ()\-]{6,20}$" value={form.phone} onChange={set("phone")} /></Field>
        </div>
        <Field label="Address"><Input required maxLength={255} value={form.address} onChange={set("address")} /></Field>
        <ErrorAlert error={action.error} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={action.busy}>{initial ? "Save changes" : "Add vendor"}</Button>
        </div>
      </form>
    </Modal>
  );
}
