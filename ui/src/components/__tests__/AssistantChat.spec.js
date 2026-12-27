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
    assistantChatStream: vi.fn(),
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
    // Streaming unavailable by default: these tests cover the non-streaming fallback.
    RestApiClient.assistantChatStream.mockReset();
    RestApiClient.assistantChatStream.mockRejectedValue(new Error("no stream"));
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

  it("gives keyboard focus back to the launcher when it closes (TetraTrace — b1tw1z:3)", async () => {
    const wrapper = mountChat({ folderId: "55" });
    await openChat(wrapper);
    expect(document.activeElement).toBe(wrapper.find("textarea").element);
    await wrapper.find("textarea").trigger("keydown", { key: "Escape" });
    await flushPromises();
    expect(document.activeElement).toBe(wrapper.find("button.launch").element);
    wrapper.unmount();
  });

  describe("streaming", () => {
    // The stream mock sends the given events, then waits until finish(final) is called.
    function streamWith(events) {
      const control = {};
      RestApiClient.assistantChatStream.mockImplementation((text, context, history, onEvent) => {
        events.forEach((e) => onEvent(e));
        control.onEvent = onEvent;
        return new Promise((resolve, reject) => {
          control.finish = (final) => {
            onEvent(final);
            resolve(final);
          };
          control.fail = reject;
        });
      });
      return control;
    }

    it("shows tokens as they arrive with a caret, then the final reply", async () => {
      const control = streamWith([
        { type: "details", source: "summary", model: "qwen2.5:0.5b", details: DETAILS },
        { type: "token", text: "The most serious " },
      ]);
      const wrapper = mountChat({ folderId: "40" });
      await openChat(wrapper);
      await ask(wrapper, "Summarise this case");
      expect(RestApiClient.assistantChatStream.mock.calls[0].slice(0, 3)).toEqual(["Summarise this case", { folderId: "40" }, []]);
      expect(wrapper.find(".caret").exists()).toBe(true);
      expect(wrapper.find(".thinking").exists()).toBe(false);
      expect(wrapper.text()).toContain("AI briefing · local model, may be wrong");
      expect(wrapper.text()).toContain("Grounded findings"); // the digest shows while the model writes
      expect(wrapper.find(".msg-a p").text()).toBe("The most serious");

      control.onEvent({ type: "token", text: "result is **two** emails." });
      await flushPromises();
      expect(wrapper.find(".msg-a p").text()).toBe("The most serious result is two emails.");

      control.finish({
        type: "final",
        reply: "The most serious result is **two** emails.",
        source: "summary",
        model: "qwen2.5:0.5b",
        details: DETAILS,
        suggestions: [],
      });
      await flushPromises();
      expect(wrapper.find(".caret").exists()).toBe(false);
      expect(wrapper.find(".msg-a p").html()).toContain("<b>two</b>");
      expect(wrapper.findAll(".msg-a")).toHaveLength(1);
      expect(RestApiClient.assistantChat).not.toHaveBeenCalled();
      wrapper.unmount();
    });

    it("swaps the streamed text for the final reply when the guards reject it", async () => {
      const control = streamWith([
        { type: "details", source: "summary", model: "qwen2.5:0.5b", details: DETAILS },
        { type: "token", text: "There were 99 critical breaches." },
      ]);
      const wrapper = mountChat({ folderId: "40" });
      await openChat(wrapper);
      await ask(wrapper, "Summarise this case");
      expect(wrapper.text()).toContain("99 critical breaches");
      control.finish({ type: "final", reply: DETAILS, source: "summary", model: null, details: null, suggestions: [] });
      await flushPromises();
      const text = wrapper.text();
      expect(text).not.toContain("99 critical breaches");
      expect(text).toContain("Summary · from worker reports");
      expect(text).not.toContain("AI briefing");
      expect(wrapper.find(".caret").exists()).toBe(false);
      expect(wrapper.findAll(".msg-a")).toHaveLength(1);
      wrapper.unmount();
    });

    it("turns a streamed refusal into the fallback with suggestions", async () => {
      const control = streamWith([
        { type: "details", source: "llm", model: "qwen2.5:0.5b", details: null },
        { type: "token", text: "I don't know that one." },
      ]);
      const wrapper = mountChat();
      await openChat(wrapper);
      await ask(wrapper, "can the canvas export bpmn");
      expect(wrapper.text()).toContain("assistant · local model, may be wrong");
      expect(wrapper.text()).toContain("I don't know that one.");
      control.finish({
        type: "final",
        reply: "I can answer questions about using TetraTrace. Try one of these:",
        source: "fallback",
        suggestions: ["Summarise this case"],
      });
      await flushPromises();
      expect(wrapper.text()).not.toContain("I don't know that one.");
      expect(wrapper.text()).toContain("Try one of these:");
      expect(wrapper.findAll(".msg-a").at(-1).findAll(".chip")).toHaveLength(1);
      wrapper.unmount();
    });

    it("answers a single final event (greeting) without a caret", async () => {
      RestApiClient.assistantChatStream.mockImplementation(async (text, context, history, onEvent) => {
        const final = { type: "final", reply: "Hi there!", source: "greeting", suggestions: [] };
        onEvent(final);
        return final;
      });
      const wrapper = mountChat();
      await openChat(wrapper);
      await ask(wrapper, "hi");
      expect(wrapper.text()).toContain("Hi there!");
      expect(wrapper.find(".caret").exists()).toBe(false);
      expect(RestApiClient.assistantChat).not.toHaveBeenCalled();
      wrapper.unmount();
    });

    it("falls back to the non-streaming call when the stream breaks mid-reply", async () => {
      const control = streamWith([{ type: "token", text: "Half an ans" }]);
      RestApiClient.assistantChat.mockResolvedValue({ reply: "The whole answer.", source: "llm" });
      const wrapper = mountChat();
      await openChat(wrapper);
      await ask(wrapper, "how does hashing work");
      expect(wrapper.text()).toContain("Half an ans");
      control.fail(new Error("network"));
      await flushPromises();
      expect(RestApiClient.assistantChat).toHaveBeenCalledWith("how does hashing work", {}, []);
      expect(wrapper.text()).not.toContain("Half an ans");
      expect(wrapper.text()).toContain("The whole answer.");
      expect(wrapper.findAll(".msg-a")).toHaveLength(1);
      wrapper.unmount();
    });

    it("does not retry without streaming when access is denied", async () => {
      RestApiClient.assistantChatStream.mockRejectedValue({ response: { status: 403 } });
      const wrapper = mountChat({ folderId: "41" });
      await openChat(wrapper);
      await ask(wrapper, "Summarise this case");
      expect(RestApiClient.assistantChat).not.toHaveBeenCalled();
      expect(wrapper.find(".msg-a.err").text()).toContain("You don't have access to this case.");
      wrapper.unmount();
    });
    it("labels general and case answers from the local model, also while streaming", async () => {
      const control = streamWith([
        { type: "details", source: "general", model: "qwen2.5:0.5b", details: null },
        { type: "token", text: "Kerberoasting cracks service tickets." },
      ]);
      const wrapper = mountChat();
      await openChat(wrapper);
      await ask(wrapper, "what is kerberoasting");
      expect(wrapper.find(".caveat.under").text()).toContain("Local model · general knowledge, may be wrong");
      control.finish({ type: "final", reply: "Kerberoasting cracks service tickets offline.", source: "general", model: "qwen2.5:0.5b" });
      await flushPromises();
      expect(wrapper.find(".caveat.under").text()).toContain("general knowledge");
      wrapper.unmount();

      RestApiClient.assistantChatStream.mockRejectedValue(new Error("no stream"));
      RestApiClient.assistantChat.mockResolvedValue({ reply: "WS01 and WS02 appear in the logs.", source: "case", model: "m" });
      const caseChat = mountChat({ folderId: "55" });
      await openChat(caseChat);
      await ask(caseChat, "which hosts are involved?");
      expect(caseChat.find(".caveat.under").text()).toContain("Local model · using this case's findings, may be wrong");
      caseChat.unmount();
    });
  });
});
