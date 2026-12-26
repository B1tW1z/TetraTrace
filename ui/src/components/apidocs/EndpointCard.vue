<!-- TetraTrace — b1tw1z:3 -->
<!--
  One endpoint of the reference, as an accordion row: method, path and summary;
  open it for the description, parameters, request body, responses and curl.
  Everything from the server is text-interpolated or escaped before v-html.
-->
<template>
  <article :id="op.id" class="tt-ep" :class="{ open }">
    <button type="button" class="head" :aria-expanded="String(open)" :aria-controls="`${op.id}-body`" @click="$emit('toggle')">
      <MethodChip :method="op.method" />
      <!-- eslint-disable-next-line vue/no-v-html -- escaped by highlight -->
      <code class="path" v-html="pathHtml"></code>
      <!-- eslint-disable-next-line vue/no-v-html -- escaped by highlight -->
      <span class="sum" v-html="mark(op.summary)"></span>
      <span v-if="op.public" class="pub" title="No sign-in needed">public</span>
      <v-icon class="chev" icon="mdi-chevron-down" size="20" />
    </button>

    <div v-if="open" :id="`${op.id}-body`" class="body">
      <div class="info">
        <p v-for="(para, i) in descriptionParas" :key="i" class="desc">{{ para }}</p>
        <p v-if="!descriptionParas.length" class="desc muted">{{ op.summary }}.</p>

        <h4>Authentication</h4>
        <p v-if="op.public" class="small">None. Anyone can call it.</p>
        <p v-else class="small">
          <code>x-openrelik-access-token</code> header (or the browser session).
          {{ access }}
        </p>

        <template v-if="op.parameters.length">
          <h4>Parameters</h4>
          <table class="tt-table">
            <thead>
              <tr><th>Name</th><th>In</th><th>Type</th><th>Notes</th></tr>
            </thead>
            <tbody>
              <tr v-for="p in op.parameters" :key="`${p.in}:${p.name}`">
                <td><code>{{ p.name }}</code><span v-if="p.required" class="req" title="required">*</span></td>
                <td>{{ p.in }}</td>
                <td class="type">{{ p.type }}</td>
                <td>{{ p.description }}<span v-if="p.default !== undefined" class="dflt">default {{ p.default }}</span></td>
              </tr>
            </tbody>
          </table>
        </template>

        <template v-if="op.body">
          <h4>
            Request body
            <span class="ct">{{ op.body.contentType }}</span>
            <span v-if="op.body.schemaName" class="ct">{{ op.body.schemaName }}</span>
          </h4>
          <table v-if="op.body.fields.length" class="tt-table">
            <thead>
              <tr><th>Field</th><th>Type</th><th>Notes</th></tr>
            </thead>
            <tbody>
              <tr v-for="f in op.body.fields" :key="f.name">
                <td><code>{{ f.name }}</code><span v-if="f.required" class="req" title="required">*</span></td>
                <td class="type">{{ f.type }}</td>
                <td>{{ f.description }}<span v-if="f.default !== undefined" class="dflt">default {{ f.default }}</span></td>
              </tr>
            </tbody>
          </table>
          <p v-else class="small">Free-form JSON.</p>
        </template>

        <h4>Responses</h4>
        <ul class="resp">
          <li v-for="r in op.responses" :key="r.code">
            <span class="code" :class="codeClass(r.code)">{{ r.code }}</span>
            <span>{{ r.description }}</span>
            <code v-if="r.type" class="rtype">{{ r.type }}</code>
          </li>
          <li v-if="!op.public">
            <span class="code bad">401</span><span>Missing or expired access token</span>
          </li>
        </ul>
      </div>

      <div class="ex">
        <CodeBlock :code="curl" label="curl" />
        <p class="hint">
          Uses <code>$API</code> and <code>$TOKEN</code> from the <a href="#quick-start">quick start</a><template
            v-if="vars.length"
            >; set <code v-for="v in vars" :key="v" class="var">{{ v }}</code> first</template
          >.
        </p>
        <a class="anchor" :href="`#${op.id}`">#{{ op.id.replace(/^op-/, "") }}</a>
      </div>
    </div>
  </article>
</template>

<script>
import { highlight, escapeHtml } from "@/components/public/richText";
import { accessNote, curlFor, describe, shellVar } from "./openapi";
import CodeBlock from "./CodeBlock.vue";
import MethodChip from "./MethodChip.vue";

export default {
  name: "EndpointCard",
  components: { CodeBlock, MethodChip },
  props: {
    op: { type: Object, required: true },
    open: { type: Boolean, default: false },
    query: { type: String, default: "" },
  },
  emits: ["toggle"],
  computed: {
    curl() {
      return curlFor(this.op);
    },
    // Path with {params} picked out; escaped first.
    pathHtml() {
      return this.mark(this.op.path).replace(/\{([^}]*)\}/g, '<span class="pp">{$1}</span>');
    },
    descriptionParas() {
      return describe(this.op.description);
    },
    access() {
      return accessNote(this.op);
    },
    vars() {
      const names = this.op.parameters.filter((p) => p.in === "path" || (p.in === "query" && p.required)).map((p) => shellVar(p.name));
      return [...new Set(names)];
    },
  },
  methods: {
    mark(text) {
      return this.query ? highlight(text, this.query) : escapeHtml(text);
    },
    codeClass(code) {
      if (code.startsWith("2")) return "ok";
      if (code.startsWith("4") || code.startsWith("5")) return "bad";
      return "";
    },
  },
};
</script>

<style scoped>
.tt-ep {
  border-bottom: 1px solid var(--line);
  scroll-margin-top: 96px;
}
.head {
  display: flex;
  align-items: center;
  gap: 14px;
  width: 100%;
  padding: 12px 6px;
  background: none;
  border: 0;
  text-align: left;
  color: var(--ink);
  cursor: pointer;
  font: inherit;
}
.head:hover {
  background: var(--hover);
}
.path {
  font: 500 14px var(--tt-font-mono);
  background: none;
  padding: 0;
  word-break: break-all;
}
.path :deep(.pp) {
  color: var(--muted);
}
.sum {
  margin-left: auto;
  padding-left: 12px;
  color: var(--muted);
  font-size: 14px;
  text-align: right;
}
.pub {
  font: 600 10.5px var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  border: 1px solid var(--ok);
  color: var(--ok);
  padding: 2px 6px;
  flex: none;
}
.chev {
  flex: none;
  color: var(--muted);
  transition: transform 0.2s var(--ease);
}
.open .chev {
  transform: rotate(180deg);
}
.open .head {
  background: var(--hover);
}
:deep(mark) {
  background: var(--ev);
  color: var(--onev);
}
.body {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 28px;
  padding: 18px 6px 26px;
}
.desc {
  font-size: 15px;
  line-height: 1.6;
  max-width: 70ch;
}
.desc + .desc {
  margin-top: 8px;
}
.muted {
  color: var(--muted);
}
h4 {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font: 600 11.5px var(--tt-font-mono);
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--muted);
  margin: 22px 0 8px;
}
.ct {
  font: 500 11px var(--tt-font-mono);
  text-transform: none;
  letter-spacing: 0;
  border: 1px solid var(--line);
  padding: 1px 6px;
  color: var(--ink);
}
.small {
  font-size: 14px;
}
.small code,
.hint code {
  background: var(--sl);
  padding: 1px 5px;
  font-size: 12.5px;
}
.type {
  font: 12.5px var(--tt-font-mono);
  color: var(--muted);
}
.req {
  color: var(--err);
  font-weight: 700;
  margin-left: 2px;
}
.dflt {
  display: inline-block;
  font: 12px var(--tt-font-mono);
  color: var(--muted);
  margin-left: 6px;
}
.resp {
  list-style: none;
  padding: 0;
  margin: 0;
  border-top: 1px solid var(--line);
}
.resp li {
  display: flex;
  gap: 12px;
  align-items: baseline;
  flex-wrap: wrap;
  padding: 7px 0;
  border-bottom: 1px solid var(--line);
  font-size: 14px;
}
.resp .code {
  font: 600 12.5px var(--tt-font-mono);
  min-width: 34px;
}
.resp .code.ok {
  color: var(--ok);
}
.resp .code.bad {
  color: var(--err);
}
.rtype {
  margin-left: auto;
  font: 12px var(--tt-font-mono);
  color: var(--muted);
  background: none;
}
.ex {
  min-width: 0;
}
.hint {
  font-size: 13px;
  color: var(--muted);
  margin-top: 10px;
}
.hint .var + .var {
  margin-left: 4px;
}
.anchor {
  display: inline-block;
  margin-top: 8px;
  font: 12px var(--tt-font-mono);
  color: var(--muted);
}
@media (max-width: 1100px) {
  .body {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 700px) {
  .head {
    flex-wrap: wrap;
    gap: 8px 10px;
  }
  .sum {
    margin-left: 0;
    padding-left: 0;
    text-align: left;
    flex-basis: 100%;
  }
}
</style>
