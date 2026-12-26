<!-- TetraTrace — b1tw1z:3 -->
<!--
  "Endpoints by category": every endpoint in one compact list, grouped the way
  the server groups them, with who may call it. A row with full OpenAPI details
  opens them (and its curl) in the reference below.
-->
<template>
  <div class="tt-catalog">
    <div class="top">
      <label class="filter">
        <v-icon icon="mdi-filter-variant" size="18" />
        <span class="vh">Filter endpoints</span>
        <input v-model="filter" type="search" placeholder="Filter by path, purpose or access, e.g. admin" autocomplete="off" />
      </label>
      <span class="count" role="status">{{ countText }}</span>
      <span class="legend" aria-hidden="true">
        <AccessBadge access="public" /><AccessBadge access="signed in" /><AccessBadge access="write: admin, lead, analyst" /><AccessBadge
          access="admin"
        />
      </span>
    </div>

    <p v-if="source === 'openapi'" class="src">Built from openapi.json (this server has no /api/v1/endpoints yet).</p>

    <div v-if="!shown.length" class="none">
      No endpoints match “{{ filter.trim() }}”.
      <button type="button" @click="filter = ''">Show all</button>
    </div>

    <section v-for="cat in shown" :id="`cat-${cat.tag}`" :key="cat.tag" class="cat">
      <header>
        <h3>{{ cat.name }} <span class="n">{{ cat.rows.length }}</span></h3>
        <p v-if="cat.description">{{ cat.description }}</p>
      </header>
      <ul>
        <li v-for="row in cat.rows" :key="`${row.method} ${row.path}`">
          <component
            :is="row.target ? 'button' : 'div'"
            :type="row.target ? 'button' : undefined"
            class="row"
            :class="{ link: row.target }"
            :title="row.target ? 'Show details and curl' : undefined"
            @click="row.target && $emit('open', row.target)"
          >
            <MethodChip :method="row.method" />
            <code class="path"
              ><span v-if="row.prefix" class="pre">{{ row.prefix }}</span
              ><template v-for="(seg, i) in row.segments" :key="i">{{ seg }}<wbr /></template
            ></code>
            <span class="what">{{ row.summary }}</span>
            <AccessBadge :access="row.access" />
            <v-icon v-if="row.target" class="go" icon="mdi-chevron-right" size="18" />
            <span v-else class="go" aria-hidden="true"></span>
          </component>
        </li>
      </ul>
    </section>
  </div>
</template>

<script>
import AccessBadge from "./AccessBadge.vue";
import MethodChip from "./MethodChip.vue";
import { catalogTotal, matchesRow, operationIdFor } from "./catalog";

export default {
  name: "EndpointCatalog",
  components: { AccessBadge, MethodChip },
  props: {
    categories: { type: Array, default: () => [] },
    // Parsed OpenAPI operations, to link rows to their details.
    ops: { type: Array, default: () => [] },
    source: { type: String, default: "server" },
  },
  emits: ["open"],
  data: () => ({ filter: "" }),
  computed: {
    total() {
      return catalogTotal(this.categories);
    },
    shown() {
      return this.categories
        .map((cat) => ({
          ...cat,
          rows: cat.endpoints
            .filter((row) => matchesRow(row, cat, this.filter))
            .map((row) => {
              const prefix = row.path.startsWith("/api/v1/") ? "/api/v1" : "";
              // Break long paths only after a slash.
              const segments = row.path.slice(prefix.length).split(/(?<=\/)/);
              return { ...row, prefix, segments, target: this.targetFor(row) };
            }),
        }))
        .filter((cat) => cat.rows.length);
    },
    countText() {
      const n = this.shown.reduce((sum, c) => sum + c.rows.length, 0);
      return this.filter.trim()
        ? `${n} of ${this.total} endpoints`
        : `${this.total} endpoints in ${this.categories.length} categories`;
    },
  },
  methods: {
    targetFor(row) {
      const id = operationIdFor(row, this.ops);
      if (id) return id;
      // Sign-in and token routes live outside /api/v1: the guide covers them.
      return row.path.startsWith("/auth/") ? "authentication" : "";
    },
  },
};
</script>

<style scoped>
.top {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}
.filter {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1 1 360px;
  max-width: 520px;
  height: 44px;
  padding: 0 12px;
  border: 1.5px solid var(--ink);
  background: var(--surface);
}
.filter:focus-within {
  outline: 2px solid var(--ev);
  outline-offset: 2px;
}
.filter input {
  flex: 1;
  min-width: 0;
  height: 100%;
  border: 0;
  background: none;
  color: var(--ink);
  font: 400 15px var(--tt-font-sans);
  outline: none;
}
.vh {
  position: absolute !important;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
.count {
  font: 500 13px var(--tt-font-mono);
  color: var(--muted);
}
.legend {
  display: flex;
  gap: 6px;
  margin-left: auto;
}
.legend :deep(.tt-access) {
  min-width: 0;
}
.src {
  margin-top: 10px;
  font-size: 13px;
  color: var(--muted);
}
.none {
  margin-top: 20px;
  border: 1px dashed var(--line);
  padding: 22px;
  color: var(--muted);
}
.none button {
  margin-left: 10px;
  background: none;
  border: 1px solid var(--line);
  color: var(--ink);
  padding: 4px 10px;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.cat {
  margin-top: 30px;
  scroll-margin-top: 96px;
}
.cat header {
  display: flex;
  align-items: baseline;
  gap: 4px 16px;
  flex-wrap: wrap;
  padding-bottom: 8px;
  border-bottom: 2px solid var(--ink);
}
.cat h3 {
  font-size: 18px;
}
.cat .n {
  font: 500 13px var(--tt-font-mono);
  color: var(--muted);
  margin-left: 4px;
}
.cat header p {
  font-size: 14px;
  color: var(--muted);
}
ul {
  list-style: none;
  margin: 0;
  padding: 0;
}
li {
  border-bottom: 1px solid var(--line);
}
.row {
  display: grid;
  grid-template-columns: 62px minmax(0, 1.15fr) minmax(0, 1fr) auto 18px;
  align-items: center;
  gap: 16px;
  width: 100%;
  padding: 9px 6px;
  background: none;
  border: 0;
  text-align: left;
  color: var(--ink);
  font: inherit;
}
.row.link {
  cursor: pointer;
}
.row.link:hover {
  background: var(--hover);
}
.row.link:hover .go {
  color: var(--ink);
}
.path {
  font: 500 13.5px var(--tt-font-mono);
  background: none;
  padding: 0;
  overflow-wrap: normal;
}
.pre {
  color: var(--muted);
}
.what {
  font-size: 14px;
  color: var(--muted);
}
.go {
  color: var(--muted);
}
@media (max-width: 900px) {
  .row {
    grid-template-columns: 62px minmax(0, 1fr) auto;
  }
  .what {
    grid-column: 2 / -1;
    grid-row: 2;
  }
  .go {
    display: none;
  }
  .legend {
    display: none;
  }
}
</style>
