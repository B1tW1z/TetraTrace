<!-- TetraTrace — b1tw1z:3 -->
<!-- Severity label used across the case views: CRITICAL filled red, HIGH red outline,
     MEDIUM amber, LOW blue-grey, INFO muted, FAILED red dashed. -->
<template>
  <span class="sev-tag" :class="`sev-${level.toLowerCase()}`">{{ level }}</span>
</template>

<script>
export default {
  name: "SeverityTag",
  props: {
    level: { type: String, default: "INFO" },
  },
};
</script>

<style scoped>
.sev-tag {
  --c: var(--v-theme-muted);
  display: inline-block;
  min-width: 72px;
  padding: 4px 6px;
  border: 1.5px solid rgb(var(--c));
  border-radius: 2px;
  color: rgb(var(--c));
  font: 600 10.5px/1 var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-align: center;
  white-space: nowrap;
}
.sev-critical {
  --c: var(--v-theme-error);
  /* custody red with white text: readable in light and dark (WCAG AA) */
  background: #c8102e;
  color: #ffffff;
}
.sev-high {
  --c: var(--v-theme-error);
}
.sev-medium {
  --c: var(--v-theme-warning);
}
.sev-low {
  --c: var(--v-theme-info);
}
.sev-failed {
  --c: var(--v-theme-error);
  border-style: dashed;
}
</style>
