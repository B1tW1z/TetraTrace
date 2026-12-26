// TetraTrace — b1tw1z:3
// Top bar navigation for signed-in pages.

export function userRole(user) {
  if (!user) return "";
  return user.is_admin ? "admin" : user.role || "analyst";
}

/** Links for the top bar; Admin only for roles that can open it (auditors and leads see the audit log). */
export function navItems(user) {
  const role = userRole(user);
  const items = [
    { key: "dashboard", title: "Dashboard", icon: "mdi-view-dashboard-outline", to: { name: "home" }, match: ["home"] },
    { key: "cases", title: "Cases", icon: "mdi-folder-outline", to: { name: "myFolders" },
      match: ["myFolders", "folder", "file", "fileDetails", "fileContent", "caseTimeline", "caseCustody", "investigation"] },
    { key: "shared", title: "Shared with me", icon: "mdi-folder-account-outline", to: { name: "sharedWithMe" }, match: ["sharedWithMe"] },
    { key: "metrics", title: "Metrics", icon: "mdi-chart-box-outline", to: { name: "metrics" }, match: ["metrics"] },
    { key: "api", title: "API", icon: "mdi-api", to: { name: "apiDocs" }, match: ["apiDocs"] },
    { key: "faq", title: "FAQ", icon: "mdi-help-circle-outline", to: { name: "faq" }, match: ["faq"] },
    { key: "about", title: "About", icon: "mdi-information-outline", to: { name: "welcome" }, match: ["welcome"] },
  ];
  if (["admin", "lead", "auditor"].includes(role)) {
    items.push({ key: "admin", title: role === "admin" ? "Admin" : "Audit log", icon: "mdi-shield-account-outline",
      to: { name: "admin" }, match: ["admin"] });
  }
  return items;
}

export function activeKey(items, routeName) {
  const hit = items.find((item) => item.match.includes(routeName));
  return hit ? hit.key : null;
}
