<!-- TetraTrace — b1tw1z:3 -->
<!-- Admin > Maintenance: retention clean-up. Each job first runs as a dry run that
     only reports; running it for real needs that dry run and a confirmation. -->
<template>
  <div class="admin-maint">
    <div class="d-flex align-center flex-wrap ga-3 mb-4">
      <v-select
        v-model="retention"
        :items="retentionItems"
        label="Only items older than"
        density="compact"
        variant="outlined"
        hide-details
        style="max-width: 260px"
        class="retention"
      ></v-select>
      <span class="text-body-2 text-medium-emphasis">Every run, dry or real, is recorded in the audit log.</span>
    </div>

    <v-row>
      <v-col v-for="job in jobs" :key="job.action" cols="12" md="6">
        <v-card variant="outlined" class="custom-border-color pa-4 h-100 job" :data-job="job.action">
          <div class="d-flex align-center ga-2 mb-1">
            <v-icon size="20">{{ job.icon }}</v-icon>
            <span class="font-weight-medium">{{ job.title }}</span>
          </div>
          <p class="text-body-2 text-medium-emphasis mb-4">{{ job.text }}</p>

          <div v-if="results[job.action]" class="result mb-4" :class="{ real: !results[job.action].dry_run }" role="status">
            <div class="text-overline">{{ results[job.action].dry_run ? "Dry run" : "Done" }} · {{ retentionLabel }}</div>
            <div class="text-body-2">{{ describe(job.action, results[job.action]) }}</div>
            <ul v-if="job.action === 'soft-delete-empty-folders' && results[job.action].folders?.length" class="folders">
              <li v-for="f in results[job.action].folders.slice(0, 8)" :key="f.id">
                <span class="mono">#{{ f.id }}</span> {{ f.display_name }}
              </li>
              <li v-if="results[job.action].folders.length > 8" class="text-medium-emphasis">
                and {{ results[job.action].folders.length - 8 }} more
              </li>
            </ul>
            <div v-for="e in results[job.action].errors || []" :key="e" class="text-error text-caption">{{ e }}</div>
          </div>

          <div class="d-flex flex-wrap ga-2">
            <v-btn
              variant="outlined"
              class="custom-border-color dry-btn"
              prepend-icon="mdi-magnify"
              :loading="running === job.action + ':dry'"
              :disabled="!!running"
              @click="run(job.action, true)"
              >Dry run</v-btn
            >
            <v-btn
              color="error"
              variant="flat"
              class="real-btn"
              prepend-icon="mdi-play"
              :disabled="!!running || !canRunForReal(job.action)"
              :title="canRunForReal(job.action) ? '' : 'Run a dry run first; it must find something to do.'"
              @click="confirm = job"
              >Run for real</v-btn
            >
          </div>
        </v-card>
      </v-col>
    </v-row>

    <v-dialog :model-value="!!confirm" width="460" @update:model-value="(v) => !v && (confirm = null)">
      <v-card v-if="confirm" class="pa-2">
        <v-card-title>{{ confirm.title }}?</v-card-title>
        <v-card-text>
          {{ describe(confirm.action, results[confirm.action], true) }}
          <div class="mt-3 font-weight-medium">{{ confirm.warning }}</div>
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="confirm = null">Cancel</v-btn>
          <v-btn color="error" variant="flat" class="confirm-btn" :loading="!!running" @click="runConfirmed()">{{
            confirm.cta
          }}</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";

export const RETENTION_ITEMS = [
  { title: "Any age", value: "" },
  { title: "1 day", value: "1D" },
  { title: "7 days", value: "7D" },
  { title: "30 days", value: "30D" },
  { title: "90 days", value: "90D" },
  { title: "1 year", value: "1Y" },
];

function bytes(n) {
  if (!n) return "0 B";
  const units = ["B", "kB", "MB", "GB", "TB"];
  const i = Math.min(Math.floor(Math.log(n) / Math.log(1000)), units.length - 1);
  return `${(n / 1000 ** i).toFixed(i ? 1 : 0)} ${units[i]}`;
}

export default {
  name: "AdminMaintenance",
  emits: ["notify"],
  data: () => ({
    retention: "30D",
    retentionItems: RETENTION_ITEMS,
    results: {},
    running: "",
    confirm: null,
    jobs: [
      {
        action: "purge-deleted-files",
        title: "Purge deleted files",
        icon: "mdi-file-remove-outline",
        text: "Frees disk space: permanently removes the stored content of files that were deleted in a case. The audit trail and hashes stay.",
        warning: "This cannot be undone: the evidence content is gone from disk.",
        cta: "Purge files",
      },
      {
        action: "soft-delete-empty-folders",
        title: "Remove empty folders",
        icon: "mdi-folder-remove-outline",
        text: "Marks folders that hold no files, workflows or subfolders as deleted, so they leave the case lists.",
        warning: "The folders disappear from every list; they are only marked deleted, not erased.",
        cta: "Remove folders",
      },
    ],
  }),
  computed: {
    retentionLabel() {
      const item = this.retentionItems.find((i) => i.value === this.retention);
      return item && item.value ? `older than ${item.title}` : "any age";
    },
  },
  watch: {
    retention() {
      this.results = {}; // a dry run only counts for the age it was run with
    },
  },
  methods: {
    matched(action, result) {
      if (!result) return 0;
      return action === "purge-deleted-files" ? result.matched_files || 0 : result.count || 0;
    },
    canRunForReal(action) {
      const result = this.results[action];
      return !!result && result.dry_run && this.matched(action, result) > 0;
    },
    describe(action, result, forConfirm = false) {
      if (!result) return "";
      const n = this.matched(action, result);
      if (action === "purge-deleted-files") {
        if (!result.dry_run) {
          return `Purged ${result.purged_files} file${result.purged_files === 1 ? "" : "s"}, freed ${bytes(result.freed_bytes)}.` +
            (result.references_kept ? ` ${result.references_kept} referenced in place were marked purged, originals kept.` : "") +
            (result.missing_on_disk ? ` ${result.missing_on_disk} were already missing on disk.` : "");
        }
        if (!n) return "No deleted files to purge.";
        return `${forConfirm ? "This permanently removes" : "Would purge"} ${n} deleted file${n === 1 ? "" : "s"} (${bytes(result.matched_bytes)}).`;
      }
      if (!result.dry_run) return `Marked ${result.count} empty folder${result.count === 1 ? "" : "s"} as deleted.`;
      if (!n) return "No empty folders.";
      return `${forConfirm ? "This marks" : "Would mark"} ${n} empty folder${n === 1 ? "" : "s"} as deleted.`;
    },
    async run(action, dryRun) {
      this.running = `${action}:${dryRun ? "dry" : "real"}`;
      try {
        const result = await RestApiClient.runMaintenance(action, this.retention, dryRun);
        this.results = { ...this.results, [action]: result };
        if (!dryRun) this.$emit("notify", this.describe(action, result));
        return true;
      } catch (error) {
        const detail = error?.response?.data?.detail;
        this.$emit("notify", (Array.isArray(detail) ? detail[0]?.msg : detail) || "The job failed.", "error");
        return false;
      } finally {
        this.running = "";
      }
    },
    async runConfirmed() {
      const job = this.confirm;
      await this.run(job.action, false);
      this.confirm = null;
    },
  },
};
</script>

<style scoped>
.result {
  border-left: 3px solid #ffd400;
  padding: 6px 12px;
  background: rgba(var(--v-theme-on-surface), 0.04);
}
.result.real {
  border-left-color: rgb(var(--v-theme-success));
}
.folders {
  margin: 6px 0 0 18px;
  font-size: 0.85rem;
}
.mono {
  font-family: var(--tt-font-mono, ui-monospace, monospace);
}
</style>
