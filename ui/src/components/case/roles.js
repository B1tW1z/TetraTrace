// TetraTrace — b1tw1z:3
// Read-only platform roles (viewer, auditor) cannot create cases, upload evidence or run
// workflows; the server answers 403. The UI hides those actions for them (QA pass B).
import { userRole } from "@/layouts/default/navItems";

export const READ_ONLY_ROLES = ["viewer", "auditor"];

/** Whether the signed-in user's platform role may change things (create, upload, run). */
export function canWritePlatform(user) {
  if (!user) return false;
  return !READ_ONLY_ROLES.includes(userRole(user));
}
