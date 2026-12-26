<!-- TetraTrace — b1tw1z:3 -->
<!-- Who may call an endpoint: public (green), signed in (graphite), write (yellow), admin (custody red). -->
<template>
  <span class="tt-access" :class="`a-${info.kind}`" :title="info.title">{{ info.label }}</span>
</template>

<script>
import { accessKind } from "./catalog";

export default {
  name: "AccessBadge",
  props: {
    access: { type: String, default: "" },
  },
  computed: {
    info() {
      return accessKind(this.access);
    },
  },
};
</script>

<style scoped>
.tt-access {
  display: inline-block;
  flex: none;
  min-width: 96px;
  text-align: center;
  font: 600 10.5px/1 var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  padding: 5px 7px;
  border: 1.5px solid var(--line);
  color: var(--muted);
  border-radius: 2px;
  white-space: nowrap;
}
.a-public {
  border-color: var(--ok);
  color: var(--ok);
}
.a-signed {
  border-color: var(--ink);
  color: var(--ink);
}
.a-write {
  background: #ffd400;
  border-color: #ffd400;
  color: #111315;
}
.a-admin {
  background: #c8102e;
  border-color: #c8102e;
  color: #fff;
}
.a-audit {
  border-color: #c8102e;
  color: var(--err);
}
</style>
