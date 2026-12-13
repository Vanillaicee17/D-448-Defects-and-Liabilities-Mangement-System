export type Role = "Admin" | "GuaranteeDept" | "OverseeingTeam" | "Vendor";

export type DefectStatus =
  | "OPEN" | "ASSIGNED" | "IN_PROGRESS" | "RESOLVED" | "ACCEPTED" | "REJECTED" | "CLOSED";

export interface Me {
  user_id: number;
  name: string | null;
  email: string;
  role: Role;
  organisation: string | null;
  vendor_id: number | null;
  vendor_name: string | null;
}

export interface Defect {
  defect_id: number;
  vessel_id: number;
  equipment_id: number;
  description: string;
  status: DefectStatus;
  created_at: string | null;
  cost_to_shipyard: number | null;
  date_of_liquidation: string | null;
}

export interface DefectHistory {
  history_id: number;
  defect_id: number;
  changed_by: number | null;
  action: string;
  old_value: string | null;
  new_value: string | null;
  timestamp: string;
}

export interface Vessel {
  vessel_id: number;
  series_name: string | null;
  shipyard_yard_number: number | null;
  delivery_date: string | null;
  status: string | null;
  date_till_guarantee_period: string | null;
  organisation: string;
}

export interface Equipment {
  equipment_id: number;
  vessel_id: number;
  vendor_id: number;
  equipment_type_id: number;
  serial_no: string | null;
}

export interface EquipmentType {
  equipment_type_id: number;
  name: string;
  manufacturer: string | null;
  model_no: string | null;
}

export interface Vendor {
  vendor_id: number;
  name: string | null;
  email: string | null;
  phone: string | null;
  address: string | null;
}

export interface User {
  user_id: number;
  name: string | null;
  email: string;
  role_id: number;
  organisation: string | null;
  vendor_id: number | null;
}

export interface RoleRow {
  role_id: number;
  role_name: Role;
}

export interface Assignment {
  assignment_id: number;
  defect_id: number;
  vendor_id: number;
  assigned_by: number | null;
  assignment_date: string | null;
}

export const REPORT_FIELDS = [
  { name: "vessel_name", label: "Vessel name" },
  { name: "shipyard_yard_number", label: "Shipyard yard number" },
  { name: "guarantee_defect_number", label: "Guarantee defect number" },
  { name: "department", label: "Department" },
  { name: "system_equipment", label: "System / equipment" },
  { name: "subsystem_subassembly", label: "Subsystem / subassembly" },
  { name: "delivery_date", label: "Delivery date" },
  { name: "guarantee_period_end_date", label: "Guarantee end date" },
  { name: "defect_description", label: "Defect description", long: true },
  { name: "assistance_required", label: "Assistance required", long: true },
  { name: "spares_required", label: "Spares required", long: true },
] as const;

export type ReportField = (typeof REPORT_FIELDS)[number]["name"];
export type Report = Record<ReportField, string>;

export interface IngestionResult {
  status: "success" | "needs_review" | "failed";
  confidence_score: number;
  review_required: boolean;
  extracted_fields: Partial<Record<ReportField, string | null>> & Record<string, unknown>;
  warnings: string[];
}

export interface AssistantAnswer {
  answered: boolean;
  tool?: string;
  arguments?: Record<string, unknown>;
  result?: Record<string, unknown>;
  message?: string;
  supported_queries?: Record<string, string>;
}
