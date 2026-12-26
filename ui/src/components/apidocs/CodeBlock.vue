<!-- TetraTrace — b1tw1z:3 -->
<!--
  Shell snippet on a graphite panel with a copy button. The code is escaped
  first; only our own spans (comments, $VARIABLES, the command) are added.
-->
<template>
  <div class="tt-code" :class="{ secret }">
    <div class="bar">
      <span class="lang">{{ label }}</span>
      <button type="button" class="copy" :aria-label="`Copy ${label}`" @click="copy">
        <v-icon :icon="copied ? 'mdi-check' : 'mdi-content-copy'" size="15" />
        {{ copied ? "Copied" : "Copy" }}
      </button>
    </div>
    <!-- eslint-disable-next-line vue/no-v-html -- escaped by highlightShell -->
    <pre><code v-html="html"></code></pre>
  </div>
</template>

<script>
import { escapeHtml } from "@/components/public/richText";

// Escaped shell with comments, variables and the leading command marked.
export function highlightShell(code) {
  return String(code ?? "")
    .split("\n")
    .map((line) => {
      const found = line.match(/(^|\s)#(?![!{])/);
      const hash = found ? found.index + found[1].length : -1;
      const body = hash >= 0 ? line.slice(0, hash) : line;
      const comment = hash >= 0 ? line.slice(hash) : "";
      const marked = escapeHtml(body)
        .replace(/\$(\{[A-Za-z_][\w]*\}|[A-Za-z_]\w*)/g, '<span class="v">$$$1</span>')
        .replace(/^(\s*)(curl|export|jq|unzip|file)\b/, '$1<span class="k">$2</span>');
      return marked + (comment ? `<span class="c">${escapeHtml(comment)}</span>` : "");
    })
    .join("\n");
}

export default {
  name: "CodeBlock",
  props: {
    code: { type: String, required: true },
    label: { type: String, default: "bash" },
    // Holds a fresh API key: drawn with an evidence-yellow edge.
    secret: { type: Boolean, default: false },
  },
  data: () => ({ copied: false }),
  computed: {
    html() {
      return highlightShell(this.code);
    },
  },
  methods: {
    async copy() {
      try {
        await navigator.clipboard.writeText(this.code);
        this.copied = true;
        setTimeout(() => (this.copied = false), 1600);
      } catch {
        this.copied = false;
      }
    },
  },
};
</script>

<style scoped>
.tt-code {
  background: #111315;
  color: #ededeb;
  border: 1px solid #2a2c30;
  min-width: 0;
}
.tt-code.secret {
  box-shadow: inset 4px 0 0 #ffd400;
}
.bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 8px 6px 14px;
  border-bottom: 1px solid #2a2c30;
}
.lang {
  font: 600 11px var(--tt-font-mono);
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: #a3a3a0;
}
.copy {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: none;
  border: 1px solid #3a3c41;
  color: #ededeb;
  font: 500 12px var(--tt-font-mono);
  padding: 4px 10px;
  cursor: pointer;
}
.copy:hover {
  border-color: #ffd400;
  color: #ffd400;
}
pre {
  margin: 0;
  padding: 14px 16px 16px;
  overflow-x: auto;
  font: 13px/1.65 var(--tt-font-mono);
  tab-size: 2;
}
code {
  font: inherit;
  background: none;
  padding: 0;
  /* long commands wrap on screen; Copy still gives the exact text */
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
:deep(.c) {
  color: #8d8f94;
}
:deep(.v) {
  color: #ffd400;
}
:deep(.k) {
  color: #9fb3c8;
}
</style>
