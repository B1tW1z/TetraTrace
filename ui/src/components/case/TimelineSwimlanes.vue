<!-- TetraTrace — b1tw1z:3 -->
<!-- Case timeline, swimlanes view: one lane per source on a shared time axis, events as
     diamonds sized and coloured by severity, clusters collapsed into counts, a brush to
     pick the window, and a table with a detail panel for the selected event. -->
<template>
  <div class="swl">
    <div class="sw" :style="{ '--n': buckets.length }">
      <div class="sw-labels">
        <div class="sw-axis-l">Source</div>
        <button
          v-for="lane in lanes"
          :key="lane.name"
          class="lb"
          :title="`Show only ${lane.name}`"
          @click="$emit('filter-source', lane.name)"
        >
          <v-icon size="18">{{ lane.icon }}</v-icon>
          <span class="nm">{{ lane.name }}</span>
          <small>{{ lane.count }}</small>
        </button>
      </div>
      <div
        class="sw-tracks"
        role="slider"
        tabindex="0"
        :aria-label="`Swimlanes by ${unit}; drag to pick a time window`"
        @pointerdown="down"
        @pointermove="move"
        @pointerup="up"
        @keydown.esc="$emit('clear-window')"
      >
        <div class="sw-axis">
          <span v-for="t in axisTicks" :key="t.i" :style="{ left: t.left }">{{ t.label }}</span>
        </div>
        <div class="sw-body">
          <i v-for="t in axisTicks" :key="'g' + t.i" class="grid" :style="{ left: t.left }"></i>
          <i v-for="g in gaps" :key="'gap' + g" class="gapline" :style="{ left: `${(g / buckets.length) * 100}%` }"></i>
          <div v-if="brushBox" class="brush" :style="brushBox"></div>
          <div v-for="lane in lanes" :key="lane.name" class="tr">
            <button
              v-for="cell in lane.cells"
              :key="cell.i"
              class="mk"
              :class="[
                `mk-${cell.top.toLowerCase()}`,
                { cl: cell.count > 1, sel: isSelected(cell) },
              ]"
              :style="{ left: `${((cell.i + 0.5) / buckets.length) * 100}%` }"
              :title="cellTitle(lane, cell)"
              :aria-label="cellTitle(lane, cell)"
              @pointerdown.stop
              @click.stop="$emit('select', pick(cell))"
            >
              <template v-if="cell.count > 1">×{{ cell.count }}</template>
            </button>
          </div>
        </div>
      </div>
    </div>

    <div class="split">
      <div class="tbl-card">
        <table>
          <thead>
            <tr>
              <th>Time ({{ zoneShort }})</th>
              <th>Source</th>
              <th>Event</th>
              <th>Severity</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(e, idx) in rows"
              :key="idx"
              :class="{ sel: e === selected }"
              tabindex="0"
              @click="$emit('select', e)"
              @keydown.enter="$emit('select', e)"
            >
              <td class="t"><span v-if="e.approximate" class="approx">~</span>{{ when(e.time) }}</td>
              <td class="s">{{ short(e.source) }}</td>
              <td class="x">{{ e.text }}</td>
              <td><severity-tag :level="e.severity" /></td>
            </tr>
            <tr v-if="!rows.length">
              <td colspan="4" class="empty">Nothing matches these filters.</td>
            </tr>
          </tbody>
        </table>
        <div v-if="events.length > limit" class="more">
          Showing {{ limit }} of {{ events.length }} ·
          <a href="#" @click.prevent="limit += 200">show more</a>
        </div>
      </div>

      <aside class="det" aria-live="polite">
        <template v-if="selected">
          <severity-tag :level="selected.severity" />
          <h3>{{ selected.text }}</h3>
          <p class="sub">{{ selected.workflow }}<template v-if="selected.file"> · {{ selected.file }}</template></p>
          <dl>
            <dt>Time</dt>
            <dd>
              {{ full(selected.time) }}
              <span v-if="selected.approximate" class="approx-note">approximate, year inferred</span>
            </dd>
            <dt>Source</dt>
            <dd>{{ selected.source }}</dd>
            <dt>Workflow</dt>
            <dd>{{ selected.workflow || "-" }}</dd>
            <dt>Report</dt>
            <dd>{{ selected.file || "-" }}</dd>
          </dl>
          <div class="acts">
            <v-btn color="evidence" variant="flat" prepend-icon="mdi-filter-outline" @click="$emit('filter-source', short(selected.source))"
              >Only this source</v-btn
            >
            <v-btn variant="outlined" class="custom-border-color" prepend-icon="mdi-content-copy" @click="copy(selected)"
              >Copy event</v-btn
            >
          </div>
        </template>
        <p v-else class="hint">Pick a diamond or a row to see the event here.</p>
      </aside>
    </div>
  </div>
</template>

<script>
import SeverityTag from "./SeverityTag.vue";
import { buildLanes, inZone, severityRank, shortSource } from "./caseUtils";
import { shortLabel } from "@/utils/timeZone";

export default {
  name: "TimelineSwimlanes",
  components: { SeverityTag },
  props: {
    buckets: { type: Array, default: () => [] },
    unit: { type: String, default: "hour" },
    axisTicks: { type: Array, default: () => [] },
    brushBox: { type: Object, default: null },
    events: { type: Array, default: () => [] }, // events inside the window, for the table
    selected: { type: Object, default: null },
    zone: { type: String, default: "UTC" },
  },
  emits: ["brush-start", "brush-move", "brush-end", "select", "filter-source", "clear-window"],
  data: () => ({ limit: 200, dragging: false }),
  computed: {
    lanes() {
      return buildLanes(this.buckets);
    },
    gaps() {
      return this.buckets.map((b, i) => (b.gap ? i : -1)).filter((i) => i > 0);
    },
    rows() {
      return this.events.slice(0, this.limit);
    },
    zoneShort() {
      return shortLabel(this.zone);
    },
    // Events from more than one year: the table names the year (it did not, so
    // 3 Mar 2019 and 3 Mar 2026 looked the same).
    spansYears() {
      if (this.events.length < 2) return false;
      const year = (e) => inZone(e.time, this.zone).year();
      return year(this.events[0]) !== year(this.events[this.events.length - 1]);
    },
  },
  watch: {
    events() {
      this.limit = 200;
    },
  },
  methods: {
    short: shortSource,
    when(time) {
      return inZone(time, this.zone).format(this.spansYears ? "D MMM YYYY HH:mm:ss" : "D MMM HH:mm:ss");
    },
    full(time) {
      return `${inZone(time, this.zone).format("YYYY-MM-DD HH:mm:ss")} ${this.zoneShort}`;
    },
    pick(cell) {
      // The most severe event of a cluster.
      return cell.events.reduce((best, e) => (severityRank(e.severity) > severityRank(best.severity) ? e : best), cell.events[0]);
    },
    isSelected(cell) {
      return !!this.selected && cell.events.includes(this.selected);
    },
    cellTitle(lane, cell) {
      const first = cell.events[0];
      if (cell.count === 1) return `${lane.name} · ${first.severity} · ${this.when(first.time)}: ${first.text}`;
      return `${lane.name} · ${cell.count} events, top ${cell.top}, from ${this.when(first.time)}`;
    },
    indexAt(event) {
      const n = this.buckets.length;
      const rect = event.currentTarget.getBoundingClientRect();
      if (!n || !rect.width) return 0;
      const x = Math.min(Math.max(event.clientX - rect.left, 0), rect.width - 1);
      return Math.min(n - 1, Math.floor((x / rect.width) * n));
    },
    down(event) {
      if (!this.buckets.length) return;
      this.dragging = true;
      event.currentTarget.setPointerCapture?.(event.pointerId);
      this.$emit("brush-start", this.indexAt(event));
    },
    move(event) {
      if (this.dragging) this.$emit("brush-move", this.indexAt(event));
    },
    up() {
      if (!this.dragging) return;
      this.dragging = false;
      this.$emit("brush-end");
    },
    copy(e) {
      const text = `${this.full(e.time)}\t${e.severity}\t${e.source}\t${e.text}\t${e.file || ""}`;
      navigator.clipboard?.writeText(text);
      this.$eventBus?.emit("showSnackbar", { message: "Event copied", color: "success" });
    },
  },
};
</script>

<style scoped>
.sw {
  display: grid;
  grid-template-columns: 190px minmax(0, 1fr);
  margin-top: 18px;
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  background: rgb(var(--v-theme-surface));
}
.sw-labels {
  border-right: 1px solid rgb(var(--v-theme-custom-border-color));
}
.sw-axis-l,
.sw-axis {
  height: 34px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  font: 11.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.sw-axis-l {
  display: flex;
  align-items: center;
  padding: 0 14px;
  text-transform: uppercase;
  letter-spacing: 0.08em;
}
.lb {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  height: 48px;
  padding: 0 14px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  font-size: 14px;
  text-align: left;
  cursor: pointer;
}
.lb:last-child {
  border-bottom: 0;
}
.lb:hover {
  background: rgb(var(--v-theme-custom-hover-color));
}
.lb .v-icon {
  color: rgb(var(--v-theme-muted));
}
.lb .nm {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.lb small {
  font: 11.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.sw-tracks {
  position: relative;
  cursor: crosshair;
  user-select: none;
  touch-action: none;
  min-width: 0;
}
.sw-tracks:focus-visible {
  outline: 2px solid rgb(var(--v-theme-evidence));
  outline-offset: -2px;
}
.sw-axis {
  position: relative;
}
.sw-axis span {
  position: absolute;
  top: 10px;
  transform: translateX(-50%);
  white-space: nowrap;
}
.sw-axis span:first-child {
  transform: none;
  left: 6px !important;
}
.sw-axis span:last-child {
  transform: none;
  left: auto !important;
  right: 6px;
}
.sw-body {
  position: relative;
}
.grid,
.gapline {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 0;
  border-left: 1px solid rgb(var(--v-theme-custom-border-color));
  pointer-events: none;
}
.gapline {
  border-left: 1px dashed rgba(var(--v-theme-muted), 0.6);
}
.brush {
  position: absolute;
  top: 0;
  bottom: 0;
  border-left: 2px solid rgb(var(--v-theme-evidence));
  border-right: 2px solid rgb(var(--v-theme-evidence));
  background: rgba(var(--v-theme-evidence), 0.08);
  pointer-events: none;
}
.tr {
  position: relative;
  height: 48px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
}
.tr:last-child {
  border-bottom: 0;
}
.mk {
  --c: var(--v-theme-muted);
  --s: 8px;
  position: absolute;
  top: 50%;
  width: var(--s);
  height: var(--s);
  margin: calc(var(--s) / -2) 0 0 calc(var(--s) / -2);
  background: rgb(var(--c));
  transform: rotate(45deg);
  cursor: pointer;
  z-index: 1;
}
.mk-critical {
  --c: var(--v-theme-error);
  --s: 14px;
  box-shadow: 0 0 0 3px rgba(var(--v-theme-error), 0.25);
}
.mk-high {
  --c: var(--v-theme-error);
  --s: 12px;
}
.mk-medium {
  --c: var(--v-theme-warning);
  --s: 11px;
}
.mk-low {
  --c: var(--v-theme-info);
  --s: 9px;
}
.mk.cl {
  width: auto;
  height: 18px;
  margin: -9px 0 0 0;
  transform: translateX(-50%);
  padding: 0 5px;
  font: 600 10.5px/18px var(--tt-font-mono);
  color: rgb(var(--v-theme-on-error));
  box-shadow: none;
  white-space: nowrap;
}
.mk-medium.cl,
.mk-low.cl,
.mk-info.cl {
  color: rgb(var(--v-theme-background));
}
.mk.sel {
  outline: 2px solid rgb(var(--v-theme-evidence));
  outline-offset: 3px;
  z-index: 2;
}
.mk:focus-visible {
  outline: 2px solid rgb(var(--v-theme-evidence));
  outline-offset: 3px;
}
.split {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 420px;
  gap: 20px;
  margin-top: 20px;
  align-items: start;
}
.tbl-card,
.det {
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  background: rgb(var(--v-theme-surface));
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}
th {
  text-align: left;
  font-weight: 600;
  font-size: 12.5px;
  color: rgb(var(--v-theme-muted));
  padding: 10px 14px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
}
td {
  padding: 9px 14px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  vertical-align: middle;
}
tbody tr {
  cursor: pointer;
}
tbody tr:hover td {
  background: rgb(var(--v-theme-custom-hover-color));
}
tr.sel td {
  background: rgba(var(--v-theme-evidence), 0.1);
}
tr.sel td:first-child {
  box-shadow: inset 3px 0 0 rgb(var(--v-theme-evidence));
}
td.t {
  font: 500 13px var(--tt-font-mono);
  white-space: nowrap;
}
td.s {
  font: 12.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  white-space: nowrap;
  max-width: 180px;
  overflow: hidden;
  text-overflow: ellipsis;
}
td.x {
  overflow-wrap: anywhere;
}
td.empty {
  color: rgb(var(--v-theme-muted));
  cursor: default;
}
.approx {
  color: rgb(var(--v-theme-warning));
  font-weight: 600;
}
.more {
  padding: 10px 14px;
  font-size: 13.5px;
  color: rgb(var(--v-theme-muted));
}
.more a {
  color: rgb(var(--v-theme-on-surface));
}
.det {
  position: sticky;
  top: 80px;
  padding: 18px;
}
.det h3 {
  font-size: 18px;
  line-height: 1.35;
  margin: 10px 0 4px;
  overflow-wrap: anywhere;
}
.det .sub {
  color: rgb(var(--v-theme-muted));
  font-size: 14px;
}
.det dl {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  gap: 8px 12px;
  margin-top: 14px;
}
.det dt {
  font: 500 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.det dd {
  margin: 0;
  font: 13px var(--tt-font-mono);
  overflow-wrap: anywhere;
}
.approx-note {
  display: block;
  color: rgb(var(--v-theme-warning));
  font-size: 12px;
}
.det .acts {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 16px;
}
.det .hint {
  color: rgb(var(--v-theme-muted));
  font-size: 14px;
}
@media (max-width: 1100px) {
  .split {
    grid-template-columns: 1fr;
  }
}
</style>
