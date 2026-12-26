// TetraTrace — b1tw1z:3
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { createNdjsonParser, readNdjsonStream } from "../ndjson.js";

vi.mock("axios", () => {
  const instance = () => ({
    interceptors: { request: { use: vi.fn() }, response: { use: vi.fn() } },
    get: vi.fn(),
    post: vi.fn(),
  });
  return { default: { create: vi.fn(instance), get: vi.fn() } };
});

import axios from "axios";
import RestApiClient from "@/RestApiClient";

function bodyOf(chunks) {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      chunks.forEach((c) => controller.enqueue(typeof c === "string" ? encoder.encode(c) : c));
      controller.close();
    },
  });
}

const STREAM = [
  '{"type":"details","source":"summary","model":"m","details":"Overall: HIGH"}\n{"type":"tok',
  'en","text":"Hel"}\n',
  '{"type":"token","text":"lo"}\n\n{"type":"final","reply":"Hello.","source":"summary"}',
];

describe("createNdjsonParser", () => {
  it("emits complete lines and joins lines split across chunks", () => {
    const events = [];
    const parser = createNdjsonParser((e) => events.push(e));
    STREAM.forEach((c) => parser.push(c));
    expect(events.map((e) => e.type)).toEqual(["details", "token", "token"]);
    parser.end(); // the last line had no newline
    expect(events.map((e) => e.type)).toEqual(["details", "token", "token", "final"]);
    expect(events[1].text + events[2].text).toBe("Hello");
  });

  it("skips blank lines and rejects broken JSON", () => {
    const events = [];
    const parser = createNdjsonParser((e) => events.push(e));
    parser.push("\n  \n{\"type\":\"final\"}\r\n");
    expect(events).toEqual([{ type: "final" }]);
    expect(() => parser.push("{not json}\n")).toThrow();
  });
});

describe("readNdjsonStream", () => {
  it("reads a byte stream, calls back per event and resolves with the final event", async () => {
    const seen = [];
    const final = await readNdjsonStream(bodyOf(STREAM), (e) => seen.push(e.type));
    expect(seen).toEqual(["details", "token", "token", "final"]);
    expect(final).toEqual({ type: "final", reply: "Hello.", source: "summary" });
  });

  it("decodes multi-byte characters split between chunks", async () => {
    const bytes = new TextEncoder().encode('{"type":"token","text":"→ é"}\n');
    const seen = [];
    await readNdjsonStream(bodyOf([bytes.slice(0, 25), bytes.slice(25)]), (e) => seen.push(e.text));
    expect(seen).toEqual(["→ é"]);
  });

  it("resolves null when there is no final event", async () => {
    expect(await readNdjsonStream(bodyOf(['{"type":"token","text":"x"}\n']))).toBeNull();
  });
});

describe("RestApiClient.assistantChatStream", () => {
  const realFetch = globalThis.fetch;
  beforeEach(() => {
    sessionStorage.setItem("csrfToken", "csrf-123");
  });
  afterEach(() => {
    globalThis.fetch = realFetch;
    sessionStorage.clear();
  });

  it("posts with cookies and the CSRF header, and returns the final event", async () => {
    globalThis.fetch = vi.fn(async () => new Response(bodyOf(STREAM), { status: 200 }));
    const seen = [];
    const final = await RestApiClient.assistantChatStream("summarise", { folderId: "55" }, [], (e) => seen.push(e.type));
    const [url, init] = globalThis.fetch.mock.calls[0];
    expect(url).toMatch(/\/api\/v1\/assistant\/chat\/stream$/);
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(init.headers["X-CSRF-Token"]).toBe("csrf-123");
    expect(JSON.parse(init.body)).toEqual({ message: "summarise", history: [], folder_id: 55 });
    expect(seen).toEqual(["details", "token", "token", "final"]);
    expect(final.reply).toBe("Hello.");
  });

  it("refreshes an expired session once and retries", async () => {
    axios.get.mockResolvedValue({ data: { new_csrf_token: "csrf-new" } });
    globalThis.fetch = vi
      .fn()
      .mockResolvedValueOnce(new Response("{}", { status: 401 }))
      .mockResolvedValueOnce(new Response(bodyOf(STREAM), { status: 200 }));
    const final = await RestApiClient.assistantChatStream("hi");
    expect(axios.get).toHaveBeenCalledWith(expect.stringMatching(/\/auth\/refresh$/), { withCredentials: true });
    expect(globalThis.fetch.mock.calls[1][1].headers["X-CSRF-Token"]).toBe("csrf-new");
    expect(final.type).toBe("final");
  });

  it("throws with the status for errors, and when the stream has no final event", async () => {
    globalThis.fetch = vi.fn(async () => new Response(JSON.stringify({ detail: "No access to folder" }), { status: 403 }));
    await expect(RestApiClient.assistantChatStream("summarise", { folderId: 1 })).rejects.toMatchObject({
      response: { status: 403, data: { detail: "No access to folder" } },
    });
    globalThis.fetch = vi.fn(async () => new Response(bodyOf(['{"type":"token","text":"x"}\n']), { status: 200 }));
    await expect(RestApiClient.assistantChatStream("x")).rejects.toThrow("without a reply");
  });
});
