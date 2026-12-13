import type { DefectStatus, Role } from "./types";

export const STATUSES: DefectStatus[] = [
  "OPEN", "ASSIGNED", "IN_PROGRESS", "RESOLVED", "ACCEPTED", "REJECTED", "CLOSED",
];

export const STATUS_LABEL: Record<DefectStatus, string> = {
  OPEN: "Open",
  ASSIGNED: "Assigned",
  IN_PROGRESS: "In progress",
  RESOLVED: "Resolved",
  ACCEPTED: "Accepted",
  REJECTED: "Rejected",
  CLOSED: "Closed",
};

export interface Transition {
  to: DefectStatus;
  role: Role;
  label: string;
  variant: "primary" | "danger" | "secondary";
}

/** Mirrors app/services/defect_workflow.py (the backend remains the source of truth). */
export const TRANSITIONS: Partial<Record<DefectStatus, Transition[]>> = {
  ASSIGNED: [{ to: "IN_PROGRESS", role: "Vendor", label: "Start work", variant: "primary" }],
  IN_PROGRESS: [{ to: "RESOLVED", role: "Vendor", label: "Mark as resolved", variant: "primary" }],
  RESOLVED: [
    { to: "ACCEPTED", role: "GuaranteeDept", label: "Accept fix", variant: "primary" },
    { to: "REJECTED", role: "GuaranteeDept", label: "Reject fix", variant: "danger" },
  ],
  REJECTED: [{ to: "IN_PROGRESS", role: "Vendor", label: "Resume work", variant: "primary" }],
  ACCEPTED: [{ to: "CLOSED", role: "GuaranteeDept", label: "Close defect", variant: "secondary" }],
};

export function actionsFor(status: DefectStatus, role: Role): Transition[] {
  return (TRANSITIONS[status] ?? []).filter((t) => t.role === role);
}

/** Does this defect currently wait on the given role? */
export function needsAction(status: DefectStatus, role: Role): boolean {
  if (status === "OPEN" && role === "GuaranteeDept") return true; // needs a vendor
  return actionsFor(status, role).length > 0;
}

export type GuaranteeState = "active" | "expiring" | "expired" | "unknown";

export function guaranteeState(end: string | null, warnDays = 90): GuaranteeState {
  if (!end) return "unknown";
  const days = daysUntil(end);
  if (days < 0) return "expired";
  return days <= warnDays ? "expiring" : "active";
}

export function daysUntil(isoDate: string): number {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return Math.round((new Date(`${isoDate}T00:00:00`).getTime() - today.getTime()) / 86_400_000);
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  return d.toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(undefined, {
    day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

export function vesselLabel(v: { series_name: string | null; shipyard_yard_number: number | null; vessel_id: number }) {
  const name = v.series_name ?? `Vessel #${v.vessel_id}`;
  return v.shipyard_yard_number ? `${name} (Yard ${v.shipyard_yard_number})` : name;
}
