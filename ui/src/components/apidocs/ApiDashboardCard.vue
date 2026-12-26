<!-- TetraTrace — b1tw1z:3 -->
<!-- Home dashboard card: how big the API is, its largest categories, and links to the list and to API keys. -->
<template>
  <section class="card tt-apicard" aria-labelledby="tt-apicard-h">
    <header class="ch">
      <h2 id="tt-apicard-h">API</h2>
      <router-link :to="{ name: 'apiDocs' }">Docs and curl recipes</router-link>
    </header>
    <div v-if="loading" class="empty">Loading the endpoint list…</div>
    <div v-else-if="!categories.length" class="empty">The endpoint list could not be loaded.</div>
    <div v-else class="body">
      <div class="total">
        <b>{{ total }}</b>
        <span>endpoints in {{ categories.length }} categories</span>
      </div>
      <ul class="cats" aria-label="Largest categories">
        <li v-for="cat in top" :key="cat.tag">
          <router-link :to="{ name: 'apiDocs', hash: `#cat-${cat.tag}` }" class="cat">
            <span class="name">{{ cat.name }}</span>
            <span class="bar" aria-hidden="true"><i :style="{ width: `${(cat.endpoints.length / max) * 100}%` }"></i></span>
            <span class="n">{{ cat.endpoints.length }}</span>
          </router-link>
        </li>
      </ul>
      <div class="links">
        <v-btn variant="flat" color="primary" size="small" class="text-none" prepend-icon="mdi-format-list-bulleted" :to="{ name: 'apiDocs', hash: '#endpoints' }"
          >Endpoints by category</v-btn
        >
        <v-btn variant="outlined" size="small" class="text-none custom-border-color" prepend-icon="mdi-key-outline" :to="{ name: 'apiDocs', hash: '#keys' }"
          >Your API keys</v-btn
        >
      </div>
    </div>
  </section>
</template>

<script>
import { catalogTotal, loadCatalog } from "./catalog";

export default {
  name: "ApiDashboardCard",
  props: {
    // How many categories to list.
    limit: { type: Number, default: 5 },
  },
  data: () => ({ loading: true, categories: [] }),
  computed: {
    total() {
      return catalogTotal(this.categories);
    },
    top() {
      return [...this.categories].sort((a, b) => b.endpoints.length - a.endpoints.length).slice(0, this.limit);
    },
    max() {
      return Math.max(1, ...this.top.map((c) => c.endpoints.length));
    },
  },
  async mounted() {
    try {
      this.categories = (await loadCatalog()).categories;
    } catch {
      this.categories = [];
    }
    this.loading = false;
  },
};
</script>

<style scoped>
.card {
  background: rgb(var(--v-theme-surface));
  border: 1px solid rgb(var(--v-theme-custom-border-color));
}
.ch {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
}
.ch h2 {
  font-size: 16px;
  font-weight: 600;
}
.ch a {
  font-size: 13px;
  color: rgb(var(--v-theme-muted));
  text-decoration: none;
}
.ch a:hover {
  color: rgb(var(--v-theme-on-surface));
}
.empty {
  color: rgb(var(--v-theme-muted));
  font-size: 13.5px;
  padding: 14px 18px;
}
.body {
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr) auto;
  gap: 24px;
  align-items: center;
  padding: 16px 18px;
}
.total {
  display: grid;
  gap: 4px;
}
.total b {
  font: 700 40px/1 var(--tt-font-mono);
  letter-spacing: -0.02em;
}
.total span {
  font-size: 13px;
  color: rgb(var(--v-theme-muted));
}
.cats {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 2px;
}
.cat {
  display: grid;
  grid-template-columns: minmax(150px, 220px) minmax(0, 1fr) 32px;
  gap: 12px;
  align-items: center;
  padding: 4px 6px;
  color: rgb(var(--v-theme-on-surface));
  text-decoration: none;
  font-size: 13.5px;
}
.cat:hover {
  background: rgb(var(--v-theme-custom-hover-color));
}
.bar {
  height: 6px;
  background: rgb(var(--v-theme-custom-border-color));
}
.bar i {
  display: block;
  height: 100%;
  background: #ffd400;
}
.n {
  font: 500 12.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  text-align: right;
}
.links {
  display: grid;
  gap: 8px;
}
@media (max-width: 1000px) {
  .body {
    grid-template-columns: minmax(0, 1fr);
  }
  .links {
    display: flex;
    flex-wrap: wrap;
  }
}
</style>
