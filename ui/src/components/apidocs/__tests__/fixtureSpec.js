// TetraTrace — b1tw1z:3
// A small OpenAPI 3.1 document shaped like the server's (FastAPI) output.
const csrf = [
  { name: "x-csrf-token", in: "header", required: false, schema: { type: "string" } },
  { name: "csrf_token", in: "cookie", required: false, schema: { type: "string" } },
];
const secured = [{ APIKeyCookie: [] }, { APIKeyHeader: [] }];
const validation = {
  description: "Validation Error",
  content: { "application/json": { schema: { $ref: "#/components/schemas/HTTPValidationError" } } },
};

export const SPEC = {
  openapi: "3.1.0",
  info: { title: "FastAPI", version: "0.1.0" },
  servers: [{ url: "/api/v1" }],
  paths: {
    "/users/me/": {
      get: {
        tags: ["users"],
        summary: "Get Current User",
        description: "Get the current user.\n\nArgs:\n    user (schemas.User): The user.",
        operationId: "get_current_user_users_me__get",
        security: secured,
        responses: { 200: { description: "Successful Response", content: { "application/json": { schema: { $ref: "#/components/schemas/UserResponse" } } } } },
      },
    },
    "/files/upload": {
      post: {
        tags: ["files"],
        summary: "Upload Files",
        description: "Uploads a file to the server.\n\nReturns:\n    File: File metadata.",
        operationId: "upload_files_files_upload_post",
        security: secured,
        parameters: [
          { name: "resumableChunkNumber", in: "query", required: true, schema: { type: "integer" } },
          { name: "resumableTotalSize", in: "query", required: false, schema: { anyOf: [{ type: "integer" }, { type: "null" }] } },
          { name: "folder_id", in: "query", required: true, schema: { type: "integer" } },
          ...csrf,
        ],
        requestBody: {
          required: true,
          content: { "multipart/form-data": { schema: { $ref: "#/components/schemas/Body_upload_files_files_upload_post" } } },
        },
        responses: { 201: { description: "Successful Response", content: { "application/json": { schema: {} } } }, 422: validation },
      },
    },
    "/folders/{folder_id}/workflows/": {
      post: {
        tags: ["workflows"],
        summary: "Create Workflow",
        description: "Create a new workflow.\n\nWorkflowCreateRequest (request_body):\n    - folder_id (int): The folder.",
        operationId: "create_workflow_folders__folder_id__workflows__post",
        security: secured,
        parameters: [{ name: "folder_id", in: "path", required: true, schema: { type: "integer" } }, ...csrf],
        requestBody: {
          required: true,
          content: { "application/json": { schema: { $ref: "#/components/schemas/WorkflowCreateRequest" } } },
        },
        responses: {
          200: { description: "Successful Response", content: { "application/json": { schema: { $ref: "#/components/schemas/WorkflowResponse" } } } },
          422: validation,
        },
      },
    },
    "/folders/{folder_id}/workflows/{workflow_id}/report.pdf": {
      get: {
        tags: ["workflows"],
        summary: "Get Workflow Pdf Report",
        description: "Download a PDF of what the workflow analysed and found, with file hashes.",
        operationId: "get_workflow_pdf_report",
        security: secured,
        parameters: [
          { name: "folder_id", in: "path", required: true, schema: { type: "integer" } },
          { name: "workflow_id", in: "path", required: true, schema: { type: "integer" } },
          { name: "tz", in: "query", required: false, schema: { type: "string", default: "UTC" } },
        ],
        responses: { 200: { description: "Successful Response" }, 422: validation },
      },
    },
    "/folders/{folder_id}": {
      delete: {
        tags: ["folders"],
        summary: "Delete Folder",
        operationId: "delete_folder",
        security: secured,
        parameters: [{ name: "folder_id", in: "path", required: true, schema: { type: "integer" } }, ...csrf],
        responses: { 200: { description: "Successful Response" } },
      },
    },
    "/assistant/faq": {
      get: {
        tags: ["assistant"],
        summary: "Get Faq",
        description: "The built-in FAQ. <img src=x onerror=alert(1)>",
        operationId: "get_faq_assistant_faq_get",
        responses: { 200: { description: "Successful Response", content: { "application/json": { schema: { type: "array", items: { type: "object" } } } } } },
      },
    },
    "/assistant/chat": {
      post: {
        tags: ["assistant"],
        summary: "Chat",
        operationId: "chat_assistant_chat_post",
        security: secured,
        parameters: csrf,
        requestBody: { required: true, content: { "application/json": { schema: { $ref: "#/components/schemas/ChatRequest" } } } },
        responses: { 200: { description: "Successful Response" } },
      },
    },
    "/admin/users/{user_uuid}": {
      patch: {
        tags: ["admin"],
        summary: "Update User",
        operationId: "update_user",
        security: secured,
        parameters: [{ name: "user_uuid", in: "path", required: true, schema: { type: "string" } }, ...csrf],
        requestBody: { required: true, content: { "application/json": { schema: { $ref: "#/components/schemas/AdminUserUpdate" } } } },
        responses: { 200: { description: "Successful Response" } },
      },
    },
  },
  components: {
    schemas: {
      Body_upload_files_files_upload_post: {
        properties: { file: { type: "string", format: "binary", title: "File" } },
        type: "object",
        required: ["file"],
      },
      WorkflowCreateRequest: {
        properties: {
          folder_id: { type: "integer" },
          file_ids: { items: { type: "integer" }, type: "array" },
          template_id: { anyOf: [{ type: "integer" }, { type: "null" }] },
          template_params: { anyOf: [{ additionalProperties: true, type: "object" }, { type: "null" }] },
        },
        type: "object",
        required: ["folder_id", "file_ids"],
      },
      WorkflowResponse: { properties: { id: { type: "integer" }, display_name: { type: "string" } }, type: "object" },
      UserResponse: { properties: { username: { type: "string" } }, type: "object" },
      ChatTurn: { properties: { role: { type: "string" }, text: { type: "string" } }, type: "object", required: ["role", "text"] },
      ChatRequest: {
        properties: {
          message: { type: "string", maxLength: 2000 },
          folder_id: { anyOf: [{ type: "integer" }, { type: "null" }] },
          history: { items: { $ref: "#/components/schemas/ChatTurn" }, type: "array", maxItems: 20 },
        },
        type: "object",
        required: ["message"],
      },
      AdminUserUpdate: {
        properties: {
          role: { anyOf: [{ enum: ["admin", "analyst", "viewer"], type: "string" }, { type: "null" }] },
          is_active: { anyOf: [{ type: "boolean" }, { type: "null" }], description: "Approve or disable it's account" },
        },
        type: "object",
      },
      HTTPValidationError: { properties: { detail: { items: { $ref: "#/components/schemas/ValidationError" }, type: "array" } }, type: "object" },
      ValidationError: {
        properties: { loc: { items: { anyOf: [{ type: "string" }, { type: "integer" }] }, type: "array" }, msg: { type: "string" } },
        type: "object",
        required: ["loc", "msg"],
      },
    },
  },
};

// The shape of GET /api/v1/endpoints (server/src/lib/endpoint_catalog.py).
export const CATALOG = [
  {
    tag: "auth",
    name: "Sign-in and tokens",
    description: "Local sign-in, registration, token refresh (API keys), logout. Outside /api/v1.",
    endpoints: [{ method: "GET", path: "/auth/refresh", summary: "Swap a refresh token (API key) for an access token.", access: "public" }],
  },
  {
    tag: "folders",
    name: "Cases and folders",
    description: "Case folders, subfolders, sharing with users and groups.",
    endpoints: [{ method: "DELETE", path: "/api/v1/folders/{folder_id}", summary: "Delete a case or folder.", access: "write: admin, lead, analyst" }],
  },
  {
    tag: "workflows",
    name: "Workflows and templates",
    description: "Build, copy, run and inspect workflows; templates; PDF reports.",
    endpoints: [
      { method: "POST", path: "/api/v1/folders/{folder_id}/workflows/", summary: "Create a new workflow.", access: "write: admin, lead, analyst" },
      { method: "GET", path: "/api/v1/folders/{folder_id}/workflows/{workflow_id}/report.pdf", summary: "Download a PDF.", access: "signed in (case access)" },
    ],
  },
  {
    tag: "admin",
    name: "Administration",
    description: "Accounts, roles, approval, password resets, audit log.",
    endpoints: [
      { method: "PATCH", path: "/api/v1/admin/users/{user_uuid}", summary: "Change a user's role.", access: "admin" },
      { method: "GET", path: "/api/v1/admin/audit", summary: "Newest audit entries first.", access: "admin, lead, auditor" },
    ],
  },
];
