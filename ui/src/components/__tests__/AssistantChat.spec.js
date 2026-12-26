// TetraTrace — b1tw1z:3
import { describe, it, expect, vi, beforeEach } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";
import { createTestingPinia } from "@pinia/testing";

vi.mock("@/RestApiClient", () => ({
  default: {
    assistantChat: vi.fn(),
    getFolder: vi.fn(() => Promise.resolve({ display_name: "Malicious evidence" })),
  },
}));

import RestApiClient from "@/RestApiClient";
import AssistantChat, { NO_CASE_REPLY } from "../AssistantChat.vue";

const vuetify = createVuetify({ components, directives });

const DETAILS = [
  "Overall: CRITICAL across 7 workflow(s) and 42 task(s); 0 failed, 0 still running.",
  "- [CRITICAL] TetraTrace Email Analysis: Headers in Phishing email: email: 2 message(s), 2 suspicious",
  "- [CRITICAL] TetraTrace Document Analysis in Suspicious document: documents: 4 with active content",
  "- [HIGH] TetraTrace Suricata IDS: IDS alerts in Network triage: network: 33 alert(s)",
  "- [HIGH] TetraTrace Log Analysis: Log rules in Log review: logs: 10 high-severity finding(s)",
  "- [HIGH] TetraTrace Malware Analysis in Files: YARA: 2 of 9 file(s) flagged",
  "- ... and 9 more finding(s) at MEDIUM or above.",
].join("\n");

function mountChat({ folderId = null, llms = [{ name: "ollama", config: { model: "qwen2.5:0.5b" } }] } = {}) {
  return mount(AssistantChat, {
    attachTo: document.body,
    global: {
      plugins: [
        vuetify,
        createTestingPinia({ initialState: { app: { systemConfig: { active_llms: llms } } } }),
      ],
      mocks: { $route: { params: folderId ? { folderId } : {} } },
      stubs: { RouterLink: { template: "<a><slot /></a>" } },
    },
  });
}

async function openChat(wrapper) {
  await wrapper.find("button.launch").trigger("click");
  await flushPromises();
}

async function ask(wrapper, text) {
  await wrapper.find("textarea").setValue(text);
  await wrapper.find("textarea").trigger("keydown", { key: "Enter" });
  await flushPromises();
}

describe("AssistantChat", () => {
  beforeEach(() => {
    RestApiClient.assistantChat.mockReset();
  });

  it("starts closed and opens with a greeting and suggestion chips", async () => {
    const wrapper = mountChat();
    expect(wrapper.find(".pnl").exists()).toBe(false);
    await openChat(wrapper);
    expect(wrapper.find(".pnl").text()).toContain("Case assistant");
    expect(wrapper.findAll(".chip").map((c) => c.text())).toContain("Summarise this case");
    wrapper.unmount();
  });

  it("shows the model badge, or FAQ only without a model", async () => {
    let wrapper = mountChat();
    await openChat(wrapper);
    expect(wrapper.find(".badge-off").text()).toBe("Qwen2.5 0.5B · offline");
    wrapper.unmount();
    wrapper = mountChat({ llms: [] });
    await openChat(wrapper);
    expect(wrapper.find(".badge-off").text()).toBe("no model · FAQ only");
    wrapper.unmount();
  });

  it("toggles with the ? key but not while typing", async () => {
    const wrapper = mountChat();
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "?" }));
    await flushPromises();
    expect(wrapper.find(".pnl").exists()).toBe(true);
    await wrapper.find("textarea").trigger("keydown", { key: "?" });
    expect(wrapper.find(".pnl").exists()).toBe(true);
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "?" }));
    await flushPromises();
    expect(wrapper.find(".pnl").exists()).toBe(false);
    wrapper.unmount();
  });

  it("explains to open a case when asked for a summary without one", async () => {
    const wrapper = mountChat();
    await openChat(wrapper);
    await wrapper.findAll(".chip").find((c) => c.text() === "Summarise this case").trigger("click");
    await flushPromises();
    expect(RestApiClient.assistantChat).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain(NO_CASE_REPLY);
    wrapper.unmount();
  });

  it("sends the folder as context and renders the briefing with grounded findings", async () => {
    RestApiClient.assistantChat.mockResolvedValue({
      reply: "The most serious result is **two** suspicious emails.",
      source: "summary",
      model: "qwen2.5:0.5b",
      details: DETAILS,
      suggestions: [],
    });
    const wrapper = mountChat({ folderId: "40" });
    await openChat(wrapper);
    await ask(wrapper, "Summarise this case");
    expect(RestApiClient.assistantChat).toHaveBeenCalledWith("Summarise this case", { folderId: "40" }, []);
    const text = wrapper.text();
    expect(text).toContain("AI briefing · local model, may be wrong");
    expect(wrapper.find(".msg-a p").html()).toContain("<b>two</b>");
    expect(text).toContain("Grounded findings");
    expect(wrapper.findAll(".finds li")).toHaveLength(4);
    expect(text).toContain("4 of 14 · from worker reports");
    expect(text).toContain("Overall: CRITICAL across 7 workflow");
    const more = wrapper.findAll("a.more").find((a) => a.text().startsWith("Show all 5 findings"));
    await more.trigger("click");
    expect(wrapper.findAll(".finds li")).toHaveLength(5);
    expect(wrapper.findAll(".finds .sev-tag").map((t) => t.text())).toEqual(["CRITICAL", "CRITICAL", "HIGH", "HIGH", "HIGH"]);
    wrapper.unmount();
  });

  it("labels a summary made without the model as from worker reports", async () => {
    RestApiClient.assistantChat.mockResolvedValue({ reply: DETAILS, source: "summary", model: null, details: null });
    const wrapper = mountChat({ folderId: "40" });
    await openChat(wrapper);
    await ask(wrapper, "Summarise this case");
    expect(wrapper.text()).toContain("Summary · from worker reports");
    expect(wrapper.text()).not.toContain("AI briefing");
    expect(wrapper.findAll(".finds li").length).toBeGreaterThan(0);
    wrapper.unmount();
  });

  it("marks FAQ answers and renders bold safely", async () => {
    RestApiClient.assistantChat.mockResolvedValue({
      reply: "A stamp reads **Flagged** at HIGH. <script>x</script>",
      source: "faq",
    });
    const wrapper = mountChat();
    await openChat(wrapper);
    await ask(wrapper, "What do the stamps mean?");
    expect(wrapper.text()).toContain("assistant · from the FAQ");
    const html = wrapper.findAll(".msg-a").at(-1).html();
    expect(html).toContain("<b>Flagged</b>");
    expect(html).not.toContain("<script>");
    wrapper.unmount();
  });

  it("sends at most the last 6 turns as history", async () => {
    RestApiClient.assistantChat.mockResolvedValue({ reply: "ok", source: "llm" });
    const wrapper = mountChat();
    await openChat(wrapper);
    for (const q of ["one", "two", "three", "four", "five"]) await ask(wrapper, q);
    const history = RestApiClient.assistantChat.mock.calls.at(-1)[2];
    expect(history).toHaveLength(6);
    expect(history[0]).toEqual({ role: "user", content: "two" });
    expect(history.at(-1)).toEqual({ role: "assistant", content: "ok" });
    wrapper.unmount();
  });

  it("shows errors inline and retries", async () => {
    RestApiClient.assistantChat.mockRejectedValueOnce({ response: { status: 502 } });
    const wrapper = mountChat();
    await openChat(wrapper);
    await ask(wrapper, "hello there friend");
    expect(wrapper.find(".msg-a.err").text()).toContain("HTTP 502");
    RestApiClient.assistantChat.mockResolvedValueOnce({ reply: "Hi!", source: "greeting", suggestions: ["Summarise this case"] });
    await wrapper.find(".msg-a.err .chip").trigger("click");
    await flushPromises();
    expect(wrapper.find(".msg-a.err").exists()).toBe(false);
    expect(wrapper.text()).toContain("Hi!");
    expect(wrapper.findAll(".msg-u")).toHaveLength(1);
    wrapper.unmount();
  });
});
