<!-- TetraTrace — b1tw1z:3 -->
<!-- Slim footer on every signed-in page: the signature and links to the FAQ, terms and API docs. -->
<template>
  <footer class="tt-footer">
    <span class="sig">TetraTrace · made by <b>b1tw1z:3</b></span>
    <nav aria-label="Help">
      <router-link :to="{ name: 'faq' }">FAQ</router-link>
      <router-link :to="{ name: 'terms' }">Terms</router-link>
      <router-link :to="{ name: 'apiDocs' }">API</router-link>
      <a href="#" @click.prevent="$emit('open-assistant')">Assistant <kbd>?</kbd></a>
    </nav>
  </footer>
</template>

<script>
export default {
  name: "AppFooter",
  emits: ["open-assistant"],
  watch: {
    // "Ask the assistant" links (FAQ, sign-in redirect) add ?assistant=1: open it, then drop the flag.
    "$route.query.assistant": {
      immediate: true,
      handler(value) {
        if (value !== "1") return;
        this.$nextTick(() => {
          this.$emit("open-assistant");
          const query = { ...this.$route.query };
          delete query.assistant;
          this.$router.replace({ query }).catch(() => {});
        });
      },
    },
  },
};
</script>

<style scoped>
.tt-footer {
  display: flex;
  align-items: center;
  gap: 20px;
  flex-wrap: wrap;
  /* keep clear of the assistant launcher in the bottom-right corner */
  padding: 14px 104px 14px 20px;
  margin-top: 24px;
  border-top: 1px solid rgb(var(--v-theme-custom-border-color));
  font: 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.sig b {
  font-weight: 500;
  color: rgb(var(--v-theme-on-background));
}
nav {
  display: flex;
  gap: 16px;
}
nav a {
  color: rgb(var(--v-theme-muted));
  text-decoration: none;
}
nav a:hover,
nav a:focus-visible {
  color: rgb(var(--v-theme-on-background));
  text-decoration: underline;
}
kbd {
  font: inherit;
  border: 1px solid currentColor;
  padding: 0 4px;
}
</style>
