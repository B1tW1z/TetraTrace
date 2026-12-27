<!-- TetraTrace — b1tw1z:3 -->
<!-- Home dashboard: a triage desk with counters, open cases and their verdicts,
     the flagged findings queue, worker health and recent activity. -->
<template>
  <div class="dash">
    <div class="ph">
      <div>
        <h1>Home</h1>
        <p class="hello">
          {{ userName }} · {{ plural(totals.running, "task") }} running · {{ plural(cases.length, "open case") }}
        </p>
      </div>
      <div class="acts">
        <v-btn
          variant="outlined"
          class="custom-border-color"
          height="40"
          prepend-icon="mdi-refresh"
          :loading="isLoading"
          @click="load"
          >Refresh</v-btn
        >
        <v-btn v-if="canWrite" color="evidence" variant="flat" height="40" prepend-icon="mdi-plus" @click="$emit('new-case')"
          >New case</v-btn
        >
      </div>
    </div>

    <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mb-4" :text="error" />

    <!-- Counters -->
    <div class="kpis">
      <div class="kpi">
        <small>Open cases</small>
        <b>{{ cases.length }}</b>
        <span>{{ updatedToday }} updated today</span>
      </div>
      <div class="kpi" :class="{ hot: flagged.length }">
        <small>Flagged findings</small>
        <b>{{ flagged.length }}</b>
        <span>{{ flaggedBreakdown || "nothing at HIGH or above" }}</span>
        <div v-if="flagged.length" class="mix" aria-hidden="true">
          <i
            v-for="part in flaggedMix"
            :key="part.level"
            :class="`mix-${part.level.toLowerCase()}`"
            :style="{ flex: part.count }"
          ></i>
        </div>
      </div>
      <div class="kpi">
        <small>Tasks running</small>
        <b>{{ totals.running }}</b>
        <span>{{ totals.tasks - totals.running }} of {{ plural(totals.tasks, "task") }} done · {{ totals.failed }} failed</span>
        <div class="mix" aria-hidden="true">
          <i class="mix-done" :style="{ flex: Math.max(totals.tasks - totals.running, 0) }"></i>
          <i class="mix-rest" :style="{ flex: totals.running }"></i>
        </div>
      </div>
      <div class="kpi">
        <small>Workers ready</small>
        <b>{{ workersReady }}<em>/{{ workers.length }}</em></b>
        <span>{{ workersDown ? `${workersDown} not answering` : workers.length ? "all answering" : "no workers found" }}</span>
      </div>
    </div>

    <div class="grid">
      <!-- Open cases -->
      <section class="card">
        <header class="ch">
          <h2>Open cases</h2>
          <a href="#all-cases" @click.prevent="scrollToAll">All cases →</a>
        </header>
        <table>
          <thead>
            <tr>
              <th>Case</th>
              <th>Last activity</th>
              <th class="r">Workflows</th>
              <th>Verdict</th>
              <th class="r"><span class="vh">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in cases" :key="c.id">
              <td class="case-name">
                <router-link :to="{ name: 'folder', params: { folderId: String(c.id) } }">
                  <v-icon size="18">mdi-folder-outline</v-icon>{{ c.name }}
                </router-link>
              </td>
              <td class="mono-s">{{ when(c.last_activity) }}</td>
              <td class="r mono-s">{{ c.workflows }}</td>
              <td>
                <div class="vd">
                  <span v-if="!c.workflows" class="cnt">no workflows yet</span>
                  <template v-else>
                    <verdict-stamp v-if="verdict(c)" v-bind="verdict(c)" class="ma-0" />
                    <span v-else class="running"><v-progress-circular indeterminate size="12" width="2" /> running</span>
                    <span class="cnt">{{ caseCounts(c) }}</span>
                  </template>
                </div>
              </td>
              <td class="r">
                <div class="rowact">
                  <v-btn
                    icon="mdi-timeline-clock-outline"
                    size="small"
                    variant="text"
                    :to="{ name: 'caseTimeline', params: { folderId: String(c.id) } }"
                    :aria-label="`Timeline of ${c.name}`"
                    title="Case timeline"
                  />
                  <v-btn
                    icon="mdi-folder-zip-outline"
                    size="small"
                    variant="text"
                    :aria-label="`Export ${c.name} as ZIP`"
                    title="Export case ZIP"
                    @click="exportCase(c)"
                  />
                </div>
              </td>
            </tr>
            <tr v-if="!cases.length && !isLoading">
              <td colspan="5" class="empty">{{ canWrite ? "No cases yet. Press New case, then upload evidence." : "No cases shared with you yet." }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- Flagged findings -->
      <section class="card">
        <header class="ch">
          <h2>Flagged findings</h2>
          <a v-if="flagged.length > FLAGGED_SHOWN" href="#" @click.prevent="showAllFlagged = !showAllFlagged">{{
            showAllFlagged ? "Show fewer" : `All ${flagged.length} →`
          }}</a>
          <span v-else class="ch-note">{{ flagged.length }}</span>
        </header>
        <ul class="fl">
          <li v-for="(f, i) in shownFlagged" :key="i">
            <severity-tag :level="level(f.priority)" />
            <router-link :to="{ name: 'folder', params: { folderId: String(f.folder_id) } }" class="fl-main">
              <span class="fl-sum">{{ shortTask(f.task) }}: {{ f.summary }}</span>
              <small>{{ f.workflow }} · {{ f.case }}</small>
            </router-link>
          </li>
          <li v-if="!flagged.length && !isLoading" class="empty">Nothing at HIGH or above. Good.</li>
        </ul>
      </section>
    </div>

    <div class="grid grid-2">
      <!-- Worker health -->
      <section class="card">
        <header class="ch">
          <h2>Worker health</h2>
          <div class="legend">
            <span><i class="dot" aria-hidden="true"></i>ready</span>
            <span><i class="dot off" aria-hidden="true"></i>not answering</span>
          </div>
        </header>
        <div class="wh">
          <div v-for="w in workers" :key="w.name" :title="`${w.name}: ${w.ok ? 'ready' : 'not answering'}`">
            <v-icon size="18">mdi-cube-outline</v-icon>
            <b>{{ workerLabel(w.name) }}</b>
            <i class="dot" role="img" :class="{ off: !w.ok }" :aria-label="w.ok ? 'ready' : 'not answering'"></i>
          </div>
          <p v-if="!workers.length && !isLoading" class="empty">No workers answered. Check the broker.</p>
        </div>
      </section>

      <!-- Recent activity -->
      <section class="card">
        <header class="ch">
          <h2>Recent activity</h2>
          <span class="ch-note">latest task results</span>
        </header>
        <ul class="act">
          <li v-for="(r, i) in recent" :key="i">
            <time>{{ full(r.time) }}</time>
            <severity-tag :level="level(r.priority)" />
            <router-link :to="{ name: 'folder', params: { folderId: String(r.folder_id) } }">
              <span class="act-line">{{ shortTask(r.task) }} <code>{{ r.workflow }}</code></span>
              <small>{{ r.case }} · {{ statusWord(r.status) }}</small>
            </router-link>
          </li>
          <li v-if="!recent.length && !isLoading" class="empty">No task results yet.</li>
        </ul>
      </section>
    </div>

    <!-- The API: size, largest categories, links to the list and to keys -->
    <api-dashboard-card class="mt-5" />
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import { useUserSettings } from "@/composables/useUserSettings";
import { useUserStore } from "@/stores/user";
import { formatInZone, zoneName } from "@/utils/timeZone";
import VerdictStamp from "@/components/VerdictStamp.vue";
import ApiDashboardCard from "@/components/apidocs/ApiDashboardCard.vue";
import SeverityTag from "@/components/case/SeverityTag.vue";
import { caseVerdict, downloadUrl, priorityLevel, shortTask, shortWhen } from "@/components/case/caseUtils";
import { plural } from "@/components/case/taskControl";
import { canWritePlatform } from "@/components/case/roles";
import dayjs from "dayjs";

export default {
  name: "HomeDashboard",
  components: { VerdictStamp, SeverityTag, ApiDashboardCard },
  emits: ["new-case"],
  setup() {
    const { settings } = useUserSettings();
    return { settings };
  },
  data() {
    return {
      isLoading: true,
      error: "",
      data: null,
      userStore: useUserStore(),
      showAllFlagged: false,
      FLAGGED_SHOWN: 6,
    };
  },
  computed: {
    cases() {
      return this.data?.cases || [];
    },
    flagged() {
      return this.data?.flagged || [];
    },
    shownFlagged() {
      return this.showAllFlagged ? this.flagged : this.flagged.slice(0, this.FLAGGED_SHOWN);
    },
    recent() {
      return this.data?.recent || [];
    },
    totals() {
      return this.data?.totals || { workflows: 0, tasks: 0, running: 0, failed: 0 };
    },
    workers() {
      return this.data?.workers || [];
    },
    workersReady() {
      return this.workers.filter((w) => w.ok).length;
    },
    workersDown() {
      return this.workers.length - this.workersReady;
    },
    // Viewers and auditors are read-only: no New case button (the server would answer 403).
    canWrite() {
      return canWritePlatform(this.userStore?.user);
    },
    userName() {
      const u = this.userStore?.user;
      return u?.username || u?.display_name || "signed in";
    },
    updatedToday() {
      const zone = zoneName(this.settings.TimeZone);
      const today = dayjs().tz(zone).format("YYYY-MM-DD");
      return this.cases.filter((c) => c.last_activity && dayjs.utc(c.last_activity).tz(zone).format("YYYY-MM-DD") === today).length;
    },
    flaggedMix() {
      const counts = {};
      for (const f of this.flagged) {
        const l = priorityLevel(f.priority);
        counts[l] = (counts[l] || 0) + 1;
      }
      return ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
        .filter((l) => counts[l])
        .map((l) => ({ level: l, count: counts[l] }));
    },
    flaggedBreakdown() {
      return this.flaggedMix.map((p) => `${p.count} ${p.level.toLowerCase()}`).join(" · ");
    },
  },
  mounted() {
    this.load();
  },
  methods: {
    async load() {
      this.isLoading = true;
      this.error = "";
      try {
        this.data = await RestApiClient.getDashboard();
      } catch (err) {
        const status = err?.response?.status;
        this.error = `Could not load the dashboard${status ? ` (HTTP ${status})` : ""}.`;
      } finally {
        this.isLoading = false;
      }
    },
    level: priorityLevel,
    shortTask,
    verdict: caseVerdict,
    when(value) {
      return shortWhen(value, this.settings.TimeZone);
    },
    full(value) {
      return formatInZone(value, this.settings.TimeZone);
    },
    plural,
    // "openrelik-worker-bulkextractor" -> "bulkextractor": the shared prefix only cost room.
    workerLabel(name) {
      return String(name || "").replace(/^(openrelik|tetratrace)-worker-/, "");
    },
    caseCounts(c) {
      const parts = [plural(c.tasks, "task")];
      if (c.failed) parts.push(`${c.failed} failed`);
      if (c.running) parts.push(`${c.running} running`);
      return parts.join(" · ");
    },
    statusWord(status) {
      return { SUCCESS: "done", FAILURE: "failed", PROGRESS: "running", PENDING: "queued" }[status] || String(status || "").toLowerCase();
    },
    exportCase(c) {
      downloadUrl(RestApiClient.caseExportUrl(c.id, zoneName(this.settings.TimeZone)));
    },
    scrollToAll() {
      document.getElementById("all-cases")?.scrollIntoView({ behavior: "smooth", block: "start" });
    },
  },
};
</script>

<style scoped>
.dash {
  margin-bottom: 28px;
}
.ph {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  margin: 4px 0 20px;
}
.ph h1 {
  font-size: 28px;
  font-weight: 700;
  letter-spacing: -0.01em;
  line-height: 1.2;
}
.hello {
  font: 500 13px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  margin-top: 4px;
}
.acts {
  display: flex;
  gap: 8px;
}
.card,
.kpis {
  background: rgb(var(--v-theme-surface));
  border: 1px solid rgb(var(--v-theme-custom-border-color));
}
.kpis {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.kpi {
  padding: 18px 20px;
  border-right: 1px solid rgb(var(--v-theme-custom-border-color));
}
.kpi:last-child {
  border-right: 0;
}
.kpi small {
  display: block;
  font: 500 12px var(--tt-font-mono);
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: rgb(var(--v-theme-muted));
}
.kpi b {
  display: block;
  font: 700 40px/1.1 var(--tt-font-sans);
  letter-spacing: -0.02em;
  margin-top: 6px;
}
.kpi b em {
  font-style: normal;
  font-size: 20px;
  color: rgb(var(--v-theme-muted));
}
.kpi span {
  font-size: 13px;
  color: rgb(var(--v-theme-muted));
}
.kpi.hot {
  box-shadow: inset 0 3px 0 rgb(var(--v-theme-error));
}
.kpi.hot b {
  color: rgb(var(--v-theme-error));
}
.mix {
  display: flex;
  gap: 2px;
  height: 6px;
  margin-top: 10px;
}
.mix i {
  display: block;
  height: 100%;
}
.mix-critical {
  background: rgb(var(--v-theme-error));
}
.mix-high {
  background: rgba(var(--v-theme-error), 0.55);
}
.mix-medium {
  background: rgb(var(--v-theme-warning));
}
.mix-low,
.mix-info,
.mix-rest {
  background: rgba(var(--v-theme-muted), 0.35);
}
.mix-done {
  background: rgb(var(--v-theme-success));
}
.grid {
  display: grid;
  grid-template-columns: minmax(0, 1.65fr) minmax(0, 1fr);
  gap: 20px;
  margin-top: 20px;
  align-items: start;
}
.grid-2 {
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
}
.ch {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
}
.ch h2 {
  font-size: 16px;
  font-weight: 600;
}
.ch a,
.ch-note {
  font-size: 13px;
  color: rgb(var(--v-theme-muted));
  text-decoration: none;
}
.ch a:hover {
  color: rgb(var(--v-theme-on-surface));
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
  padding: 10px 18px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  white-space: nowrap;
}
td {
  padding: 10px 18px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  white-space: nowrap;
}
tbody tr:last-child td {
  border-bottom: 0;
}
tbody tr:hover td {
  background: rgb(var(--v-theme-custom-hover-color));
}
.r {
  text-align: right;
}
.vh {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
}
.case-name a {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  color: rgb(var(--v-theme-on-surface));
  text-decoration: none;
  white-space: normal;
}
.case-name a:hover {
  text-decoration: underline;
}
.case-name .v-icon {
  color: rgb(var(--v-theme-muted));
}
.mono-s {
  font: 13px var(--tt-font-mono);
}
.vd {
  display: flex;
  align-items: center;
  gap: 10px;
}
.cnt,
.running {
  font: 500 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.running {
  display: inline-flex;
  gap: 6px;
  align-items: center;
}
.rowact {
  display: flex;
  justify-content: flex-end;
  gap: 2px;
}
.empty {
  color: rgb(var(--v-theme-muted));
  font-size: 13.5px;
  padding: 14px 18px;
}
.fl,
.act {
  list-style: none;
  margin: 0;
  padding: 0;
}
.fl li {
  display: grid;
  grid-template-columns: 82px minmax(0, 1fr);
  gap: 12px;
  padding: 12px 18px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  align-items: start;
}
.fl li:last-child,
.act li:last-child {
  border-bottom: 0;
}
.fl-main {
  display: grid;
  gap: 2px;
  color: rgb(var(--v-theme-on-surface));
  text-decoration: none;
  font-size: 14px;
  min-width: 0;
}
.fl-main:hover .fl-sum {
  text-decoration: underline;
}
.fl-main small,
.act small {
  font: 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.wh {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.wh div {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 14px;
  border-right: 1px solid rgb(var(--v-theme-custom-border-color));
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  font-size: 13px;
  min-width: 0;
}
.wh div:nth-child(3n) {
  border-right: 0;
}
.wh .v-icon {
  color: rgb(var(--v-theme-muted));
}
.wh b {
  flex: 1;
  min-width: 0;
  font: 500 12.5px var(--tt-font-mono);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dot {
  width: 8px;
  height: 8px;
  display: inline-block;
  flex: none;
  background: rgb(var(--v-theme-success));
}
.dot.off {
  background: transparent;
  border: 1.5px solid rgb(var(--v-theme-error));
}
.legend {
  display: flex;
  gap: 14px;
  font: 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.legend span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.act li {
  display: grid;
  grid-template-columns: 150px 82px minmax(0, 1fr);
  gap: 12px;
  padding: 10px 18px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  font-size: 14px;
  align-items: center;
}
.act time {
  font: 12.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.act a {
  display: grid;
  min-width: 0;
  color: rgb(var(--v-theme-on-surface));
  text-decoration: none;
}
.act a:hover {
  text-decoration: underline;
}
.act code {
  font-size: 12px;
  color: rgb(var(--v-theme-muted));
}
@media (max-width: 1200px) {
  .grid,
  .grid-2 {
    grid-template-columns: 1fr;
  }
  .kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
