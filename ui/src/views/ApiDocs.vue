<!-- TetraTrace — b1tw1z:3 -->
<!--
  Public API page (/api): how to authenticate, your API keys (when signed in),
  copyable recipes, and a reference generated from the server's own
  openapi.json. Search filters the reference by path, summary and tag.
-->
<template>
  <div class="tt-public tt-apidocs">
    <PublicHeader active="api" :signed-in="signedIn" />

    <main id="main" tabindex="-1">
      <div class="band">
        <div class="hero">
          <div>
            <span class="tt-ftag">Developers · REST API</span>
            <h1>API</h1>
            <p class="lead">
              Everything the app does goes through this API: open a case, upload evidence, run a template, read the
              findings, export the case. Script it with an API key and curl.
            </p>
            <div class="base">
              <span class="lbl">Base URL</span>
              <code>{{ baseUrl }}</code>
              <button type="button" @click="copyBase">
                <v-icon :icon="baseCopied ? 'mdi-check' : 'mdi-content-copy'" size="15" />{{ baseCopied ? "Copied" : "Copy" }}
              </button>
            </div>
            <div class="cta">
              <v-btn variant="flat" color="primary" height="44" prepend-icon="mdi-key-outline" href="#keys" @click.prevent="goTo('keys')"
                >Get an API key</v-btn
              >
              <v-btn
                variant="outlined"
                class="tt-outline"
                height="44"
                prepend-icon="mdi-download"
                :href="specUrl"
                target="_blank"
                rel="noopener"
                download="openapi.json"
                >openapi.json</v-btn
              >
            </div>
          </div>
          <div class="facts">
            <p class="facts-h">At a glance</p>
            <dl>
              <div><dt>Specification</dt><dd>OpenAPI {{ spec?.openapi || "3.1" }}</dd></div>
              <div><dt>Endpoints</dt><dd>{{ catalogCount || ops.length || "…" }}<template v-if="catalogCount && ops.length && catalogCount !== ops.length"> · {{ ops.length }} under /api/v1</template></dd></div>
              <div><dt>Auth</dt><dd>API key → 5-min token</dd></div>
              <div><dt>Format</dt><dd>JSON · multipart uploads</dd></div>
              <div><dt>Public, no sign-in</dt><dd>{{ publicCount }} endpoint{{ publicCount === 1 ? "" : "s" }}</dd></div>
            </dl>
          </div>
        </div>

        <div class="finder">
          <PublicSearch v-model="query" label="Search endpoints" placeholder="Search endpoints, e.g. timeline or /files" />
        </div>
        <div class="res" role="status">{{ resultText }}</div>
        <div v-if="ops.length" class="cats" role="group" aria-label="Filter by method">
          <button type="button" class="tt-chip" :aria-pressed="String(method === '')" @click="method = ''">
            All <span class="n">{{ byQuery.length }}</span>
          </button>
          <button
            v-for="m in methods"
            :key="m"
            type="button"
            class="tt-chip"
            :aria-pressed="String(method === m)"
            @click="method = method === m ? '' : m"
          >
            {{ m }} <span class="n">{{ byQuery.filter((op) => op.method === m).length }}</span>
          </button>
        </div>
      </div>

      <div class="layout">
        <nav class="side" aria-label="On this page">
          <template v-if="!filtering">
            <p class="grp">Guide</p>
            <ul>
              <li v-for="item in guide" :key="item.id">
                <a :href="`#${item.id}`" :class="{ on: current === item.id }" @click.prevent="goTo(item.id)">{{ item.label }}</a>
              </li>
            </ul>
          </template>
          <p class="grp">Reference</p>
          <ul>
            <li v-if="!filtering && catalog.length">
              <a href="#endpoints" :class="{ on: current === 'endpoints' }" @click.prevent="goTo('endpoints')"
                >By category <span class="n">{{ catalogCount }}</span></a
              >
            </li>
            <li v-for="group in navGroups" :key="group.id">
              <a
                :href="`#${group.id}`"
                :class="{ on: current === group.id, dim: !countIn(group) }"
                @click.prevent="goTo(group.id)"
                >{{ group.label }} <span class="n">{{ countIn(group) }}</span></a
              >
            </li>
          </ul>
        </nav>

        <div class="content">
          <template v-if="!filtering">
            <section id="authentication" class="sec">
              <span class="tt-ftag">01 · Authentication</span>
              <div class="sec-h">
                <h2>Authentication</h2>
                <p>An API key buys short-lived access tokens.</p>
              </div>
              <AuthGuide />
            </section>

            <section id="keys" class="sec">
              <span class="tt-ftag">02 · Keys</span>
              <div class="sec-h">
                <h2>Your API keys</h2>
                <p>Create, copy and revoke keys, then try one.</p>
              </div>
              <ApiKeysPanel @key="apiKey = $event" />
            </section>

            <section id="recipes" class="sec">
              <span class="tt-ftag">03 · Recipes</span>
              <div class="sec-h">
                <h2>Recipes</h2>
                <p>From evidence to PDF report, as copyable bash.</p>
              </div>
              <RecipeList :api-key="apiKey" />
            </section>

            <section v-if="catalog.length" id="endpoints" class="sec">
              <span class="tt-ftag">04 · Endpoints</span>
              <div class="sec-h">
                <h2>Endpoints by category</h2>
                <p>Every endpoint, what it does and who may call it. Click a row for details and curl.</p>
              </div>
              <EndpointCatalog :categories="catalog" :ops="ops" :source="catalogSource" @open="goTo" />
            </section>
          </template>
          <div v-else class="filtered-note">
            Showing endpoints that match your search. The guide comes back when you clear it.
            <button type="button" @click="resetFilters">Clear search</button>
          </div>

          <section id="reference" class="sec">
            <template v-if="!filtering">
              <span class="tt-ftag">05 · Reference</span>
              <div class="sec-h">
                <h2>Reference</h2>
                <p>Generated from the server's openapi.json; open a row for details and curl.</p>
              </div>
            </template>
            <div v-if="loading" class="state"><LoadingScreen inline status="Loading the API reference" /> Loading the reference…</div>
            <div v-else-if="error" class="empty">
              <p>{{ error }}</p>
              <v-btn variant="outlined" class="tt-outline mt-4" prepend-icon="mdi-refresh" @click="load">Try again</v-btn>
            </div>
            <div v-else-if="!visible.length" class="empty">
              <p>No endpoints match “{{ query.trim() }}”{{ method ? ` with ${method}` : "" }}.</p>
              <v-btn variant="outlined" class="tt-outline mt-4" @click="resetFilters">Show all endpoints</v-btn>
            </div>
            <template v-else>
              <div v-for="group in visibleGroups" :id="group.id" :key="group.id" class="tag-group">
                <h3>{{ group.label }} <span class="n">{{ group.ops.length }}</span></h3>
                <EndpointCard
                  v-for="op in group.ops"
                  :key="op.id"
                  :op="op"
                  :query="query.trim()"
                  :open="!!openIds[op.id]"
                  @toggle="toggle(op)"
                />
              </div>
            </template>
          </section>
        </div>
      </div>
    </main>

    <PublicFooter />
  </div>
</template>

<script>
import axios from "axios";
import "@/components/public/public.scss";
import "@/components/apidocs/apidocs.scss";
import PublicHeader from "@/components/public/PublicHeader.vue";
import PublicFooter from "@/components/public/PublicFooter.vue";
import PublicSearch from "@/components/public/PublicSearch.vue";
import LoadingScreen from "@/components/LoadingScreen.vue";
import AuthGuide from "@/components/apidocs/AuthGuide.vue";
import ApiKeysPanel from "@/components/apidocs/ApiKeysPanel.vue";
import RecipeList from "@/components/apidocs/RecipeList.vue";
import EndpointCard from "@/components/apidocs/EndpointCard.vue";
import EndpointCatalog from "@/components/apidocs/EndpointCatalog.vue";
import { catalogTotal, loadCatalog } from "@/components/apidocs/catalog";
import { useUserStore } from "@/stores/user";
import { groupByTag, matchesOperation, parseOperations } from "@/components/apidocs/openapi";
import { apiBaseUrl, openApiUrl } from "@/components/apidocs/session";

const METHOD_ORDER = ["GET", "POST", "PUT", "PATCH", "DELETE"];

export default {
  name: "ApiDocs",
  components: { PublicHeader, PublicFooter, PublicSearch, LoadingScreen, AuthGuide, ApiKeysPanel, RecipeList, EndpointCard, EndpointCatalog },
  data: () => ({
    userStore: useUserStore(),
    catalog: [],
    catalogSource: "",
    spec: null,
    ops: [],
    loading: true,
    error: "",
    query: "",
    method: "",
    openIds: {},
    apiKey: "",
    current: "",
    baseCopied: false,
    guide: [
      { id: "authentication", label: "Authentication" },
      { id: "keys", label: "Your API keys" },
      { id: "quick-start", label: "Quick start" },
      { id: "recipes", label: "Recipes" },
    ],
  }),
  computed: {
    baseUrl() {
      return apiBaseUrl();
    },
    specUrl() {
      return openApiUrl();
    },
    groups() {
      return groupByTag(this.ops);
    },
    // While filtering, only groups with matches.
    navGroups() {
      return this.filtering ? this.groups.filter((g) => this.countIn(g)) : this.groups;
    },
    catalogCount() {
      return catalogTotal(this.catalog);
    },
    signedIn() {
      return !!this.userStore.user;
    },
    methods() {
      return METHOD_ORDER.filter((m) => this.ops.some((op) => op.method === m));
    },
    publicCount() {
      return this.ops.filter((op) => op.public).length;
    },
    byQuery() {
      return this.ops.filter((op) => matchesOperation(op, this.query));
    },
    visible() {
      return this.byQuery.filter((op) => !this.method || op.method === this.method);
    },
    visibleGroups() {
      const ids = new Set(this.visible.map((op) => op.id));
      return this.groups.map((g) => ({ ...g, ops: g.ops.filter((op) => ids.has(op.id)) })).filter((g) => g.ops.length);
    },
    filtering() {
      return !!(this.query.trim() || this.method);
    },
    resultText() {
      if (this.loading || this.error) return "";
      if (this.filtering) return `${this.visible.length} of ${this.ops.length} endpoints match`;
      return `${this.ops.length} endpoints under /api/v1 in ${this.groups.length} groups`;
    },
  },
  watch: {
    filtering() {
      this.$nextTick(() => this.watchSections());
    },
  },
  mounted() {
    document.title = "TetraTrace · API";
    this.load();
  },
  beforeUnmount() {
    this.observer?.disconnect();
  },
  methods: {
    async load() {
      this.loading = true;
      this.error = "";
      try {
        const response = await axios.get(this.specUrl);
        if (!response?.data?.paths) throw new Error("not an OpenAPI document");
        this.spec = response.data;
        this.ops = parseOperations(response.data);
        const catalog = await loadCatalog({ spec: response.data }).catch(() => null);
        this.catalog = catalog?.categories || [];
        this.catalogSource = catalog?.source || "";
        this.loading = false;
        this.$nextTick(() => {
          this.openFromHash();
          this.watchSections();
        });
      } catch {
        this.loading = false;
        this.error = "The API reference could not be loaded from the TetraTrace server. Check that it is running, then try again.";
      }
    },
    countIn(group) {
      return group.ops.filter((op) => this.visible.includes(op)).length;
    },
    toggle(op) {
      this.openIds = { ...this.openIds, [op.id]: !this.openIds[op.id] };
    },
    resetFilters() {
      this.query = "";
      this.method = "";
    },
    goTo(id) {
      if (id.startsWith("op-")) this.openIds = { ...this.openIds, [id]: true };
      this.$nextTick(() => {
        document.getElementById(id)?.scrollIntoView({ block: "start" });
        history.replaceState(history.state, "", `#${id}`);
        this.current = id;
      });
    },
    openFromHash() {
      const id = (this.$route?.hash || window.location.hash || "").replace("#", "");
      if (id) this.goTo(id);
    },
    // Mark the section in view in the side nav.
    watchSections() {
      if (typeof IntersectionObserver === "undefined") return;
      this.observer?.disconnect();
      this.observer = new IntersectionObserver(
        (entries) => {
          const seen = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
          if (seen.length) this.current = seen[0].target.id;
        },
        { rootMargin: "-90px 0px -65% 0px" },
      );
      const ids = [...this.guide.map((g) => g.id), "endpoints", ...this.groups.map((g) => g.id)];
      for (const id of ids) {
        const el = document.getElementById(id);
        if (el) this.observer.observe(el);
      }
    },
    async copyBase() {
      try {
        await navigator.clipboard.writeText(this.baseUrl);
        this.baseCopied = true;
        setTimeout(() => (this.baseCopied = false), 1600);
      } catch {
        this.baseCopied = false;
      }
    },
  },
};
</script>
