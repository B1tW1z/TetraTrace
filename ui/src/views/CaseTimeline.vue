<!-- TetraTrace — b1tw1z:3 -->
<!-- Case timeline: every dated event the workers reported for a case, merged into one
     list with source and severity filters, a histogram brush and day groups. -->
<template>
  <div class="tl-page">
    <case-header
      :folder-id="folderId"
      :folder="folder"
      :title="folder ? folder.display_name : ''"
      :subtitle="subtitle"
      section="Timeline"
      active="caseTimeline"
    >
      <template #actions>
        <v-btn-toggle
          v-model="view"
          mandatory
          density="comfortable"
          variant="outlined"
          divided
          class="view-toggle"
          aria-label="Timeline view"
        >
          <v-btn value="list" prepend-icon="mdi-format-list-bulleted" height="40">List</v-btn>
          <v-btn value="swimlanes" prepend-icon="mdi-chart-timeline" height="40">Swimlanes</v-btn>
        </v-btn-toggle>
        <v-btn
          variant="outlined"
          class="custom-border-color"
          prepend-icon="mdi-folder-zip-outline"
          height="40"
          title="Evidence, reports, timeline and chain of custody in one ZIP"
          @click="exportZip"
          >Export case ZIP</v-btn
        >
      </template>
    </case-header>

    <v-progress-linear v-if="isLoading" indeterminate color="evidence" class="mt-4" />
    <v-alert v-else-if="error" type="error" variant="tonal" class="mt-4" :text="error" />

    <template v-else>
      <v-alert
        v-if="truncated"
        type="warning"
        variant="tonal"
        density="compact"
        class="mt-4"
        :text="`Showing the first ${events.length} of ${total} events.`"
      />

      <div v-if="!events.length" class="tl-empty">
        <v-icon size="36" color="muted">mdi-timeline-clock-outline</v-icon>
        <p>No dated events yet. Run a workflow on this case's evidence and the timeline fills in.</p>
      </div>

      <template v-else>
        <!-- Filters -->
        <div class="fbar">
          <div class="frows">
            <div class="frow">
              <b>Source</b>
              <button class="tchip" :class="{ on: !selectedSources.size }" @click="selectedSources = new Set()">
                All <span class="n">{{ sourceBase.length }}</span>
              </button>
              <button
                v-for="s in sourceChips"
                :key="s.name"
                class="tchip"
                :class="{ on: selectedSources.has(s.name), zero: !s.count }"
                :aria-pressed="selectedSources.has(s.name)"
                @click="toggleSource(s.name)"
              >
                <v-icon size="16">{{ s.icon }}</v-icon>{{ s.name }} <span class="n">{{ s.count }}</span>
              </button>
            </div>
            <div class="frow">
              <b>Severity</b>
              <button
                v-for="lvl in levels"
                :key="lvl"
                class="tchip sv"
                :class="[`sv-${lvl.toLowerCase()}`, { on: selectedLevels.has(lvl), zero: !levelCounts[lvl] }]"
                :aria-pressed="selectedLevels.has(lvl)"
                @click="toggleLevel(lvl)"
              >
                {{ lvl }} <span class="n">{{ levelCounts[lvl] || 0 }}</span>
              </button>
            </div>
          </div>
          <div class="fside">
            <v-text-field
              v-model="query"
              variant="outlined"
              density="compact"
              placeholder="Filter events, IPs, users, files..."
              prepend-inner-icon="mdi-magnify"
              hide-details
              clearable
              class="tl-search"
            />
            <div class="range" :class="{ set: !!timeWindow }">
              <v-icon size="18">mdi-clock-outline</v-icon>
              <span>{{ rangeLabel }}</span>
              <button v-if="timeWindow" class="clear" aria-label="Clear time window" @click="timeWindow = null">
                <v-icon size="16">mdi-close</v-icon>
              </button>
            </div>
          </div>
        </div>

        <template v-if="view === 'list'">
        <!-- Histogram with brush -->
        <div v-if="histogram.buckets.length" class="hist-wrap">
          <div
            ref="hist"
            class="hist"
            :style="{ gridTemplateColumns: `repeat(${histogram.buckets.length}, minmax(0, 1fr))` }"
            role="group"
            tabindex="0"
            :aria-label="`Event histogram by ${histogram.unit}; drag to pick a time window`"
            @pointerdown="histDown"
            @pointermove="histMove"
            @pointerup="histUp"
            @pointerleave="histUp"
            @keydown.esc="timeWindow = null"
          >
            <div
              v-for="(b, i) in histogram.buckets"
              :key="b.start"
              class="bar"
              :class="{ gap: b.gap, in: inBrush(i) }"
              :title="barTitle(b)"
            >
              <i class="seg other" :style="{ height: pct(b.total - b.CRITICAL - b.HIGH - b.MEDIUM, b) }"></i>
              <i class="seg med" :style="{ height: pct(b.MEDIUM, b) }"></i>
              <i class="seg hot" :style="{ height: pct(b.CRITICAL + b.HIGH, b) }"></i>
            </div>
            <div v-if="brushBox" class="sel" :style="brushBox"></div>
          </div>
          <div class="hax">
            <span v-for="t in axisTicks" :key="t.i" :style="{ left: t.left }">{{ t.label }}</span>
          </div>
          <p class="hint">
            Bars per {{ histogram.unit }} (square-root height, red = HIGH and above), empty stretches skipped (dashed line). Drag across the bars to pick a
            time window.
          </p>
        </div>

        <!-- Day-grouped list -->
        <div class="tl">
          <section v-for="day in days" :key="day.key" class="day-group">
            <div class="day">
              {{ day.title }}
              <span>{{ day.events.length }} of {{ day.all }} shown<template v-if="severityNote"> · {{ severityNote }}</template></span>
            </div>
            <div
              v-for="(e, idx) in day.events"
              :key="day.key + idx"
              class="ev"
              :class="`ev-${e.severity.toLowerCase()}`"
            >
              <time :title="e.approximate ? 'Approximate: the log line has no year, so the year was inferred' : formatFull(e.time)">
                <span v-if="e.approximate" class="approx">~</span>{{ formatClock(e.time) }}
              </time>
              <span class="nd" role="img" :aria-label="e.severity"></span>
              <span class="src" :title="e.source"><v-icon size="16">{{ icon(e.source) }}</v-icon>{{ short(e.source) }}</span>
              <span class="txt">
                <template v-for="(part, pi) in highlight(e.text)" :key="pi"
                  ><mark v-if="part.hit">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template
                >
              </span>
              <severity-tag :level="e.severity" />
              <span class="file" :title="`${e.file || ''} · ${e.workflow || ''}`">{{ e.file || e.workflow }}</span>
            </div>
          </section>

          <div v-if="!visibleCount" class="more">
            Nothing matches these filters.
            <a v-if="hiddenLowInfo" href="#" @click.prevent="showLowInfo">Show LOW and INFO ({{ hiddenLowInfo }})</a>
          </div>
          <div class="more">
            <template v-if="hiddenLowInfo && visibleCount"
              >LOW and INFO hidden ({{ hiddenLowInfo }}) ·
              <a href="#" @click.prevent="showLowInfo">show them</a></template
            >
            <template v-if="limited">
              <span v-if="hiddenLowInfo && visibleCount"> · </span>
              Showing {{ shownLimit }} of {{ windowed.length }} ·
              <a href="#" @click.prevent="shownLimit += 400">show more</a>
            </template>
          </div>
          <p v-if="hasApproximate" class="foot">
            <span class="approx">~</span> approximate: syslog lines carry no year, so the year is inferred.
            Times in {{ zoneShort }}.
          </p>
        </div>
        </template>

        <timeline-swimlanes
          v-else
          :buckets="histogram.buckets"
          :unit="histogram.unit"
          :axis-ticks="axisTicks"
          :brush-box="brushBox"
          :events="windowed"
          :selected="selectedEvent"
          :zone="settings.TimeZone"
          @brush-start="brushStart"
          @brush-move="brushMove"
          @brush-end="brushEnd"
          @select="selectedEvent = $event"
          @filter-source="onlySource"
          @clear-window="timeWindow = null"
        />
      </template>
    </template>
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import { useUserSettings } from "@/composables/useUserSettings";
import { zoneName, shortLabel } from "@/utils/timeZone";
import CaseHeader from "@/components/case/CaseHeader.vue";
import SeverityTag from "@/components/case/SeverityTag.vue";
import TimelineSwimlanes from "@/components/case/TimelineSwimlanes.vue";
import {
  LEVELS,
  bucketEvents,
  bucketLabel,
  countBy,
  downloadUrl,
  filterEvents,
  inZone,
  shortSource,
  sourceIcon,
} from "@/components/case/caseUtils";

const DEFAULT_LEVELS = ["CRITICAL", "HIGH", "MEDIUM"];
const VIEW_KEY = "tetratrace-timeline-view";

function savedView() {
  try {
    return localStorage.getItem(VIEW_KEY) === "swimlanes" ? "swimlanes" : "list";
  } catch (e) {
    return "list";
  }
}

export default {
  name: "CaseTimeline",
  components: { CaseHeader, SeverityTag, TimelineSwimlanes },
  props: {
    folderId: { type: [String, Number], required: true },
  },
  setup() {
    const { settings } = useUserSettings();
    return { settings };
  },
  data() {
    return {
      folder: null,
      view: savedView(),
      selectedEvent: null,
      events: [],
      total: 0,
      truncated: false,
      isLoading: true,
      error: "",
      levels: LEVELS,
      selectedSources: new Set(),
      selectedLevels: new Set(DEFAULT_LEVELS),
      query: "",
      timeWindow: null,
      brush: null,
      shownLimit: 400,
    };
  },
  computed: {
    zoneShort() {
      return shortLabel(this.settings.TimeZone);
    },
    subtitle() {
      if (this.isLoading || this.error) return "";
      const sources = new Set(this.events.map((e) => shortSource(e.source))).size;
      const files = new Set(this.events.map((e) => e.file).filter(Boolean)).size;
      return `${this.total} dated events from ${sources} sources · ${files} reports · times in ${this.zoneShort}`;
    },
    // Facets: each chip row counts the events the other filters let through.
    sourceBase() {
      return filterEvents(this.events, { levels: this.selectedLevels, query: this.query });
    },
    sourceChips() {
      const counts = countBy(this.sourceBase, (e) => shortSource(e.source));
      const all = countBy(this.events, (e) => shortSource(e.source));
      return Object.keys(all)
        .map((name) => ({ name, count: counts[name] || 0, icon: sourceIcon(name) }))
        .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
    },
    levelBase() {
      return filterEvents(this.events, { sources: this.selectedSources, query: this.query });
    },
    levelCounts() {
      return countBy(this.levelBase, (e) => e.severity);
    },
    filtered() {
      return filterEvents(this.events, {
        sources: this.selectedSources,
        levels: this.selectedLevels,
        query: this.query,
      });
    },
    windowed() {
      if (!this.timeWindow) return this.filtered;
      return filterEvents(this.filtered, { window: this.timeWindow });
    },
    visibleCount() {
      return this.windowed.length;
    },
    limited() {
      return this.windowed.length > this.shownLimit;
    },
    hiddenLowInfo() {
      const hidden = ["LOW", "INFO"].filter((l) => !this.selectedLevels.has(l));
      return hidden.reduce((sum, l) => sum + (this.levelCounts[l] || 0), 0);
    },
    severityNote() {
      const on = LEVELS.filter((l) => this.selectedLevels.has(l));
      if (on.length === LEVELS.length) return "";
      const idx = LEVELS.indexOf(on[on.length - 1]);
      if (on.length && on.every((l, i) => l === LEVELS[i])) return `${LEVELS[idx]} and above`;
      return on.join(", ") || "no severities";
    },
    histogram() {
      // List: every severity (the severe share is stacked in red, as in the mock); swimlanes: the filters.
      return bucketEvents(this.view === "list" ? this.levelBase : this.filtered, this.settings.TimeZone);
    },
    maxBucket() {
      return Math.max(1, ...this.histogram.buckets.map((b) => b.total));
    },
    axisTicks() {
      const buckets = this.histogram.buckets;
      const n = buckets.length;
      if (!n) return [];
      const picks = n <= 5 ? buckets.map((_, i) => i) : [0, Math.round(n / 4), Math.round(n / 2), Math.round((3 * n) / 4), n - 1];
      const withYear = buckets[0].label.year() !== buckets[n - 1].label.year();
      return [...new Set(picks)].map((i) => ({
        i,
        left: `${((i + 0.5) / n) * 100}%`,
        label: bucketLabel(buckets[i], this.histogram.unit, withYear),
      }));
    },
    brushRange() {
      // Bucket indexes covered by the active drag, else by the chosen window.
      const buckets = this.histogram.buckets;
      if (this.brush) return [Math.min(this.brush.a, this.brush.b), Math.max(this.brush.a, this.brush.b)];
      if (!this.timeWindow || !buckets.length) return null;
      const idx = buckets.map((b, i) => (b.end > this.timeWindow[0] && b.start < this.timeWindow[1] ? i : -1)).filter((i) => i >= 0);
      return idx.length ? [idx[0], idx[idx.length - 1]] : null;
    },
    brushBox() {
      const r = this.brushRange;
      const n = this.histogram.buckets.length;
      if (!r || !n) return null;
      return { left: `${(r[0] / n) * 100}%`, width: `${((r[1] - r[0] + 1) / n) * 100}%` };
    },
    rangeLabel() {
      const fmt = (ms) => inZone(new Date(ms).toISOString(), this.settings.TimeZone).format("D MMM YYYY HH:mm");
      if (this.timeWindow) return `${fmt(this.timeWindow[0])} → ${fmt(this.timeWindow[1])} ${this.zoneShort}`;
      const list = this.filtered;
      if (!list.length) return "No events";
      return `${fmt(Date.parse(list[0].time))} → ${fmt(Date.parse(list[list.length - 1].time))} ${this.zoneShort}`;
    },
    hasApproximate() {
      return this.windowed.some((e) => e.approximate);
    },
    dayAll() {
      // Events per day before the severity filter, for "N of M shown".
      const base = filterEvents(this.levelBase, { window: this.timeWindow });
      return countBy(base, (e) => this.dayKey(e.time));
    },
    days() {
      const groups = [];
      let current = null;
      for (const e of this.windowed.slice(0, this.shownLimit)) {
        const key = this.dayKey(e.time);
        if (!current || current.key !== key) {
          current = {
            key,
            title: inZone(e.time, this.settings.TimeZone).format("ddd D MMM YYYY"),
            all: this.dayAll[key] || 0,
            events: [],
          };
          groups.push(current);
        }
        current.events.push(e);
      }
      return groups;
    },
  },
  watch: {
    folderId() {
      this.load();
    },
    view(next) {
      try {
        localStorage.setItem(VIEW_KEY, next);
      } catch (e) {
        // storage unavailable: keep the choice for this visit only
      }
    },
    query() {
      this.shownLimit = 400;
    },
  },
  mounted() {
    this.load();
  },
  methods: {
    async load() {
      this.isLoading = true;
      this.error = "";
      this.timeWindow = null;
      RestApiClient.getFolder(this.folderId)
        .then((folder) => (this.folder = folder))
        .catch(() => {});
      try {
        const data = await RestApiClient.getCaseTimeline(this.folderId);
        this.events = data.events || [];
        this.total = data.total ?? this.events.length;
        this.truncated = !!data.truncated;
        this.selectedEvent =
          this.events.find((e) => e.severity === "CRITICAL") || this.events.find((e) => e.severity === "HIGH") || null;
      } catch (err) {
        const status = err?.response?.status;
        this.error =
          status === 403
            ? "You don't have access to this case."
            : `Could not load the timeline${status ? ` (HTTP ${status})` : ""}.`;
      } finally {
        this.isLoading = false;
      }
    },
    exportZip() {
      downloadUrl(RestApiClient.caseExportUrl(this.folderId, zoneName(this.settings.TimeZone)));
    },
    toggleSource(name) {
      const next = new Set(this.selectedSources);
      next.has(name) ? next.delete(name) : next.add(name);
      this.selectedSources = next;
      this.shownLimit = 400;
    },
    toggleLevel(level) {
      const next = new Set(this.selectedLevels);
      next.has(level) ? next.delete(level) : next.add(level);
      this.selectedLevels = next;
      this.shownLimit = 400;
    },
    showLowInfo() {
      this.selectedLevels = new Set([...this.selectedLevels, "LOW", "INFO"]);
    },
    dayKey(time) {
      return inZone(time, this.settings.TimeZone).format("YYYY-MM-DD");
    },
    formatClock(time) {
      return inZone(time, this.settings.TimeZone).format("HH:mm:ss");
    },
    formatFull(time) {
      return `${inZone(time, this.settings.TimeZone).format("YYYY-MM-DD HH:mm:ss")} ${this.zoneShort}`;
    },
    short: shortSource,
    icon: sourceIcon,
    pct(count, bucket) {
      // Square-root scale so a quiet hour next to a 300-alert burst still shows.
      if (!bucket.total) return "0%";
      const height = Math.sqrt(bucket.total) / Math.sqrt(this.maxBucket);
      return `${(count / bucket.total) * height * 100}%`;
    },
    barTitle(b) {
      const parts = LEVELS.filter((l) => b[l]).map((l) => `${b[l]} ${l}`);
      return `${bucketLabel(b, this.histogram.unit)}: ${b.total} ${b.total === 1 ? "event" : "events"} (${parts.join(", ")})`;
    },
    highlight(text) {
      const q = (this.query || "").trim();
      if (!q) return [{ text, hit: false }];
      const out = [];
      const lower = text.toLowerCase();
      const needle = q.toLowerCase();
      let from = 0;
      let at = lower.indexOf(needle);
      while (at >= 0) {
        if (at > from) out.push({ text: text.slice(from, at), hit: false });
        out.push({ text: text.slice(at, at + q.length), hit: true });
        from = at + q.length;
        at = lower.indexOf(needle, from);
      }
      if (from < text.length) out.push({ text: text.slice(from), hit: false });
      return out;
    },
    inBrush(i) {
      const r = this.brushRange;
      return !!r && i >= r[0] && i <= r[1];
    },
    indexAt(event) {
      const el = this.$refs.hist;
      const n = this.histogram.buckets.length;
      if (!el || !n) return 0;
      const rect = el.getBoundingClientRect();
      if (!rect.width) return 0;
      const x = Math.min(Math.max(event.clientX - rect.left, 0), rect.width - 1);
      return Math.min(n - 1, Math.floor((x / rect.width) * n));
    },
    histDown(event) {
      event.currentTarget.setPointerCapture?.(event.pointerId);
      this.brushStart(this.indexAt(event));
    },
    histMove(event) {
      if (this.brush) this.brushMove(this.indexAt(event));
    },
    histUp() {
      this.brushEnd();
    },
    brushStart(i) {
      this.brush = { a: i, b: i };
    },
    brushMove(i) {
      if (this.brush) this.brush = { ...this.brush, b: i };
    },
    brushEnd() {
      if (!this.brush) return;
      const buckets = this.histogram.buckets;
      const lo = Math.min(this.brush.a, this.brush.b);
      const hi = Math.max(this.brush.a, this.brush.b);
      this.brush = null;
      if (!buckets[lo] || !buckets[hi]) return;
      const next = [buckets[lo].start, buckets[hi].end];
      // Clicking the window that is already chosen clears it.
      if (this.timeWindow && this.timeWindow[0] === next[0] && this.timeWindow[1] === next[1]) this.timeWindow = null;
      else this.timeWindow = next;
      this.shownLimit = 400;
    },
    onlySource(name) {
      this.selectedSources = new Set([name]);
      this.shownLimit = 400;
    },
  },
};
</script>

<style scoped>
.view-toggle {
  border-color: rgb(var(--v-theme-custom-border-color)) !important;
}
.tl-page {
  padding-bottom: 32px;
}
.tl-empty {
  margin-top: 48px;
  text-align: center;
  color: rgb(var(--v-theme-muted));
}
.tl-empty p {
  margin-top: 8px;
}
.fbar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 14px 24px;
  padding: 16px 0;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  align-items: start;
}
.frows {
  display: grid;
  gap: 12px;
}
.frow {
  display: flex;
  gap: 6px;
  align-items: center;
  flex-wrap: wrap;
}
.frow > b {
  font: 600 11px var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: rgb(var(--v-theme-muted));
  width: 72px;
}
.tchip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  padding: 0 12px;
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  border-radius: 2px;
  background: transparent;
  color: rgb(var(--v-theme-on-background));
  font-size: 13.5px;
  cursor: pointer;
  white-space: nowrap;
}
.tchip.zero:not(.on) {
  /* empty filters read as empty by their dashed border, not by faded (unreadable) text */
  border-style: dashed;
}
.tchip.sv.zero.on {
  border-style: dashed;
}
.tchip:hover {
  background: rgb(var(--v-theme-custom-hover-color));
}
.tchip:focus-visible {
  outline: 2px solid rgb(var(--v-theme-evidence));
  outline-offset: 2px;
}
.tchip .n {
  font: 500 11.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.tchip.on {
  background: rgb(var(--v-theme-on-background));
  color: rgb(var(--v-theme-background));
  border-color: rgb(var(--v-theme-on-background));
}
.tchip.on .n {
  color: inherit;
}
.tchip.sv {
  border-width: 1.5px;
  font-family: var(--tt-font-mono);
  font-size: 12.5px;
  letter-spacing: 0.04em;
}
.tchip.sv-critical,
.tchip.sv-high {
  border-color: rgb(var(--v-theme-error));
  color: rgb(var(--v-theme-error));
}
.tchip.sv-critical.on,
.tchip.sv-high.on {
  /* custody red with white text: readable in light and dark (WCAG AA) */
  background: #c8102e;
  border-color: #c8102e;
  color: #ffffff;
}
.tchip.sv-medium {
  border-color: rgb(var(--v-theme-warning));
  color: rgb(var(--v-theme-warning));
}
.tchip.sv-medium.on {
  background: rgb(var(--v-theme-warning));
  color: rgb(var(--v-theme-on-warning));
}
.fside {
  display: grid;
  gap: 10px;
  width: 400px;
}
.range {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  padding: 0 8px 0 12px;
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  font: 500 12.5px var(--tt-font-mono);
}
.range.set {
  border-color: rgb(var(--v-theme-evidence));
}
.range span {
  flex: 1;
}
.range .clear {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  cursor: pointer;
}
.range .clear:hover {
  background: rgb(var(--v-theme-custom-hover-color));
}
.hist-wrap {
  margin-top: 16px;
}
.hist {
  position: relative;
  display: grid;
  gap: 2px;
  height: 72px;
  align-items: end;
  cursor: crosshair;
  user-select: none;
  touch-action: none;
}
.hist:focus-visible {
  outline: 2px solid rgb(var(--v-theme-evidence));
  outline-offset: 4px;
}
.bar {
  height: 100%;
  display: flex;
  flex-direction: column-reverse;
  justify-content: flex-start;
  min-width: 0;
  position: relative;
}
.bar::after {
  /* baseline so empty-looking buckets still read as buckets */
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 2px;
  background: rgba(var(--v-theme-muted), 0.35);
}
.bar.gap {
  border-left: 1px dashed rgba(var(--v-theme-muted), 0.7);
  padding-left: 1px;
}
.seg {
  display: block;
  width: 100%;
  flex: none;
}
.seg.other {
  background: rgba(var(--v-theme-muted), 0.45);
}
.seg.med {
  background: rgb(var(--v-theme-warning));
}
.seg.hot {
  background: rgb(var(--v-theme-error));
}
.bar:hover .seg {
  filter: brightness(1.15);
}
.sel {
  position: absolute;
  top: -4px;
  bottom: -4px;
  border: 1.5px solid rgb(var(--v-theme-on-background));
  background: rgba(var(--v-theme-evidence), 0.16);
  pointer-events: none;
}
.hax {
  position: relative;
  height: 18px;
  margin-top: 6px;
  font: 11.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.hax span {
  position: absolute;
  transform: translateX(-50%);
  white-space: nowrap;
}
.hax span:first-child {
  transform: none;
  left: 0 !important;
}
.hax span:last-child {
  transform: none;
  left: auto !important;
  right: 0;
}
.hint {
  margin-top: 4px;
  font-size: 12px;
  color: rgb(var(--v-theme-muted));
}
.tl {
  margin-top: 8px;
}
.day {
  position: sticky;
  top: 64px;
  z-index: 1;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 10px 0;
  margin-top: 14px;
  font: 600 13px var(--tt-font-mono);
  border-bottom: 2px solid rgb(var(--v-theme-on-background));
  background: rgb(var(--v-theme-background));
}
.day span {
  font-weight: 400;
  color: rgb(var(--v-theme-muted));
}
.ev {
  display: grid;
  grid-template-columns: 96px 18px 170px minmax(0, 1fr) 84px minmax(0, 260px);
  gap: 12px;
  align-items: center;
  padding: 9px 8px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  font-size: 14px;
}
.ev:hover {
  background: rgb(var(--v-theme-custom-hover-color));
}
.ev time {
  font: 500 13px var(--tt-font-mono);
  white-space: nowrap;
}
.approx {
  color: rgb(var(--v-theme-warning));
  font-weight: 600;
  margin-right: 1px;
}
.nd {
  width: 10px;
  height: 10px;
  justify-self: center;
  background: rgba(var(--v-theme-muted), 0.55);
}
.ev-critical .nd,
.ev-high .nd {
  background: rgb(var(--v-theme-error));
}
.ev-medium .nd {
  background: rgb(var(--v-theme-warning));
}
.ev-low .nd {
  background: rgb(var(--v-theme-info));
}
.src {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font: 500 12.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.src .v-icon {
  color: rgb(var(--v-theme-on-background));
}
.txt {
  min-width: 0;
  overflow-wrap: anywhere;
}
.ev-critical .txt,
.ev-high .txt {
  font-weight: 500;
}
.file {
  font: 12.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  text-decoration: underline;
  text-underline-offset: 2px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.more {
  font-size: 13.5px;
  color: rgb(var(--v-theme-muted));
  padding: 12px 0 0;
}
.more a,
.foot a {
  color: rgb(var(--v-theme-on-background));
}
.foot {
  margin-top: 8px;
  font: 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
@media (max-width: 1100px) {
  .fbar {
    grid-template-columns: 1fr;
  }
  .ev {
    grid-template-columns: 80px 14px minmax(0, 1fr) 84px;
  }
  .ev .src,
  .ev .file {
    display: none;
  }
}
</style>
