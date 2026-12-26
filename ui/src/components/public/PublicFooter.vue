<!-- TetraTrace — b1tw1z:3 -->
<!-- Footer for the public pages, with the author signature. -->
<template>
  <footer class="tt-pfoot">
    <router-link :to="{ name: 'welcome' }" class="brand">
      <img src="/logo.svg" width="24" height="24" alt="" />
      <b>TetraTrace</b>
    </router-link>
    <span class="lic">Open source · WTFPL · OpenRelik parts Apache-2.0</span>
    <span class="sp"></span>
    <nav aria-label="Footer">
      <router-link :to="{ name: 'faq' }">FAQ</router-link>
      <router-link :to="{ name: 'apiDocs' }">API</router-link>
      <router-link :to="{ name: 'terms' }">Terms</router-link>
      <a :href="githubUrl" target="_blank" rel="noopener">GitHub</a>
    </nav>
    <span class="sig">
      <svg viewBox="0 0 32 32" aria-hidden="true">
        <g fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round">
          <path d="M16 5.5 27 25.5H5Z" />
          <path d="M16 5.5V19.5M5 25.5l11-6 11 6" />
        </g>
        <circle cx="16" cy="19.5" r="3" fill="#c8102e" />
      </svg>
      made by b1tw1z:3
    </span>
  </footer>
</template>

<script>
import { GITHUB_URL } from "./PublicHeader.vue";

export default {
  name: "PublicFooter",
  data: () => ({ githubUrl: GITHUB_URL }),
};
</script>

<style scoped>
.tt-pfoot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px 24px;
  padding: 28px var(--pad);
  border-top: 1px solid var(--line);
  font-size: 14px;
  color: var(--muted);
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  text-decoration: none;
  color: var(--ink);
}
.brand img {
  display: block;
}
.sp {
  flex: 1;
}
nav {
  display: flex;
  gap: 20px;
}
nav a {
  text-decoration: none;
}
nav a:hover {
  color: var(--ink);
  text-decoration: underline;
}
.sig {
  font: 500 13px var(--tt-font-mono);
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.sig svg {
  width: 14px;
  height: 14px;
}

@media (max-width: 700px) {
  .tt-pfoot {
    flex-direction: column;
    align-items: flex-start;
  }
  .sp {
    display: none;
  }
}
</style>
