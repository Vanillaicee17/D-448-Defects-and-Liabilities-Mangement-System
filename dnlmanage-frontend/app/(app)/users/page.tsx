"use client";

import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorAlert, Field, Input, Loading, Modal, NotPermitted, PageHeader, Select, Table, Td } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { ROLE_LABEL, useMe } from "@/lib/session";
import type { RoleRow, User, Vendor } from "@/lib/types";

type Editing = { mode: "create" } | { mode: "edit"; user: User } | null;

const ROLE_TONE = { Admin: "rose", GuaranteeDept: "violet", OverseeingTeam: "sky", Vendor: "amber" } as const;

export default function UsersPage() {
  const me = useMe();
  const isAdmin = me.role === "Admin";
  const users = useApi<User[]>(isAdmin ? "/users?limit=200" : null);
  const roles = useApi<RoleRow[]>(isAdmin ? "/users/roles" : null);
  const vendors = useApi<Vendor[]>(isAdmin ? "/vendors?limit=100" : null);
  const [editing, setEditing] = useState<Editing>(null);
  const [query, setQuery] = useState("");
  const remove = useAction();

  if (!isAdmin) return <NotPermitted />;

  const roleOf = (id: number) => roles.data?.find((r) => r.role_id === id)?.role_name;
  const vendorName = (id: number | null) => (id ? vendors.data?.find((v) => v.vendor_id === id)?.name ?? `#${id}` : null);

  async function deleteUser(u: User) {
    if (!window.confirm(`Delete ${u.email}? Their history entries are kept.`)) return;
    const ok = await remove.run(() => api(`/users/${u.user_id}`, { method: "DELETE" }));
    if (ok) users.reload();
  }

  const rows = (users.data ?? []).filter((u) =>
    !query || [u.name, u.email, u.organisation].some((s) => s?.toLowerCase().includes(query.toLowerCase())),
  );

  return (
    <>
      <PageHeader title="Users" subtitle="Accounts, roles and organisation scope" actions={<Button onClick={() => setEditing({ mode: "create" })}>＋ Add user</Button>} />
      <Card padded={false}>
        <div className="space-y-3 border-b border-slate-100 p-4">
          <Input placeholder="Search name, email or organisation…" value={query} onChange={(e) => setQuery(e.target.value)} className="max-w-sm" />
          <ErrorAlert error={remove.error} />
        </div>
        {users.loading ? <Loading /> : users.error ? <div className="p-4"><ErrorAlert error={users.error} /></div> : rows.length === 0 ? (
          <div className="p-5"><Empty title="No users found" /></div>
        ) : (
          <Table head={["Name", "Email", "Role", "Scope", ""]}>
            {rows.map((u) => {
              const role = roleOf(u.role_id);
              return (
                <tr key={u.user_id}>
                  <Td className="font-medium text-slate-900">{u.name ?? "—"}{u.user_id === me.user_id && <span className="ml-2 text-xs text-slate-500">(you)</span>}</Td>
                  <Td>{u.email}</Td>
                  <Td>{role ? <Badge tone={ROLE_TONE[role]}>{ROLE_LABEL[role]}</Badge> : "—"}</Td>
                  <Td>{role === "Vendor" ? vendorName(u.vendor_id) : u.organisation ?? "—"}</Td>
                  <Td className="whitespace-nowrap text-right">
                    <Button size="sm" variant="ghost" onClick={() => setEditing({ mode: "edit", user: u })}>Edit</Button>
                    {u.user_id !== me.user_id && <Button size="sm" variant="ghost" className="text-rose-600" onClick={() => deleteUser(u)}>Delete</Button>}
                  </Td>
                </tr>
              );
            })}
          </Table>
        )}
      </Card>
      {editing && (
        <UserModal
          key={editing.mode === "edit" ? editing.user.user_id : "new"}
          editing={editing}
          roles={roles.data ?? []}
          vendors={vendors.data ?? []}
          isSelf={editing.mode === "edit" && editing.user.user_id === me.user_id}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); users.reload(); }}
        />
      )}
    </>
  );
}

function UserModal({ editing, roles, vendors, isSelf, onClose, onSaved }: {
  editing: NonNullable<Editing>; roles: RoleRow[]; vendors: Vendor[]; isSelf: boolean; onClose: () => void; onSaved: () => void;
}) {
  const initial = editing.mode === "edit" ? editing.user : null;
  const [form, setForm] = useState({
    name: initial?.name ?? "",
    email: initial?.email ?? "",
    password: "",
    role_id: initial ? String(initial.role_id) : "",
    organisation: initial?.organisation ?? "",
    vendor_id: initial?.vendor_id ? String(initial.vendor_id) : "",
  });
  const action = useAction();
  const roleName = roles.find((r) => String(r.role_id) === form.role_id)?.role_name;
  const isVendor = roleName === "Vendor";
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const payload: Record<string, unknown> = {
      name: form.name,
      email: form.email,
      role_id: Number(form.role_id),
      organisation: isVendor ? null : form.organisation || null,
      vendor_id: isVendor ? Number(form.vendor_id) : null,
    };
    if (form.password) payload.password = form.password;
    const ok = await action.run(() =>
      initial ? api(`/users/${initial.user_id}`, { method: "PATCH", json: payload }) : api("/users", { method: "POST", json: payload }),
    );
    if (ok) onSaved();
  }

  return (
    <Modal open title={initial ? "Edit user" : "Add user"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name"><Input required maxLength={100} value={form.name} onChange={set("name")} /></Field>
          <Field label="Email"><Input required type="email" value={form.email} onChange={set("email")} /></Field>
        </div>
        <Field label="Role" hint={isSelf ? "You can't change your own role." : undefined}>
          <Select required value={form.role_id} onChange={set("role_id")} disabled={isSelf}>
            <option value="">Select role…</option>
            {roles.map((r) => <option key={r.role_id} value={r.role_id}>{ROLE_LABEL[r.role_name] ?? r.role_name}</option>)}
          </Select>
        </Field>
        {isVendor ? (
          <Field label="Vendor company" hint="The user will only see defects assigned to this vendor.">
            <Select required value={form.vendor_id} onChange={set("vendor_id")}>
              <option value="">Select vendor…</option>
              {vendors.map((v) => <option key={v.vendor_id} value={v.vendor_id}>{v.name}</option>)}
            </Select>
          </Field>
        ) : (
          <Field label="Organisation" hint={roleName === "OverseeingTeam" ? "Overseeing users only see vessels of this organisation." : undefined}>
            <Input required={roleName === "OverseeingTeam"} maxLength={100} value={form.organisation} onChange={set("organisation")} />
          </Field>
        )}
        <Field
          label={initial ? "New password (optional)" : "Password"}
          hint="At least 12 characters with 3 of: lowercase, uppercase, digit, symbol."
        >
          <Input type="password" autoComplete="new-password" required={!initial} minLength={12} maxLength={72} value={form.password} onChange={set("password")} />
        </Field>
        <ErrorAlert error={action.error} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={action.busy}>{initial ? "Save changes" : "Create user"}</Button>
        </div>
      </form>
    </Modal>
  );
}
