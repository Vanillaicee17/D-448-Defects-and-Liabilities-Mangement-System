"use client";

import { createContext, useContext } from "react";
import type { Me, Role } from "./types";

export const SessionContext = createContext<Me | null>(null);

export function useMe(): Me {
  const me = useContext(SessionContext);
  if (!me) throw new Error("useMe must be used inside the app shell");
  return me;
}

export function hasRole(me: Me, ...roles: Role[]): boolean {
  return roles.includes(me.role);
}

export const ROLE_LABEL: Record<Role, string> = {
  Admin: "Administrator",
  GuaranteeDept: "Guarantee Department",
  OverseeingTeam: "Overseeing Team",
  Vendor: "Vendor",
};
