/** Seeded accounts (apps/api/src/oualimp/seed.py). All share one password. */
export const PASSWORD = "Ouali-demo-2026";

export const USERS = {
  admin: "directeur",
  manager: "manager",
  agentBld: "agent.bld",
  agentOrn: "agent.orn",
  cashier: "caissier1", // BLD + ORN
  cashierBld: "caissier2", // BLD only; reserved for the cash closing spec
  guardBld: "gardien.bld",
  guardOrn: "gardien.orn",
} as const;

export type RoleName = keyof typeof USERS;
export const ROLES = Object.keys(USERS) as RoleName[];

export const authFile = (role: RoleName) => `.auth/${role}.json`;
