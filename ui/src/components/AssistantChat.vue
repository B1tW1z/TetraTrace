<!-- TetraTrace — b1tw1z:3 -->
<!-- Case assistant ("Evidence tag"): a yellow launcher bottom-right that opens a compact
     chat. Greetings and FAQ answers need no model; case summaries are built from the
     worker reports and only rephrased by the local model. -->
<template>
  <div class="tt-assistant">
    <section
      v-if="open"
      ref="panel"
      class="pnl"
      role="dialog"
      aria-label="Case assistant"
      @keydown.esc.stop="close"
    >
      <header class="chat-h">
        <img src="/logo.svg" width="26" height="26" alt="" class="lg" />
        <div class="tt">
          <span class="t">Case assistant</span>
          <small>{{ folderId ? caseName || "This case" : "No case open" }}</small>
        </div>
        <span class="badge-off" :class="{ none: !model }" :title="model ? 'Runs locally through Ollama' : 'No model configured'">{{
          badge
        }}</span>
        <button class="ib" aria-label="Close assistant" @click="close">
          <v-icon size="20">mdi-close</v-icon>
        </button>
      </header>

      <div ref="body" class="chat-b" aria-live="polite">
        <!-- Intro (local, no request) -->
        <div v-if="!messages.length" class="msg-a">
          <span class="who">assistant</span>
          Hi! I'm the TetraTrace assistant. I can summarise the case you have open and answer questions about using
          TetraTrace.
          <div class="chips">
            <button v-for="s in suggestions" :key="s" class="chip" @click="send(s)">{{ s }}</button>
          </div>
        </div>

        <template v-for="(m, i) in messages" :key="i">
          <div v-if="m.role === 'user'" class="msg-u">{{ m.text }}</div>

          <div v-else-if="m.error" class="msg-a err">
            <span class="who">assistant · error</span>
            {{ m.text }}
            <div class="chips">
              <button class="chip" @click="retry(i)">Try again</button>
            </div>
          </div>

          <div v-else-if="m.source === 'summary' && m.digest" class="msg-a" :aria-busy="m.streaming ? 'true' : null">
            <div class="caveat" :class="{ plain: !m.model }">
              <v-icon size="15">{{ m.model ? "mdi-information-outline" : "mdi-file-document-check-outline" }}</v-icon>
              {{ m.model ? "AI briefing · local model, may be wrong" : "Summary · from worker reports" }}
            </div>
            <p v-if="!m.replyIsDigest">
              <span v-html="bold(m.text)"></span><span v-if="m.streaming" class="caret" aria-hidden="true"></span>
            </p>
            <template v-if="m.digest.findings.length">
              <span class="ghead">
                <span>Grounded findings</span>
                <span>{{ shownFindings(m, i).length }} of {{ m.digest.findings.length + m.digest.more }} · from worker reports</span>
              </span>
              <ul class="finds">
                <li v-for="(f, fi) in shownFindings(m, i)" :key="fi">
                  <severity-tag :level="f.level" />
                  <span class="f-sum">{{ f.summary || f.text }}</span>
                  <span class="src">{{ f.task }}<template v-if="f.workflow"> · {{ f.workflow }}</template></span>
                </li>
              </ul>
            </template>
            <p v-for="(n, ni) in m.digest.notes" :key="'n' + ni" class="note">{{ n }}</p>
            <div v-if="m.digest.overall" class="over">{{ m.digest.overall }}</div>
            <a
              v-if="m.digest.findings.length > FINDINGS_SHOWN && !expanded[i]"
              href="#"
              class="more"
              @click.prevent="expanded = { ...expanded, [i]: true }"
              >Show all {{ m.digest.findings.length }} findings<v-icon size="16">mdi-chevron-down</v-icon></a
            >
            <router-link
              v-if="m.digest.more && m.folderId"
              class="more"
              :to="{ name: 'caseTimeline', params: { folderId: String(m.folderId) } }"
              >{{ m.digest.more }} more at MEDIUM or above · open the timeline<v-icon size="16">mdi-arrow-right</v-icon></router-link
            >
          </div>

          <div v-else class="msg-a" :aria-busy="m.streaming ? 'true' : null">
            <span class="who">assistant<template v-if="m.source === 'faq'"> · from the FAQ</template
              ><template v-else-if="m.source === 'llm'"> · local model, may be wrong</template></span
            >
            <span v-html="bold(m.text)"></span><span v-if="m.streaming" class="caret" aria-hidden="true"></span>
            <div v-if="m.source === 'general' || m.source === 'case'" class="caveat under">
              <v-icon size="15">mdi-information-outline</v-icon>
              Local model · {{ m.source === "case" ? "using this case's findings" : "general knowledge" }}, may be wrong
            </div>
            <div v-if="m.suggestions && m.suggestions.length" class="chips">
              <button v-for="s in m.suggestions" :key="s" class="chip" @click="send(s)">{{ s }}</button>
            </div>
            <div v-if="m.source === 'faq'" class="faqsrc">
              Source <b>FAQ</b>
              <router-link :to="{ name: 'faq' }">all answers</router-link>
            </div>
          </div>
        </template>

        <div v-if="sending && !streaming" class="msg-a thinking">
          <v-progress-circular indeterminate size="14" width="2" color="evidence" />
          <span>{{ sendingLabel }}</span>
        </div>
      </div>

      <form class="chat-in" @submit.prevent="submit">
        <textarea
          ref="input"
          v-model="draft"
          rows="1"
          maxlength="2000"
          :placeholder="folderId ? 'Ask about this case…' : 'Ask about TetraTrace…'"
          aria-label="Message the case assistant"
          @keydown.enter.exact.prevent="submit"
        ></textarea>
        <button class="send" type="submit" aria-label="Send" :disabled="!draft.trim() || sending">
          <v-icon size="20">mdi-send-outline</v-icon>
        </button>
      </form>
      <div class="chat-f">Runs on this machine · nothing leaves it · b1tw1z:3</div>
    </section>

    <span v-if="hover && !open && !fileChatOpen" class="tip" aria-hidden="true">Ask the case assistant<kbd>?</kbd></span>
    <button
      v-show="open || !fileChatOpen"
      ref="launcher"
      class="launch"
      :class="{ open }"
      :aria-label="open ? 'Close assistant' : 'Open the case assistant (shortcut ?)'"
      :aria-expanded="open"
      @click="toggle"
      @mouseenter="hover = true"
      @mouseleave="hover = false"
      @focus="hover = true"
      @blur="hover = false"
    >
      <v-icon size="26">{{ open ? "mdi-close" : "mdi-message-text-outline" }}</v-icon>
    </button>
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import { useAppStore } from "@/stores/app";
import SeverityTag from "@/components/case/SeverityTag.vue";
import { activeModel, looksLikeDigest, modelLabel, parseDigest, renderBold } from "@/components/case/caseUtils";

export const SUGGESTIONS = [
  "Summarise this case",
  "How do I run a workflow?",
  "What do the stamps mean?",
  "Is my evidence sent anywhere?",
];
const HISTORY_TURNS = 6;
const SUMMARY_RE = /\b(summari[sz]e|summary|overview|brief(ing)?|what (was|did .*) find|findings)\b/i;

export const NO_CASE_REPLY =
  "Open a case first (any folder on the home page), then ask again: I summarise the case you have open, " +
  "including its subfolders and workflows.";

function isTyping(target) {
  if (!target) return false;
  const tag = (target.tagName || "").toLowerCase();
  return tag === "input" || tag === "textarea" || tag === "select" || target.isContentEditable;
}

export default {
  name: "AssistantChat",
  components: { SeverityTag },
  data() {
    return {
      open: false,
      hover: false,
      draft: "",
      sending: false,
      sendingLabel: "",
      messages: [],
      expanded: {},
      caseName: "",
      suggestions: SUGGESTIONS,
      FINDINGS_SHOWN: 4,
      appStore: useAppStore(),
      // The file view's own assistant panel is open (its message box sits where the launcher is).
      fileChatOpen: false,
    };
  },
  computed: {
    folderId() {
      return this.$route?.params?.folderId || null;
    },
    model() {
      return activeModel(this.appStore.systemConfig);
    },
    badge() {
      return this.model ? `${modelLabel(this.model)} · offline` : "no model · FAQ only";
    },
    streaming() {
      return this.messages.some((m) => m.streaming);
    },
  },
  watch: {
    folderId: {
      handler() {
        if (this.open) this.loadCaseName();
      },
    },
  },
  mounted() {
    window.addEventListener("keydown", this.onKey);
    this.$eventBus?.on("file-chat", this.onFileChat);
  },
  beforeUnmount() {
    window.removeEventListener("keydown", this.onKey);
    this.$eventBus?.off("file-chat", this.onFileChat);
  },
  methods: {
    bold: renderBold,
    onFileChat(state) {
      this.fileChatOpen = !!(state && state.open);
    },
    onKey(event) {
      if (event.key === "?" && !event.ctrlKey && !event.metaKey && !event.altKey && !isTyping(event.target)) {
        event.preventDefault();
        this.toggle();
      } else if (event.key === "Escape" && this.open && !isTyping(event.target)) {
        this.close();
      }
    },
    toggle() {
      this.open ? this.close() : this.show();
    },
    show() {
      this.open = true;
      this.hover = false;
      this.loadCaseName();
      this.$nextTick(() => this.$refs.input?.focus());
    },
    close() {
      const hadFocus = this.$el?.contains?.(document.activeElement);
      this.open = false;
      // Keyboard users land back on the launcher instead of the page body.
      if (hadFocus || document.activeElement === document.body) this.$nextTick(() => this.$refs.launcher?.focus());
    },
    loadCaseName() {
      const id = this.folderId;
      this.caseName = "";
      if (!id) return;
      RestApiClient.getFolder(id)
        .then((folder) => {
          if (this.folderId === id) this.caseName = folder?.display_name || "";
        })
        .catch(() => {});
    },
    submit() {
      const text = this.draft.trim();
      if (!text || this.sending) return;
      this.draft = "";
      this.send(text);
    },
    history() {
      // The last turns the server can use, without local notes or errors.
      return this.messages
        .filter((m) => !m.local && !m.error && m.text)
        .slice(-HISTORY_TURNS)
        .map((m) => ({ role: m.role, content: String(m.text).slice(0, 2000) }));
    },
    async send(text) {
      if (this.sending) return;
      const history = this.history();
      this.messages.push({ role: "user", text });
      this.scrollDown();
      const folderId = this.folderId;
      if (!folderId && SUMMARY_RE.test(text)) {
        this.messages.push({ role: "assistant", text: NO_CASE_REPLY, source: "local", local: true });
        this.scrollDown();
        return;
      }
      this.sending = true;
      this.sendingLabel = folderId && SUMMARY_RE.test(text) ? "Reading the case reports…" : "Thinking…";
      const context = folderId ? { folderId } : {};
      try {
        const streamed = await this.streamReply(text, context, history, folderId);
        if (streamed) {
          // The final event decides the reply: if the guards rejected the streamed text,
          // it is the digest or the fallback, and it replaces what was streamed.
          const msg = this.toMessage(streamed.final, folderId);
          const at = streamed.live ? this.messages.indexOf(streamed.live) : -1;
          if (at >= 0) this.messages.splice(at, 1, msg);
          else this.messages.push(msg);
        } else {
          const res = await RestApiClient.assistantChat(text, context, history);
          this.messages.push(this.toMessage(res, folderId));
        }
      } catch (err) {
        const status = err?.response?.status;
        const detail = err?.response?.data?.detail;
        this.messages.push({
          role: "assistant",
          error: true,
          retryText: text,
          text:
            status === 403
              ? "You don't have access to this case."
              : `The assistant did not answer${status ? ` (HTTP ${status})` : ""}${typeof detail === "string" ? `: ${detail}` : "."}`,
        });
      } finally {
        this.sending = false;
        this.scrollDown();
      }
    },
    // Streams the reply, showing words as they arrive. Returns { final, live } or null when
    // streaming is not available or failed (the caller then asks the non-streaming endpoint).
    async streamReply(text, context, history, folderId) {
      if (typeof RestApiClient.assistantChatStream !== "function") return null;
      let live = null;
      const start = (event) => {
        const msg = {
          role: "assistant",
          text: "",
          streaming: true,
          source: event.source || "llm",
          model: event.model || null,
          suggestions: [],
          folderId,
        };
        if (msg.source === "summary" && event.details) {
          msg.digest = parseDigest(event.details);
          msg.replyIsDigest = false;
        }
        this.messages.push(msg);
        live = this.messages[this.messages.length - 1];
        this.scrollDown();
      };
      try {
        const final = await RestApiClient.assistantChatStream(text, context, history, (event) => {
          if (event.type === "details") {
            if (!live) start(event);
          } else if (event.type === "token" && event.text) {
            if (!live) start({ source: "llm" });
            live.text += event.text;
            this.scrollDown();
          }
        });
        if (live) live.streaming = false;
        return { final, live };
      } catch (err) {
        if (live) this.messages.splice(this.messages.indexOf(live), 1);
        if (err?.response?.status === 403) throw err; // no access: the same answer without streaming
        return null;
      }
    },
    toMessage(res, folderId) {
      const reply = res?.reply || "";
      const msg = {
        role: "assistant",
        text: reply,
        source: res?.source || "fallback",
        model: res?.model || null,
        suggestions: res?.suggestions || [],
        folderId,
      };
      if (msg.source === "summary") {
        const replyIsDigest = !res?.details && looksLikeDigest(reply);
        const digest = parseDigest(res?.details || (replyIsDigest ? reply : ""));
        if (digest.findings.length || digest.overall || digest.notes.length) {
          msg.digest = digest;
          msg.replyIsDigest = replyIsDigest;
        }
      }
      return msg;
    },
    retry(index) {
      const failed = this.messages[index];
      if (!failed?.retryText) return;
      // Drop the error and the user turn before it, then ask again.
      this.messages.splice(Math.max(index - 1, 0), 2);
      this.send(failed.retryText);
    },
    shownFindings(m, i) {
      return this.expanded[i] ? m.digest.findings : m.digest.findings.slice(0, this.FINDINGS_SHOWN);
    },
    scrollDown() {
      this.$nextTick(() => {
        const body = this.$refs.body;
        if (!body) return;
        // Show a long answer from its start (the briefing label), a short one at the bottom.
        const last = body.querySelector(".msg-a:last-of-type");
        const top = last ? last.offsetTop - 12 : body.scrollHeight;
        body.scrollTop = last && last.offsetHeight > body.clientHeight - 24 ? top : body.scrollHeight;
      });
    },
  },
};
</script>

<style scoped>
.launch {
  position: fixed;
  right: 24px;
  bottom: 24px;
  z-index: 1600;
  width: 56px;
  height: 56px;
  display: grid;
  place-items: center;
  background: rgb(var(--v-theme-evidence));
  color: rgb(var(--v-theme-on-evidence));
  border: 0;
  border-radius: 0;
  cursor: pointer;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
  transition: transform 0.2s cubic-bezier(0.2, 0.8, 0.2, 1);
}
.launch:hover {
  transform: translateY(-2px);
}
.launch:focus-visible {
  outline: 2px solid rgb(var(--v-theme-on-background));
  outline-offset: 3px;
}
.launch.open {
  background: rgb(var(--v-theme-surface-light));
  color: rgb(var(--v-theme-on-surface));
  border: 1px solid rgb(var(--v-theme-custom-border-color));
}
.tip {
  position: fixed;
  right: 88px;
  bottom: 40px;
  z-index: 1600;
  padding: 6px 10px;
  background: rgb(var(--v-theme-surface-variant));
  color: rgb(var(--v-theme-on-surface-variant));
  font-size: 13px;
  white-space: nowrap;
  pointer-events: none;
}
.tip kbd {
  font: 500 11px var(--tt-font-mono);
  border: 1px solid currentColor;
  padding: 0 4px;
  margin-left: 6px;
  opacity: 0.8;
}
.pnl {
  position: fixed;
  right: 24px;
  bottom: 92px;
  z-index: 1600;
  width: 420px;
  max-width: calc(100vw - 32px);
  height: min(780px, calc(100vh - 168px));
  display: flex;
  flex-direction: column;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.4);
  font-size: 14px;
  line-height: 1.5;
}
.chat-h {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 8px 12px 16px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  background: rgb(var(--v-theme-surface-light));
}
.lg {
  display: block;
  flex: none;
}
.tt {
  flex: 1;
  min-width: 0;
}
.t {
  display: block;
  font-weight: 600;
  font-size: 15px;
  line-height: 1.2;
}
.tt small {
  display: block;
  font: 11px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.badge-off {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 7px;
  font: 500 11px/1 var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  background: rgb(var(--v-theme-background));
  white-space: nowrap;
}
.badge-off::before {
  content: "";
  width: 7px;
  height: 7px;
  background: rgb(var(--v-theme-success));
}
.badge-off.none::before {
  background: transparent;
  border: 1.5px solid rgb(var(--v-theme-muted));
}
.ib {
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  cursor: pointer;
}
.ib:hover {
  background: rgb(var(--v-theme-custom-hover-color));
}
.chat-b {
  flex: 1;
  position: relative;
  overflow-y: auto;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.msg-u {
  align-self: flex-end;
  max-width: 80%;
  padding: 8px 12px;
  background: rgb(var(--v-theme-surface-light));
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.msg-a {
  padding-left: 12px;
  border-left: 2px solid rgb(var(--v-theme-evidence));
  overflow-wrap: anywhere;
}
.msg-a.err {
  border-left-color: rgb(var(--v-theme-error));
  color: rgb(var(--v-theme-error));
}
.msg-a :deep(b) {
  font-weight: 600;
}
.who {
  display: block;
  margin-bottom: 4px;
  font: 500 11px var(--tt-font-mono);
  letter-spacing: 0.04em;
  color: rgb(var(--v-theme-muted));
}
.thinking {
  display: flex;
  align-items: center;
  gap: 10px;
  color: rgb(var(--v-theme-muted));
  font-size: 13px;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}
.chip {
  display: inline-flex;
  align-items: center;
  min-height: 30px;
  padding: 0 12px;
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  border-radius: 2px;
  font-size: 13px;
  color: rgb(var(--v-theme-on-surface));
  cursor: pointer;
  white-space: nowrap;
}
.chip:hover {
  background: rgb(var(--v-theme-custom-hover-color));
  border-color: rgb(var(--v-theme-on-surface));
}
.chip:focus-visible,
.ib:focus-visible,
.send:focus-visible {
  outline: 2px solid rgb(var(--v-theme-evidence));
  outline-offset: 2px;
}
.caveat {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 6px;
  font: 500 11px/1.3 var(--tt-font-mono);
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: rgb(var(--v-theme-warning));
}
.caveat.plain {
  color: rgb(var(--v-theme-muted));
}
.caveat.under {
  margin: 8px 0 0;
}
.ghead {
  display: flex;
  justify-content: space-between;
  margin-top: 12px;
  font: 600 11px var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: rgb(var(--v-theme-muted));
}
.finds {
  list-style: none;
  margin: 10px 0 0;
  padding: 0;
  border-top: 1px solid rgb(var(--v-theme-custom-border-color));
}
.finds li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 4px 10px;
  padding: 9px 0;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  align-items: start;
}
.finds .src {
  grid-column: 2;
  font: 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.note {
  margin-top: 8px;
  color: rgb(var(--v-theme-muted));
}
.over {
  margin-top: 10px;
  font: 12.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.more {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
  margin-right: 12px;
  font-size: 13px;
  color: rgb(var(--v-theme-on-surface));
  text-decoration: none;
  border-bottom: 1px solid rgb(var(--v-theme-evidence));
}
.faqsrc {
  display: flex;
  gap: 6px;
  align-items: center;
  margin-top: 8px;
  font: 500 11px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.faqsrc b {
  font-weight: 600;
  color: rgb(var(--v-theme-on-surface));
  background: rgb(var(--v-theme-surface-light));
  padding: 2px 6px;
  border: 1px solid rgb(var(--v-theme-custom-border-color));
}
.faqsrc a {
  color: inherit;
}
.chat-in {
  display: flex;
  gap: 8px;
  padding: 12px;
  border-top: 1px solid rgb(var(--v-theme-custom-border-color));
  align-items: flex-end;
}
.chat-in textarea {
  flex: 1;
  min-height: 44px;
  max-height: 120px;
  padding: 11px 12px;
  resize: none;
  border: 1px solid rgb(var(--v-theme-muted));
  background: rgb(var(--v-theme-background));
  color: rgb(var(--v-theme-on-background));
  font: inherit;
  outline: none;
}
.chat-in textarea:focus {
  border-color: rgb(var(--v-theme-on-surface));
  box-shadow: 0 0 0 2px rgba(var(--v-theme-evidence), 0.9);
}
.send {
  width: 44px;
  height: 44px;
  flex: none;
  display: grid;
  place-items: center;
  background: rgb(var(--v-theme-evidence));
  color: rgb(var(--v-theme-on-evidence));
  cursor: pointer;
}
.send:disabled {
  opacity: 0.5;
  cursor: default;
}
.chat-f {
  padding: 0 12px 10px;
  font: 11px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
@media (prefers-reduced-motion: reduce) {
  .launch {
    transition: none;
  }
}
.caret {
  display: inline-block;
  width: 0.55em;
  height: 1.05em;
  margin-left: 2px;
  vertical-align: text-bottom;
  background: rgb(var(--v-theme-evidence));
  animation: tt-caret 1s steps(1) infinite;
}
@keyframes tt-caret {
  50% {
    opacity: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .caret {
    animation: none;
  }
}
</style>
