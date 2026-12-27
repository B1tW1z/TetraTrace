<!-- TetraTrace — b1tw1z:3 -->
<!--
  Public FAQ: a search-first accordion. The entries come from the same list the
  assistant answers from (GET /api/v1/assistant/faq, no sign-in), so the two
  never disagree. Search filters live and highlights matches; topic chips
  narrow it further. Answers are escaped before **bold** and `code` are added.
-->
<template>
  <div class="tt-public tt-help">
    <PublicHeader active="faq" :signed-in="signedIn" />

    <main id="main" tabindex="-1">
      <div class="band">
        <span class="tt-ftag">Help · FAQ</span>
        <h1>Questions, answered.</h1>
        <PublicSearch v-model="query" label="Search the FAQ" placeholder="Search the FAQ, e.g. evidence" />
        <div class="res" role="status">{{ resultText }}</div>
        <div v-if="entries.length" class="cats" role="group" aria-label="Filter by topic">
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
          <div v-if="loading" class="loading"><LoadingScreen inline status="Loading answers" /> Loading answers…</div>
          <div v-else-if="error" class="empty">
            <p>{{ error }}</p>
            <v-btn variant="outlined" class="tt-outline mt-4" prepend-icon="mdi-refresh" @click="load">Try again</v-btn>
          </div>
          <div v-else-if="!visible.length" class="empty">
            <p>No answers mention “{{ query.trim() }}”{{ topic ? ` in ${topic}` : "" }}.</p>
            <v-btn variant="outlined" class="tt-outline mt-4" @click="resetFilters">Show all questions</v-btn>
          </div>
          <template v-else>
            <section v-for="group in groups" :key="group.topic" class="acc-group" :aria-label="group.topic || 'Search results'">
              <h2 v-if="group.topic" class="grp">{{ group.topic }}</h2>
              <div class="tt-acc">
                <div v-for="entry in group.items" :id="entry.slug" :key="entry.slug" class="it">
                  <button
                    type="button"
                    class="q"
                    :aria-expanded="String(isOpen(entry))"
                    :aria-controls="`${entry.slug}-a`"
                    @click="toggle(entry)"
                  >
                    <!-- eslint-disable-next-line vue/no-v-html -- escaped by renderInline -->
                    <span class="qt" v-html="render(entry.q)"></span>
                    <span v-if="query.trim()" class="tg">{{ entry.topic }}</span>
                    <v-icon class="chev" icon="mdi-chevron-down" size="22" />
                  </button>
                  <div v-show="isOpen(entry)" :id="`${entry.slug}-a`" class="a">
                    <!-- eslint-disable-next-line vue/no-v-html -- escaped by renderInline -->
                    <p v-html="render(entry.a)"></p>
                    <div class="af">
                      <button type="button" @click="copyLink(entry)">
                        {{ copied === entry.slug ? "Link copied" : "Copy link" }}
                      </button>
                      <a class="anchor" :href="`#${entry.slug}`">#{{ entry.slug }}</a>
                    </div>
                  </div>
                </div>
              </div>
            </section>
          </template>

          <!-- While filtering, keep the full list of questions in reach. -->
          <div v-if="filtering && entries.length" class="all">
            <h2 class="all-h">All questions</h2>
            <div class="all-grid">
              <div v-for="name in topics" :key="name">
                <p class="grp">{{ name }}</p>
                <ul>
                  <li v-for="entry in byTopic(name)" :key="entry.slug">
                    <button type="button" @click="jumpTo(entry)">
                      {{ entry.q }}<v-icon icon="mdi-chevron-right" size="16" />
                    </button>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </div>

        <aside>
          <div class="box yellow">
            <h3>Still stuck?</h3>
            <p>
              Ask the assistant. It answers from these same entries and can summarise the case you
              have open. {{ signedIn ? "It opens on your dashboard." : "It is inside the app, so sign in first." }}
            </p>
            <v-btn variant="flat" height="44" prepend-icon="mdi-message-text-outline" class="ask-btn" :to="askAssistant"
              >Ask the assistant</v-btn
            >
          </div>
          <div class="box">
            <h3>What the stamps mean</h3>
            <ul>
              <li><VerdictStamp status="SUCCESS" />No HIGH findings</li>
              <li><VerdictStamp status="SUCCESS" flagged />HIGH (40) or above</li>
              <li><VerdictStamp status="SUCCESS" :has-output-files="false" />Finished, no output files</li>
              <li><VerdictStamp status="FAILURE" />The task or its tool failed</li>
            </ul>
          </div>
          <div class="box">
            <h3>Other help</h3>
            <p>Account or password problems go to your admin. Bugs and ideas go to GitHub issues.</p>
            <v-btn
              variant="outlined"
              class="tt-outline"
              height="44"
              prepend-icon="mdi-github"
              :href="`${githubUrl}/issues`"
              target="_blank"
              rel="noopener"
              >Open an issue</v-btn
            >
          </div>
        </aside>
      </div>
    </main>

    <PublicFooter />
  </div>
</template>

<script>
import axios from "axios";
import settings from "@/settings";
import "@/components/public/public.scss";
import { checkSignedIn } from "@/components/public/signedIn";
import PublicHeader, { GITHUB_URL } from "@/components/public/PublicHeader.vue";
import PublicFooter from "@/components/public/PublicFooter.vue";
import PublicSearch from "@/components/public/PublicSearch.vue";
import LoadingScreen from "@/components/LoadingScreen.vue";
import VerdictStamp from "@/components/VerdictStamp.vue";
import { matches, renderInline, slugify } from "@/components/public/richText";

export default {
  name: "Faq",
  components: { PublicHeader, PublicFooter, PublicSearch, LoadingScreen, VerdictStamp },
  data: () => ({
    signedIn: false,
    githubUrl: GITHUB_URL,
    entries: [],
    loading: true,
    error: "",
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
      return [...new Set(this.entries.map((entry) => entry.topic))];
    },
    matched() {
      return this.entries.filter((entry) => matches(entry.q, this.q) || matches(entry.a, this.q));
    },
    visible() {
      return this.matched.filter((entry) => !this.topic || entry.topic === this.topic);
    },
    // Grouped by topic; a search shows one flat list with topic tags instead.
    groups() {
      if (this.q) return [{ topic: "", items: this.visible }];
      return this.topics
        .map((topic) => ({ topic, items: this.visible.filter((entry) => entry.topic === topic) }))
        .filter((group) => group.items.length);
    },
    // Signed in: the dashboard with the assistant open; signed out: sign in first, then the same.
    askAssistant() {
      return this.signedIn
        ? { name: "home", query: { assistant: "1" } }
        : { name: "login", query: { redirect: "/?assistant=1" } };
    },
    filtering() {
      return !!(this.q || this.topic);
    },
    resultText() {
      if (this.loading || this.error) return "";
      if (this.q) return `${this.matched.length} of ${this.entries.length} answers mention “${this.q}”`;
      return `${this.entries.length} answers in ${this.topics.length} topics`;
    },
  },
  watch: {
    query() {
      this.toggled = {};
    },
  },
  mounted() {
    checkSignedIn().then((yes) => (this.signedIn = yes));
    document.title = "TetraTrace · FAQ";
    this.load();
  },
  methods: {
    async load() {
      this.loading = true;
      this.error = "";
      try {
        const url = `${settings.apiServerUrl}/api/${settings.apiServerVersion}/assistant/faq`;
        const response = await axios.get(url);
        const list = Array.isArray(response.data) ? response.data : [];
        this.entries = list.map((entry) => ({
          q: String(entry.q || ""),
          a: String(entry.a || ""),
          topic: String(entry.topic || "General"),
          slug: slugify(entry.q),
        }));
        this.loading = false;
        this.openFromHash();
      } catch {
        this.loading = false;
        this.error = "The FAQ could not be loaded from the TetraTrace server. Check that it is running, then try again.";
      }
    },
    countFor(topic) {
      return this.matched.filter((entry) => entry.topic === topic).length;
    },
    byTopic(topic) {
      return this.entries.filter((entry) => entry.topic === topic);
    },
    render(text) {
      return renderInline(text, this.q);
    },
    // While searching, answers that mention the term open by themselves.
    isOpen(entry) {
      if (entry.slug in this.toggled) return this.toggled[entry.slug];
      return !!this.q && matches(entry.a, this.q);
    },
    toggle(entry) {
      this.toggled = { ...this.toggled, [entry.slug]: !this.isOpen(entry) };
    },
    resetFilters() {
      this.query = "";
      this.topic = "";
    },
    jumpTo(entry) {
      this.resetFilters();
      this.$nextTick(() => {
        this.toggled = { [entry.slug]: true };
        this.$nextTick(() => this.scrollToEntry(entry.slug));
      });
    },
    openFromHash() {
      const slug = (this.$route?.hash || "").replace("#", "");
      if (!slug || !this.entries.some((entry) => entry.slug === slug)) return;
      this.toggled = { [slug]: true };
      this.$nextTick(() => this.scrollToEntry(slug));
    },
    scrollToEntry(slug) {
      document.getElementById(slug)?.scrollIntoView({ block: "start" });
    },
    async copyLink(entry) {
      const link = `${window.location.origin}/faq#${entry.slug}`;
      try {
        await navigator.clipboard.writeText(link);
        this.copied = entry.slug;
        setTimeout(() => (this.copied = ""), 1600);
      } catch {
        window.location.hash = entry.slug;
      }
    },
  },
};
</script>

<style scoped>
.loading {
  display: flex;
  align-items: center;
  gap: 12px;
  color: var(--muted);
  font: 500 13px var(--tt-font-mono);
}
.all {
  margin-top: 56px;
}
.all-h {
  font-size: 22px;
  font-weight: 700;
  margin-bottom: 20px;
}
.all-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 28px 40px;
}
.all ul {
  list-style: none;
  margin: 0;
  padding: 0;
  border-top: 1px solid var(--ink);
}
.all li {
  border-bottom: 1px solid var(--line);
}
.all li button {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 11px 0;
  background: none;
  border: 0;
  font: inherit;
  font-size: 15px;
  text-align: left;
  color: var(--ink);
  cursor: pointer;
}
.all li button:hover {
  text-decoration: underline;
}
.all li .v-icon {
  color: var(--muted);
}
@media (max-width: 700px) {
  .all-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
