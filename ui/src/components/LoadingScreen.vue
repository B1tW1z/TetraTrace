<!-- TetraTrace — b1tw1z:3 -->
<!--
  The TetraTrace loader: the logo draws itself in a 1.2 s loop (outer triangle,
  inner edges, then the red vertex pops in), with a yellow bar sweeping under
  the wordmark. Graphite strokes on light, evidence yellow on dark. With
  prefers-reduced-motion the mark is shown complete and only the text changes.

  <LoadingScreen status="Loading workers…" />          block, centred
  <LoadingScreen fullscreen />                          covers the window
  <LoadingScreen inline />                              24 px spinner
-->
<template>
  <span v-if="inline" class="tt-loader-inline" role="status" :aria-label="status">
    <svg
      class="tt-tet"
      viewBox="0 0 32 32"
      :width="size"
      :height="size"
      :style="{ '--sw': size < 40 ? 2.6 : 1.6 }"
      aria-hidden="true"
    >
      <g>
        <path class="o" pathLength="1" d="M16 5.5 27 25.5H5Z" />
        <path class="in" pathLength="1" d="M16 5.5V19.5M5 25.5l11-6 11 6" />
        <circle class="dot" cx="16" cy="19.5" r="2.6" />
      </g>
    </svg>
  </span>
  <div v-else class="tt-loading" :class="{ fullscreen }">
    <svg class="tt-tet big" viewBox="0 0 32 32" aria-hidden="true">
      <g>
        <path class="o" pathLength="1" d="M16 5.5 27 25.5H5Z" />
        <path class="in" pathLength="1" d="M16 5.5V19.5M5 25.5l11-6 11 6" />
        <circle class="dot" cx="16" cy="19.5" r="2.6" />
      </g>
    </svg>
    <div class="wm">TetraTrace</div>
    <div class="sweep" aria-hidden="true"></div>
    <div class="st" role="status">{{ status }}</div>
  </div>
</template>

<script>
export default {
  name: "LoadingScreen",
  props: {
    status: { type: String, default: "Opening case file…" },
    // 24 px inline spinner instead of the block loader.
    inline: { type: Boolean, default: false },
    size: { type: Number, default: 24 },
    // Cover the whole window (boot, slow route changes).
    fullscreen: { type: Boolean, default: false },
  },
};
</script>

<style scoped>
.tt-loading {
  display: grid;
  place-items: center;
  align-content: center;
  gap: 26px;
  min-height: 320px;
  padding: 32px;
  color: rgb(var(--v-theme-on-background));
}
.tt-loading.fullscreen {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: rgb(var(--v-theme-background));
}
.wm {
  font-weight: 700;
  font-size: 28px;
  letter-spacing: -0.01em;
}
.sweep {
  width: 220px;
  height: 2px;
  margin-top: -8px;
  background: rgb(var(--v-theme-custom-border-color));
  position: relative;
  overflow: hidden;
}
.sweep::after {
  content: "";
  position: absolute;
  top: 0;
  bottom: 0;
  width: 40%;
  background: #ffd400;
  animation: tt-sweep 1.2s cubic-bezier(0.6, 0, 0.2, 1) infinite;
}
.st {
  font: 500 13px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  margin-top: -16px;
  text-align: center;
}
.tt-loader-inline {
  display: inline-flex;
  vertical-align: middle;
}

/* The mark: primary is graphite in light and evidence yellow in dark. */
.tt-tet {
  overflow: visible;
}
.tt-tet.big {
  width: 150px;
  height: 150px;
}
.tt-tet .o,
.tt-tet .in {
  fill: none;
  stroke: rgb(var(--v-theme-primary));
  stroke-width: var(--sw, 1.6);
  stroke-linejoin: round;
  stroke-linecap: round;
  stroke-dasharray: 1;
  stroke-dashoffset: 1;
}
.tt-tet .o {
  animation: tt-o 1.2s cubic-bezier(0.6, 0, 0.2, 1) infinite;
}
.tt-tet .in {
  animation: tt-in 1.2s cubic-bezier(0.6, 0, 0.2, 1) infinite;
}
.tt-tet .dot {
  fill: #c8102e;
  transform-box: fill-box;
  transform-origin: center;
  animation: tt-dot 1.2s cubic-bezier(0.3, 1.6, 0.5, 1) infinite;
}
.tt-tet g {
  animation: tt-fade 1.2s linear infinite;
}
@keyframes tt-o {
  0% {
    stroke-dashoffset: 1;
  }
  40%,
  100% {
    stroke-dashoffset: 0;
  }
}
@keyframes tt-in {
  0%,
  30% {
    stroke-dashoffset: 1;
  }
  62%,
  100% {
    stroke-dashoffset: 0;
  }
}
@keyframes tt-dot {
  0%,
  58% {
    transform: scale(0);
  }
  72%,
  100% {
    transform: scale(1);
  }
}
@keyframes tt-fade {
  0%,
  86% {
    opacity: 1;
  }
  100% {
    opacity: 0;
  }
}
@keyframes tt-sweep {
  from {
    transform: translateX(-100%);
  }
  to {
    transform: translateX(250%);
  }
}

@media (prefers-reduced-motion: reduce) {
  .tt-tet .o,
  .tt-tet .in,
  .tt-tet .dot,
  .tt-tet g {
    animation: none;
    stroke-dashoffset: 0;
    transform: none;
  }
  .sweep::after {
    display: none;
  }
}
</style>
