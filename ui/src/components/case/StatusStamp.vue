<!-- TetraTrace — b1tw1z:3 -->
<!-- Rubber-stamp label (same look as VerdictStamp) for custody and verification states. -->
<template>
  <span class="status-stamp" :class="[`tone-${tone}`, { landing: animate }]">{{ label }}</span>
</template>

<script>
export default {
  name: "StatusStamp",
  props: {
    label: { type: String, required: true },
    tone: { type: String, default: "success" }, // success | error | warning | muted
    animate: { type: Boolean, default: false },
  },
};
</script>

<style scoped>
.status-stamp {
  --stamp: var(--v-theme-success);
  display: inline-block;
  padding: 2px 7px;
  border: 2px solid rgb(var(--stamp));
  border-radius: 2px;
  color: rgb(var(--stamp));
  font: 500 11px/1.3 var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  white-space: nowrap;
  vertical-align: middle;
  transform: rotate(-3deg);
}
.tone-error {
  --stamp: var(--v-theme-error);
}
.tone-warning {
  --stamp: var(--v-theme-warning);
}
.tone-muted {
  --stamp: var(--v-theme-muted);
  border-style: dashed;
}
.landing {
  animation: stamp-land 0.55s cubic-bezier(0.2, 0.9, 0.3, 1.25) both;
}
@keyframes stamp-land {
  from {
    transform: scale(1.9) rotate(-14deg);
    opacity: 0;
  }
  70% {
    transform: scale(0.94) rotate(-2deg);
    opacity: 1;
  }
  to {
    transform: scale(1) rotate(-3deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .landing {
    animation: none;
  }
}
</style>
