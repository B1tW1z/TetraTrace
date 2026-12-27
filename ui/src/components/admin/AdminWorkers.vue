<!-- TetraTrace — b1tw1z:3 -->
<!-- Admin > Workers: which workers answer, their queues, busy or idle, and what they run now.
     Built from the celery inspection endpoints (admin only). -->
<template>
  <div class="admin-workers">
    <div class="d-flex align-center flex-wrap ga-3 mb-4">
      <div class="summary text-body-2" role="status">
        <template v-if="loaded">
          <b>{{ sum.answering }}</b> of {{ sum.total }} workers answer ·
          <b>{{ sum.busy }}</b> busy · <b>{{ sum.activeTasks }}</b> task{{ sum.activeTasks === 1 ? "" : "s" }} running ·
          <b>{{ sum.waiting }}</b> waiting
        </template>
        <template v-else-if="loading">Asking the workers…</template>
      </div>
      <v-spacer></v-spacer>
      <span v-if="checkedAt" class="text-caption text-medium-emphasis">Checked {{ formatTime(checkedAt) }}</span>
      <v-btn variant="outlined" class="custom-border-color" prepend-icon="mdi-refresh" :loading="loading" @click="load()"
        >Refresh</v-btn
      >
    </div>

    <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mb-4">
      {{ error }}
      <template #append>
        <v-btn variant="text" size="small" @click="load()">Try again</v-btn>
      </template>
    </v-alert>
    <v-alert v-else-if="partial.length" type="warning" variant="tonal" density="compact" class="mb-4"
      >Some answers are missing ({{ partial.join(", ") }}); the table may be incomplete.</v-alert
    >

    <div class="table-scroll">
      <v-table class="custom-border-color" density="comfortable">
        <thead>
          <tr>
            <th>Worker</th>
            <th>Status</th>
            <th>Running now</th>
            <th class="text-right">Waiting</th>
            <th class="text-right">Done since start</th>
            <th class="text-right">Up</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="w in rows" :key="w.host" :class="{ busy: w.busy, silent: !w.answers }">
            <td>
              <div class="font-weight-medium">{{ w.label }}</div>
              <div class="text-caption text-medium-emphasis mono">{{ w.host }}</div>
            </td>
            <td>
              <v-chip v-if="!w.answers" size="small" color="error" variant="tonal" prepend-icon="mdi-lan-disconnect"
                >No answer</v-chip
              >
              <v-chip v-else-if="w.busy" size="small" color="warning" variant="tonal" prepend-icon="mdi-cog-sync-outline"
                >Busy</v-chip
              >
              <v-chip v-else size="small" color="success" variant="tonal" prepend-icon="mdi-check">Idle</v-chip>
            </td>
            <td>
              <div v-for="t in w.active" :key="t.id" class="task">
                <span class="mono">{{ t.short }}</span>
                <span v-if="t.started" class="text-caption text-medium-emphasis"> since {{ formatTime(t.started) }}</span>
              </div>
              <span v-if="!w.active.length" class="text-medium-emphasis">—</span>
            </td>
            <td class="text-right">{{ w.reserved + w.scheduled || "—" }}</td>
            <td class="text-right">{{ w.processed }}</td>
            <td class="text-right text-no-wrap">{{ uptime(w.uptime) }}</td>
          </tr>
          <tr v-if="loaded && !rows.length">
            <td colspan="6" class="text-medium-emphasis">
              No worker answered. Check that the worker containers are running and connected to Redis.
            </td>
          </tr>
          <tr v-if="!loaded && loading">
            <td colspan="6" class="text-medium-emphasis">Asking the workers…</td>
          </tr>
        </tbody>
      </v-table>
    </div>
    <p class="text-caption text-medium-emphasis mt-3">
      Workers are named after their queue. "Waiting" counts tasks a worker has taken but not started yet;
      tasks still in Redis show on the Metrics page.
    </p>
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import { mergeWorkers, summarize, formatUptime } from "./workers";

const PARTS = {
  ping: "workers/ping",
  stats: "workers/stats",
  active: "tasks/active",
  reserved: "tasks/reserved",
  scheduled: "tasks/scheduled",
  queues: "queues/active",
};

export default {
  name: "AdminWorkers",
  data: () => ({ rows: [], loading: false, loaded: false, error: "", partial: [], checkedAt: null }),
  computed: {
    sum() {
      return summarize(this.rows);
    },
  },
  mounted() {
    this.load();
  },
  methods: {
    async load() {
      this.loading = true;
      this.error = "";
      const names = Object.keys(PARTS);
      const results = await Promise.allSettled(names.map((n) => RestApiClient.getTaskQueue(PARTS[n])));
      const answers = {};
      const failed = [];
      results.forEach((r, i) => {
        if (r.status === "fulfilled") answers[names[i]] = r.value;
        else failed.push(names[i]);
      });
      if (failed.length === names.length) {
        const detail = results[0].reason?.response?.data?.detail;
        this.error = detail ? `The workers could not be asked: ${detail}` : "The workers could not be asked. Is the server running?";
        this.partial = [];
      } else {
        this.rows = mergeWorkers(answers);
        this.partial = failed;
        this.loaded = true;
        this.checkedAt = new Date().toISOString();
      }
      this.loading = false;
    },
    uptime: formatUptime,
    formatTime(value) {
      return this.$filters ? this.$filters.formatTime(value, true) : value;
    },
  },
};
</script>

<style scoped>
.summary b {
  font-weight: 600;
}
tr.busy td {
  background: rgba(var(--v-theme-warning), 0.06);
}
tr.silent td {
  background: rgba(var(--v-theme-error), 0.07);
}
.task + .task {
  margin-top: 2px;
}
.table-scroll {
  overflow-x: auto;
}
.mono {
  font-family: var(--tt-font-mono, ui-monospace, monospace);
}
</style>
