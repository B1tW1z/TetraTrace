<!-- TetraTrace — b1tw1z:3 -->
<!-- "Skip to main content": the first thing Tab reaches on every page; visible only with focus. -->
<template>
  <a href="#main" class="tt-skip" @click.prevent="skip">Skip to main content</a>
</template>

<script>
export default {
  name: "SkipLink",
  methods: {
    skip() {
      const main = document.getElementById("main");
      if (!main) return;
      main.focus({ preventScroll: true });
      main.scrollIntoView({ block: "start" });
    },
  },
};
</script>

<style scoped>
.tt-skip {
  position: fixed;
  top: 8px;
  left: 8px;
  z-index: 10000;
  padding: 10px 14px;
  background: #ffd400;
  color: #111315;
  font-weight: 600;
  text-decoration: none;
  transform: translateY(-200%);
}
.tt-skip:focus,
.tt-skip:focus-visible {
  transform: none;
  outline: 2px solid #111315;
  outline-offset: 2px;
}
</style>
