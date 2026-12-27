<!-- TetraTrace — b1tw1z:3 -->
<!--
  Public terms of use, in the same search-first accordion layout as the FAQ:
  search the text, narrow by topic, open numbered sections in place.
  Draft wording for review, not legal advice.
-->
<template>
  <div class="tt-public tt-help">
    <PublicHeader :signed-in="signedIn" />

    <main id="main" tabindex="-1">
      <div class="band">
        <span class="tt-ftag">Legal</span>
        <h1>Terms of use</h1>
        <div class="meta"><b>Draft for review, not legal advice</b> · {{ sections.length }} sections</div>
        <PublicSearch v-model="query" label="Search the terms" placeholder="Search the terms, e.g. evidence" />
        <div class="res" role="status">{{ resultText }}</div>
        <div class="cats" role="group" aria-label="Filter by topic">
          <button type="button" class="tt-chip" :aria-pressed="String(topic === '')" @click="topic = ''">
            All <span class="n">{{ matched.length }}</span>
          </button>
          <button
            v-for="name in topics"
            :key="name"
            type="button"
            class="tt-chip"
            :aria-pressed="String(topic === name)"
            @click="topic = topic === name ? '' : name"
          >
            {{ name }} <span class="n">{{ countFor(name) }}</span>
          </button>
        </div>
      </div>

      <div class="body">
        <div>
          <div class="acc-tools">
            <button type="button" @click="setAll(true)">Expand all</button>
            <button type="button" @click="setAll(false)">Collapse all</button>
          </div>
          <div v-if="!visible.length" class="empty">
            <p>No section mentions “{{ q }}”{{ topic ? ` in ${topic}` : "" }}.</p>
            <v-btn variant="outlined" class="tt-outline mt-4" @click="resetFilters">Show all sections</v-btn>
          </div>
          <div v-else class="tt-acc">
            <div v-for="section in visible" :id="section.id" :key="section.id" class="it">
              <button
                type="button"
                class="q"
                :aria-expanded="String(isOpen(section))"
                :aria-controls="`${section.id}-a`"
                @click="toggle(section)"
              >
                <span class="num">{{ section.n }}</span>
                <!-- eslint-disable-next-line vue/no-v-html -- escaped by renderInline -->
                <span class="qt" v-html="render(section.title)"></span>
                <span class="tg">{{ section.topic }}</span>
                <v-icon class="chev" icon="mdi-chevron-down" size="22" />
              </button>
              <div v-show="isOpen(section)" :id="`${section.id}-a`" class="a">
                <template v-for="(block, i) in section.blocks" :key="i">
                  <!-- eslint-disable vue/no-v-html -- escaped by renderInline -->
                  <p v-if="block.p" v-html="render(block.p)"></p>
                  <div v-else-if="block.note" class="note" v-html="render(block.note)"></div>
                  <dl v-else-if="block.roles" class="roles">
                    <template v-for="row in block.roles" :key="row[0]">
                      <dt v-html="render(row[0])"></dt>
                      <dd v-html="render(row[1])"></dd>
                    </template>
                  </dl>
                  <!-- eslint-enable vue/no-v-html -->
                </template>
                <div class="af">
                  <button type="button" @click="copyLink(section)">
                    {{ copied === section.id ? "Link copied" : "Copy link" }}
                  </button>
                  <a class="anchor" :href="`#${section.id}`">#{{ section.id }}</a>
                </div>
              </div>
            </div>
          </div>
        </div>

        <aside>
          <div class="box yellow">
            <h2>In short</h2>
            <ul class="short">
              <li>TetraTrace is free, open-source software (WTFPL; OpenRelik parts Apache-2.0).</li>
              <li>Your organisation runs it. Your evidence stays on that machine.</li>
              <li>Only handle evidence you are authorised to handle.</li>
              <li>Stamps and AI briefings are leads to confirm, not conclusions.</li>
            </ul>
          </div>
          <div class="box">
            <h2>Questions?</h2>
            <p>How accounts, roles, the audit log and the assistant work day to day is in the FAQ.</p>
            <v-btn variant="outlined" class="tt-outline" height="44" prepend-icon="mdi-help-circle-outline" :to="{ name: 'faq' }"
              >Read the FAQ</v-btn
            >
          </div>
          <div class="box">
            <h2>Keep a copy</h2>
            <p>Printing includes every section, open or not.</p>
            <v-btn variant="outlined" class="tt-outline" height="44" prepend-icon="mdi-printer-outline" @click="print"
              >Print</v-btn
            >
          </div>
        </aside>
      </div>
    </main>

    <PublicFooter />
  </div>
</template>

<script>
import "@/components/public/public.scss";
import { checkSignedIn } from "@/components/public/signedIn";
import PublicHeader from "@/components/public/PublicHeader.vue";
import PublicFooter from "@/components/public/PublicFooter.vue";
import PublicSearch from "@/components/public/PublicSearch.vue";
import { matches, renderInline } from "@/components/public/richText";

export const SECTIONS = [
  {
    n: "01",
    id: "who",
    topic: "Licences",
    title: "Who these terms cover",
    blocks: [
      {
        p: "These terms apply to anyone who signs in to a TetraTrace instance. The instance is run by your organisation, not by the TetraTrace project; your admin decides who gets access and what they can do.",
      },
    ],
  },
  {
    n: "02",
    id: "licences",
    topic: "Licences",
    title: "The software and its licences",
    blocks: [
      {
        p: "TetraTrace is open source under the **WTFPL**. Parts that come from OpenRelik remain under the **Apache License 2.0**, and each bundled tool, such as The Sleuth Kit, Volatility 3, Suricata, ClamAV, YARA and ExifTool, keeps its own licence. The source is at `github.com/B1tW1z/TetraTrace`.",
      },
    ],
  },
  {
    n: "03",
    id: "evidence",
    topic: "Evidence",
    title: "Your evidence",
    blocks: [
      {
        p: "Evidence you upload is stored and analysed on the machine that runs this instance. It is not sent to the TetraTrace project or to any cloud service.",
      },
      {
        p: "You must have the right to handle any evidence you upload, and you remain responsible for following your organisation's rules on evidence handling, retention and disclosure.",
      },
      {
        note: "Optional outbound lookups exist: ClamAV and Suricata signature updates, and the CIRCL hash lookup in the IOC worker. Your admin decides whether they are enabled.",
      },
    ],
  },
  {
    n: "04",
    id: "accounts",
    topic: "Accounts",
    title: "Accounts, roles and approval",
    blocks: [
      {
        p: "New accounts are requested on the sign-in page and approved by an admin, who also sets the role. Do not share your account.",
      },
      {
        roles: [
          ["admin", "Approves accounts, changes roles, resets passwords"],
          ["lead", "Analyst rights, plus reading the audit log"],
          ["analyst", "Uploads evidence and runs workflows"],
          ["auditor", "Read-only, plus reading the audit log"],
          ["viewer", "Read-only; the default for new accounts"],
        ],
      },
    ],
  },
  {
    n: "05",
    id: "audit-log",
    topic: "Accounts",
    title: "The audit log",
    blocks: [
      {
        p: "The audit log records sign-ins (including failed ones), registrations, every change made through the API and every evidence download, with the user, time and IP address. Admins, leads and auditors can read it.",
      },
    ],
  },
  {
    n: "06",
    id: "assistant",
    topic: "Assistant",
    title: "The assistant",
    blocks: [
      {
        p: "The assistant runs a small local model (Qwen2.5 3B through Ollama, on the same machine). Its briefings can be wrong. The findings it lists are copied from worker reports, but confirm them in the reports before you rely on them.",
      },
    ],
  },
  {
    n: "07",
    id: "findings",
    topic: "Evidence",
    title: "Findings are leads",
    blocks: [
      {
        p: "Verdict stamps (**Complete**, **Flagged**, **No output**, **Failed**), priorities and assistant briefings are produced automatically by the workers' tools and rules. They show you what to check first; they are not conclusions.",
      },
      {
        p: "Confirm a finding in the underlying report and output files before you act on it or repeat it in a report of your own.",
      },
    ],
  },
  {
    n: "08",
    id: "no-warranty",
    topic: "Liability",
    title: "No warranty",
    blocks: [
      {
        p: "TetraTrace is provided as is, without warranty of any kind. The TetraTrace project and its contributors are not liable for any loss or damage that comes from using it.",
      },
      {
        p: "Keep verified copies of original evidence outside TetraTrace, and check the hashes on every report against them.",
      },
    ],
  },
  {
    n: "09",
    id: "changes",
    topic: "Liability",
    title: "Changes to these terms",
    blocks: [
      {
        p: "These terms may change as TetraTrace changes. The version that applies is the one on this page; the history of every change is kept in the source repository.",
      },
    ],
  },
];

function sectionText(section) {
  return section.blocks
    .map((block) => block.p || block.note || (block.roles || []).flat().join(" "))
    .join(" ");
}

export default {
  name: "Terms",
  components: { PublicHeader, PublicFooter, PublicSearch },
  data: () => ({
    signedIn: false,
    sections: SECTIONS,
    query: "",
    topic: "",
    toggled: {},
    copied: "",
  }),
  computed: {
    q() {
      return this.query.trim();
    },
    topics() {
      return [...new Set(this.sections.map((section) => section.topic))];
    },
    matched() {
      return this.sections.filter(
        (section) => matches(section.title, this.q) || matches(sectionText(section), this.q)
      );
    },
    visible() {
      return this.matched.filter((section) => !this.topic || section.topic === this.topic);
    },
    resultText() {
      if (this.q) return `${this.matched.length} of ${this.sections.length} sections mention “${this.q}”`;
      return `${this.sections.length} sections · open one to read it`;
    },
  },
  watch: {
    query() {
      this.toggled = {};
    },
  },
  mounted() {
    checkSignedIn().then((yes) => (this.signedIn = yes));
    document.title = "TetraTrace · Terms of use";
    const id = (this.$route?.hash || "").replace("#", "");
    if (id && this.sections.some((section) => section.id === id)) {
      this.toggled = { [id]: true };
      this.$nextTick(() => document.getElementById(id)?.scrollIntoView({ block: "start" }));
    }
  },
  methods: {
    countFor(topic) {
      return this.matched.filter((section) => section.topic === topic).length;
    },
    render(text) {
      return renderInline(text, this.q);
    },
    // While searching, sections whose text mentions the term open by themselves.
    isOpen(section) {
      if (section.id in this.toggled) return this.toggled[section.id];
      return !!this.q && matches(sectionText(section), this.q);
    },
    toggle(section) {
      this.toggled = { ...this.toggled, [section.id]: !this.isOpen(section) };
    },
    setAll(open) {
      this.toggled = Object.fromEntries(this.sections.map((section) => [section.id, open]));
    },
    resetFilters() {
      this.query = "";
      this.topic = "";
    },
    print() {
      window.print();
    },
    async copyLink(section) {
      try {
        await navigator.clipboard.writeText(`${window.location.origin}/terms#${section.id}`);
        this.copied = section.id;
        setTimeout(() => (this.copied = ""), 1600);
      } catch {
        window.location.hash = section.id;
      }
    },
  },
};
</script>

<style scoped>
.acc-tools {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-bottom: 12px;
}
.acc-tools button {
  background: none;
  border: 1px solid var(--line);
  padding: 4px 10px;
  font: inherit;
  font-size: 13px;
  color: var(--ink);
  cursor: pointer;
}
.acc-tools button:hover {
  background: var(--hover);
}
.note {
  border-left: 4px solid var(--ev);
  background: var(--hover);
  padding: 12px 16px;
  font-size: 15.5px;
  margin: 14px 0 4px;
}
.roles {
  display: grid;
  grid-template-columns: 110px 1fr;
  border-top: 1px solid var(--line);
  margin-top: 14px;
  font-size: 15.5px;
}
.roles dt,
.roles dd {
  margin: 0;
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
}
.roles dt {
  font: 500 14px var(--tt-font-mono);
}
.short {
  list-style: disc !important;
  padding-left: 18px !important;
  margin-top: 8px !important;
}
.short li {
  display: list-item !important;
  border: 0 !important;
  padding: 4px 0 !important;
  font-size: 14.5px !important;
}
@media print {
  .band :deep(.tt-search),
  .cats,
  .res,
  .acc-tools,
  aside .box:not(.yellow) {
    display: none !important;
  }
}
</style>
