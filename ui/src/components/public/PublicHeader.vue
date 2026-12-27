<!-- TetraTrace — b1tw1z:3 -->
<!--
  Top bar for the public pages: logo, anchors into the landing page, FAQ,
  GitHub, Request access and Sign in. Below 1024 px it collapses to a menu.
-->
<template>
  <header class="tt-pnav">
    <div class="bar">
      <router-link :to="{ name: 'welcome' }" class="brand" aria-label="TetraTrace home">
        <img src="/logo.svg" width="32" height="32" alt="" />
        <span>TetraTrace</span>
      </router-link>
      <nav class="links" aria-label="Main">
        <router-link
          v-for="link in links"
          :key="link.label"
          :to="link.to"
          :class="{ on: link.key && link.key === active }"
          :aria-current="link.key && link.key === active ? 'page' : undefined"
          >{{ link.label }}</router-link
        >
      </nav>
      <span class="sp"></span>
      <div class="acts">
        <v-btn variant="text" :href="githubUrl" target="_blank" rel="noopener" prepend-icon="mdi-github"
          >GitHub</v-btn
        >
        <v-btn v-if="signedIn" variant="flat" color="primary" :to="{ name: 'home' }">Open dashboard</v-btn>
        <template v-else>
          <v-btn variant="outlined" class="tt-outline" :to="requestAccess">Request access</v-btn>
          <v-btn variant="flat" color="primary" :to="{ name: 'login' }">Sign in</v-btn>
        </template>
      </div>
      <v-btn
        class="menu-btn"
        variant="text"
        :icon="menuOpen ? 'mdi-close' : 'mdi-menu'"
        :aria-expanded="String(menuOpen)"
        aria-controls="tt-pnav-menu"
        aria-label="Menu"
        @click="menuOpen = !menuOpen"
      ></v-btn>
    </div>
    <div v-show="menuOpen" id="tt-pnav-menu" class="menu">
      <nav aria-label="Main (menu)">
        <router-link v-for="link in links" :key="link.label" :to="link.to" @click="menuOpen = false">{{
          link.label
        }}</router-link>
        <a :href="githubUrl" target="_blank" rel="noopener">GitHub</a>
      </nav>
      <div class="menu-acts">
        <v-btn v-if="signedIn" variant="flat" color="primary" size="large" block :to="{ name: 'home' }"
          >Open dashboard</v-btn
        >
        <template v-else>
          <v-btn variant="flat" color="primary" size="large" block :to="{ name: 'login' }">Sign in</v-btn>
          <v-btn variant="outlined" class="tt-outline" size="large" block :to="requestAccess">Request access</v-btn>
        </template>
      </div>
    </div>
  </header>
</template>

<script>
export const GITHUB_URL = "https://github.com/B1tW1z/TetraTrace";

export default {
  name: "PublicHeader",
  props: {
    // Which link to mark as current: "faq", or a landing section id.
    active: { type: String, default: "" },
    // Pages that know the visitor is signed in swap Sign in for Open dashboard.
    signedIn: { type: Boolean, default: false },
  },
  data: () => ({
    menuOpen: false,
    githubUrl: GITHUB_URL,
    requestAccess: { name: "login", query: { register: "1" } },
    links: [
      { label: "Workers", key: "workers", to: { name: "welcome", hash: "#workers" } },
      { label: "How it works", key: "how-it-works", to: { name: "welcome", hash: "#how-it-works" } },
      { label: "Templates", key: "templates", to: { name: "welcome", hash: "#templates" } },
      { label: "Privacy", key: "privacy", to: { name: "welcome", hash: "#privacy" } },
      { label: "FAQ", key: "faq", to: { name: "faq" } },
      { label: "API", key: "api", to: { name: "apiDocs" } },
    ],
  }),
  watch: {
    $route() {
      this.menuOpen = false;
    },
  },
  mounted() {
    document.addEventListener("keydown", this.onKey);
  },
  beforeUnmount() {
    document.removeEventListener("keydown", this.onKey);
  },
  methods: {
    // Escape closes the mobile menu and gives focus back to its button.
    onKey(event) {
      if (event.key !== "Escape" || !this.menuOpen) return;
      this.menuOpen = false;
      this.$el?.querySelector?.(".menu-btn")?.focus();
    },
  },
};
</script>

<style scoped>
.tt-pnav {
  position: sticky;
  top: 0;
  z-index: 20;
  background: var(--bg);
  border-bottom: 1px solid var(--line);
}
.bar {
  display: flex;
  align-items: center;
  gap: 26px;
  height: 72px;
  padding: 0 var(--pad);
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  text-decoration: none;
  font-weight: 700;
  font-size: 20px;
  letter-spacing: -0.01em;
  white-space: nowrap;
}
.brand img {
  display: block;
}
.links {
  display: flex;
  gap: 24px;
  margin-left: 8px;
  font-size: 15px;
}
.links a {
  text-decoration: none;
  color: var(--muted);
  padding: 4px 0;
  white-space: nowrap;
}
.links a:hover,
.links a.on {
  color: var(--ink);
}
.links a.on {
  box-shadow: 0 2px 0 var(--ev);
}
.sp {
  flex: 1;
}
.acts {
  display: flex;
  gap: 8px;
}
.menu-btn {
  display: none;
}
.menu {
  border-top: 1px solid var(--line);
  padding: 8px var(--pad) 20px;
  background: var(--bg);
}
.menu nav {
  display: grid;
}
.menu nav a {
  padding: 14px 0;
  border-bottom: 1px solid var(--line);
  text-decoration: none;
  font-size: 17px;
}
.menu-acts {
  display: grid;
  gap: 10px;
  margin-top: 18px;
}

@media (max-width: 1100px) {
  .links {
    gap: 16px;
  }
  .acts .v-btn:first-child {
    display: none;
  }
}
@media (max-width: 1000px) {
  .links,
  .acts {
    display: none;
  }
  .menu-btn {
    display: inline-flex;
  }
  .bar {
    height: 60px;
  }
  .brand {
    font-size: 18px;
  }
  .brand img {
    width: 28px;
    height: 28px;
  }
}
@media (min-width: 1001px) {
  .menu {
    display: none !important;
  }
}
</style>
