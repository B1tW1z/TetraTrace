<!-- TetraTrace — b1tw1z:3 -->
<!--
  HTTP method label. Reads stay graphite, POST is evidence yellow, PATCH/PUT a
  yellow outline, DELETE custody red: the colour says how much a call changes.
-->
<template>
  <span class="tt-method" :class="cls">{{ method }}</span>
</template>

<script>
export default {
  name: "MethodChip",
  props: {
    method: { type: String, required: true },
  },
  computed: {
    cls() {
      return `m-${String(this.method).toLowerCase()}`;
    },
  },
};
</script>

<style scoped>
.tt-method {
  display: inline-block;
  flex: none;
  min-width: 62px;
  text-align: center;
  font: 700 11.5px/1 var(--tt-font-mono);
  letter-spacing: 0.06em;
  padding: 5px 6px;
  border: 1.5px solid var(--ink);
  color: var(--ink);
  border-radius: 2px;
}
.m-post {
  background: #ffd400;
  border-color: #ffd400;
  color: #111315;
}
.m-patch,
.m-put {
  border-color: #ffd400;
  box-shadow: inset 0 -3px 0 #ffd400;
}
.m-delete {
  background: #c8102e;
  border-color: #c8102e;
  color: #fff;
}
</style>
