// TetraTrace — b1tw1z:3
import { describe, it, expect, vi, beforeEach } from "vitest";
import axios from "axios";
import {
  accessKind,
  catalogFromOps,
  catalogTotal,
  loadCatalog,
  matchesRow,
  normalizeCatalog,
  operationIdFor,
} from "../catalog";
import { parseOperations } from "../openapi";
import { CATALOG, SPEC } from "./fixtureSpec";

vi.mock("axios", () => ({ default: { get: vi.fn() } }));


const ops = parseOperations(SPEC);

describe("catalog helpers", () => {
  it("styles each access level", () => {
    expect(accessKind("public")).toMatchObject({ kind: "public", label: "Public" });
    expect(accessKind("signed in")).toMatchObject({ kind: "signed", label: "Signed in" });
    expect(accessKind("signed in (case access)")).toMatchObject({ kind: "signed", label: "Case access" });
    expect(accessKind("write: admin, lead, analyst")).toMatchObject({ kind: "write", label: "Write" });
    expect(accessKind("admin")).toMatchObject({ kind: "admin", label: "Admin" });
    expect(accessKind("admin, lead, auditor")).toMatchObject({ kind: "audit", label: "Audit readers", title: "admin, lead, auditor" });
    expect(accessKind("something new")).toMatchObject({ kind: "other", label: "something new" });
  });

  it("normalizes the server list and drops broken entries", () => {
    const out = normalizeCatalog([
      ...CATALOG,
      { tag: "empty", name: "Empty", endpoints: [] },
      { tag: "bad", endpoints: [{ path: "/x" }, null] },
      null,
      { name: "No endpoints" },
    ]);
    expect(out.map((c) => c.tag)).toEqual(["auth", "folders", "workflows", "admin"]);
    expect(catalogTotal(out)).toBe(6);
    expect(normalizeCatalog({ detail: "Not Found" })).toEqual([]);
  });

  it("builds the same shape from OpenAPI, ordered like the server", () => {
    const cat = catalogFromOps(ops);
    expect(cat.map((c) => c.name)).toEqual([
      "Cases and folders",
      "Evidence and files",
      "Workflows and templates",
      "Assistant",
      "Users and API keys",
      "Administration",
    ]);
    const rows = Object.fromEntries(cat.flatMap((c) => c.endpoints).map((e) => [`${e.method} ${e.path}`, e.access]));
    expect(rows).toEqual({
      "DELETE /api/v1/folders/{folder_id}": "write: admin, lead, analyst",
      "POST /api/v1/files/upload": "write: admin, lead, analyst",
      "POST /api/v1/folders/{folder_id}/workflows/": "write: admin, lead, analyst",
      "GET /api/v1/folders/{folder_id}/workflows/{workflow_id}/report.pdf": "signed in (case access)",
      "GET /api/v1/assistant/faq": "public",
      "POST /api/v1/assistant/chat": "signed in",
      "GET /api/v1/users/me/": "signed in",
      "PATCH /api/v1/admin/users/{user_uuid}": "admin",
    });
  });

  it("links catalog rows to OpenAPI operations", () => {
    expect(operationIdFor(CATALOG[2].endpoints[0], ops)).toBe("op-create-workflow-folders-folder-id-workflows-post");
    expect(operationIdFor(CATALOG[1].endpoints[0], ops)).toBe("op-delete-folder");
    expect(operationIdFor(CATALOG[0].endpoints[0], ops)).toBe("");
    expect(operationIdFor({ method: "GET", path: "/api/v1/admin/audit" }, ops)).toBe("");
  });

  it("filters rows by every word", () => {
    const [row] = CATALOG[3].endpoints;
    expect(matchesRow(row, CATALOG[3], "")).toBe(true);
    expect(matchesRow(row, CATALOG[3], "admin patch")).toBe(true);
    expect(matchesRow(row, CATALOG[3], "administration role")).toBe(true);
    expect(matchesRow(row, CATALOG[3], "pdf")).toBe(false);
  });
});

describe("loadCatalog", () => {
  beforeEach(() => {
    axios.get.mockReset();
  });

  it("uses GET /api/v1/endpoints when the server has it", async () => {
    axios.get.mockResolvedValue({ data: CATALOG });
    const result = await loadCatalog();
    expect(axios.get).toHaveBeenCalledWith(expect.stringMatching(/\/api\/v1\/endpoints$/));
    expect(result.source).toBe("server");
    expect(result.categories).toHaveLength(4);
  });

  it("falls back to openapi.json on an older server", async () => {
    axios.get.mockImplementation((url) =>
      url.endsWith("/endpoints") ? Promise.reject({ response: { status: 404 } }) : Promise.resolve({ data: SPEC }),
    );
    const result = await loadCatalog();
    expect(result.source).toBe("openapi");
    expect(catalogTotal(result.categories)).toBe(8);
  });

  it("reuses a spec it is given instead of fetching it again", async () => {
    axios.get.mockRejectedValue(new Error("404"));
    const result = await loadCatalog({ spec: SPEC });
    expect(axios.get).toHaveBeenCalledTimes(1);
    expect(result.source).toBe("openapi");
  });
});
