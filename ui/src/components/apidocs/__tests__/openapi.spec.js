// TetraTrace — b1tw1z:3
import { describe, it, expect } from "vitest";
import {
  accessNote,
  curlFor,
  deref,
  describe as describeText,
  exampleFor,
  groupByTag,
  isWrite,
  matchesOperation,
  parseOperations,
  resolveRef,
  schemaFields,
  shellVar,
  tagLabel,
  typeLabel,
} from "../openapi";
import { SPEC } from "./fixtureSpec";

const ops = parseOperations(SPEC);
const byPath = (method, path) => ops.find((op) => op.method === method && op.path === path);

describe("OpenAPI schema helpers", () => {
  it("resolves $ref and follows chains", () => {
    expect(resolveRef(SPEC, "#/components/schemas/ChatTurn").required).toEqual(["role", "text"]);
    expect(resolveRef(SPEC, "#/components/schemas/Nope")).toEqual({});
    expect(resolveRef(SPEC, "http://elsewhere/x")).toEqual({});
    const chained = { ...SPEC, components: { schemas: { ...SPEC.components.schemas, A: { $ref: "#/components/schemas/ChatTurn" } } } };
    expect(deref(chained, { $ref: "#/components/schemas/A" }).required).toEqual(["role", "text"]);
    const loop = { components: { schemas: { A: { $ref: "#/components/schemas/B" }, B: { $ref: "#/components/schemas/A" } } } };
    expect(() => deref(loop, { $ref: "#/components/schemas/A" })).not.toThrow();
  });

  it("writes readable types", () => {
    const s = SPEC.components.schemas;
    expect(typeLabel(SPEC, s.WorkflowCreateRequest.properties.template_id)).toBe("integer | null");
    expect(typeLabel(SPEC, s.WorkflowCreateRequest.properties.file_ids)).toBe("array<integer>");
    expect(typeLabel(SPEC, s.ChatRequest.properties.history)).toBe("array<ChatTurn>");
    expect(typeLabel(SPEC, s.Body_upload_files_files_upload_post.properties.file)).toBe("file");
    expect(typeLabel(SPEC, s.AdminUserUpdate.properties.role)).toBe('"admin" | "analyst" | "viewer" | null');
    expect(typeLabel(SPEC, { type: "string", format: "date-time" })).toBe("string (date-time)");
    expect(typeLabel(SPEC, undefined)).toBe("any");
  });

  it("lists body fields with required flags", () => {
    const fields = schemaFields(SPEC, { $ref: "#/components/schemas/WorkflowCreateRequest" });
    expect(fields.map((f) => [f.name, f.type, f.required])).toEqual([
      ["folder_id", "integer", true],
      ["file_ids", "array<integer>", true],
      ["template_id", "integer | null", false],
      ["template_params", "object | null", false],
    ]);
  });

  it("builds JSON skeletons, resolving refs and stopping on loops", () => {
    expect(exampleFor(SPEC, { $ref: "#/components/schemas/WorkflowCreateRequest" })).toEqual({
      folder_id: 0,
      file_ids: [0],
      template_id: 0,
      template_params: {},
    });
    expect(exampleFor(SPEC, { $ref: "#/components/schemas/ChatRequest" })).toEqual({
      message: "string",
      folder_id: 0,
      history: [{ role: "string", text: "string" }],
    });
    expect(exampleFor(SPEC, { type: "string", default: "UTC" })).toBe("UTC");
    const loop = { components: { schemas: { N: { type: "object", properties: { next: { $ref: "#/components/schemas/N" } } } } } };
    expect(exampleFor(loop, { $ref: "#/components/schemas/N" })).toEqual({ next: {} });
  });
});

describe("parseOperations", () => {
  it("lists every operation in document order with tags", () => {
    expect(ops.map((op) => `${op.method} ${op.path}`)).toEqual([
      "GET /users/me/",
      "POST /files/upload",
      "POST /folders/{folder_id}/workflows/",
      "GET /folders/{folder_id}/workflows/{workflow_id}/report.pdf",
      "DELETE /folders/{folder_id}",
      "GET /assistant/faq",
      "POST /assistant/chat",
      "PATCH /admin/users/{user_uuid}",
    ]);
    expect(new Set(ops.map((op) => op.id)).size).toBe(ops.length);
  });

  it("hides the browser-only CSRF parameters and sorts path params first", () => {
    const upload = byPath("POST", "/files/upload");
    expect(upload.parameters.map((p) => p.name)).toEqual(["resumableChunkNumber", "resumableTotalSize", "folder_id"]);
    expect(upload.parameters.find((p) => p.name === "resumableTotalSize")).toMatchObject({ required: false, type: "integer | null" });
    const pdf = byPath("GET", "/folders/{folder_id}/workflows/{workflow_id}/report.pdf");
    expect(pdf.parameters.map((p) => `${p.in}:${p.name}`)).toEqual(["path:folder_id", "path:workflow_id", "query:tz"]);
    expect(pdf.parameters[2].default).toBe('"UTC"');
  });

  it("marks operations without security as public", () => {
    expect(ops.filter((op) => op.public).map((op) => op.path)).toEqual(["/assistant/faq"]);
  });

  it("reads request bodies and responses", () => {
    const create = byPath("POST", "/folders/{folder_id}/workflows/");
    expect(create.body).toMatchObject({ contentType: "application/json", schemaName: "WorkflowCreateRequest", required: true });
    expect(create.responses).toEqual([
      { code: "200", description: "Successful Response", contentType: "application/json", type: "WorkflowResponse" },
      { code: "422", description: "Validation Error", contentType: "application/json", type: "HTTPValidationError" },
    ]);
    expect(byPath("POST", "/files/upload").responses[0].type).toBe("");
  });

  it("groups by tag in order of first appearance, with friendly labels", () => {
    const groups = groupByTag(ops);
    expect(groups.map((g) => g.tag)).toEqual(["users", "files", "workflows", "folders", "assistant", "admin"]);
    expect(groups.find((g) => g.tag === "workflows").ops).toHaveLength(2);
    expect(tagLabel("folders")).toBe("Cases & folders");
    expect(tagLabel("new_things")).toBe("New things");
  });

  it("copes with an empty or odd document", () => {
    expect(parseOperations({})).toEqual([]);
    expect(parseOperations(null)).toEqual([]);
    const odd = parseOperations({ paths: { "/x": { get: { responses: {} }, parameters: [] } } });
    expect(odd[0]).toMatchObject({ tag: "other", public: true, body: null });
  });
});

describe("search", () => {
  it("matches every word against method, path, summary and tag", () => {
    const hits = (q) => ops.filter((op) => matchesOperation(op, q)).map((op) => `${op.method} ${op.path}`);
    expect(hits("")).toHaveLength(ops.length);
    expect(hits("PDF")).toEqual(["GET /folders/{folder_id}/workflows/{workflow_id}/report.pdf"]);
    expect(hits("post workflow")).toEqual(["POST /folders/{folder_id}/workflows/"]);
    expect(hits("cases")).toEqual(["DELETE /folders/{folder_id}"]); // via the tag label
    expect(hits("nothing-like-this")).toEqual([]);
  });
});

describe("curlFor", () => {
  it("adds the token header except for public endpoints", () => {
    expect(curlFor(byPath("GET", "/users/me/"))).toBe(`curl -s "$API/users/me/" \\\n  -H "x-openrelik-access-token: $TOKEN"`);
    expect(curlFor(byPath("GET", "/assistant/faq"))).toBe(`curl -s "$API/assistant/faq"`);
  });

  it("turns path parameters into shell variables and sends a JSON skeleton", () => {
    const curl = curlFor(byPath("POST", "/folders/{folder_id}/workflows/"));
    expect(curl).toContain(`curl -s -X POST "$API/folders/$FOLDER_ID/workflows/"`);
    expect(curl).toContain(`-H 'Content-Type: application/json'`);
    expect(curl).toContain(`-d '{"folder_id":0,"file_ids":[0],"template_id":0,"template_params":{}}'`);
  });

  it("adds required query parameters and the multipart file", () => {
    const curl = curlFor(byPath("POST", "/files/upload"));
    expect(curl).toContain(`"$API/files/upload?resumableChunkNumber=$RESUMABLE_CHUNK_NUMBER&folder_id=$FOLDER_ID"`);
    expect(curl).not.toContain("resumableTotalSize");
    expect(curl).toContain(`-F "file=@./evidence.bin"`);
  });

  it("saves file downloads and uses DELETE", () => {
    expect(curlFor(byPath("GET", "/folders/{folder_id}/workflows/{workflow_id}/report.pdf"))).toMatch(/-o report\.pdf$/);
    expect(curlFor(byPath("DELETE", "/folders/{folder_id}"))).toContain(`curl -s -X DELETE "$API/folders/$FOLDER_ID"`);
  });

  it("quotes single quotes inside JSON bodies for the shell", () => {
    const op = { ...byPath("POST", "/assistant/chat"), body: { contentType: "application/json", example: { message: "it's" } } };
    expect(curlFor(op)).toContain(`-d '{"message":"it'\\''s"}'`);
  });

  it("names shell variables after the parameters", () => {
    expect(shellVar("folder_id")).toBe("FOLDER_ID");
    expect(shellVar("resumableChunkNumber")).toBe("RESUMABLE_CHUNK_NUMBER");
    expect(shellVar("x-thing")).toBe("X_THING");
  });
});

describe("descriptions and roles", () => {
  it("drops the Python docstring sections", () => {
    expect(describeText("Get the current user.\n\nArgs:\n    user (User): x")).toEqual(["Get the current user."]);
    expect(describeText("Create a new workflow.\n\nWorkflowCreateRequest (request_body):\n  - folder_id")).toEqual([
      "Create a new workflow.",
    ]);
    expect(describeText("One line\nwrapped.\n\nSecond para.")).toEqual(["One line wrapped.", "Second para."]);
    expect(describeText("")).toEqual([]);
  });

  it("knows which calls read-only roles may make", () => {
    expect(isWrite(byPath("GET", "/users/me/"))).toBe(false);
    expect(isWrite(byPath("POST", "/folders/{folder_id}/workflows/"))).toBe(true);
    expect(isWrite(byPath("DELETE", "/folders/{folder_id}"))).toBe(true);
    expect(isWrite(byPath("POST", "/assistant/chat"))).toBe(false);
    expect(isWrite({ method: "POST", path: "/users/me/apikeys/" })).toBe(false);
    expect(isWrite({ method: "POST", path: "/users/search" })).toBe(false);
    expect(isWrite({ method: "POST", path: "/files/{file_id}/sql/query" })).toBe(false);
  });

  it("explains who may call an endpoint", () => {
    expect(accessNote(byPath("PATCH", "/admin/users/{user_uuid}"))).toMatch(/Admins only/);
    expect(accessNote({ method: "GET", path: "/admin/audit" })).toMatch(/auditors/);
    expect(accessNote(byPath("POST", "/files/upload"))).toMatch(/403/);
    expect(accessNote(byPath("GET", "/assistant/faq"))).toBe("");
    expect(accessNote(byPath("GET", "/users/me/"))).toBe("");
  });
});
