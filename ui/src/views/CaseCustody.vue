<!-- TetraTrace — b1tw1z:3 -->
<!-- Chain of custody: every file in the case with its recorded hashes, a one-click
     re-hash of the evidence against those records, and the audit trail of the case. -->
<template>
  <div class="cu-page">
    <case-header
      :folder-id="folderId"
      :folder="folder"
      :title="caseName"
      :subtitle="subtitle"
      section="Chain of custody"
      active="caseCustody"
    >
      <template #actions>
        <v-btn
          color="evidence"
          variant="flat"
          height="40"
          prepend-icon="mdi-shield-check-outline"
          :loading="isVerifying"
          :disabled="isLoading || !!error"
          title="Hash every evidence file again and compare with the hashes recorded at upload"
          @click="verify"
          >Verify evidence</v-btn
        >
        <v-btn
          variant="outlined"
          class="custom-border-color"
          height="40"
          prepend-icon="mdi-folder-zip-outline"
          title="Evidence, reports, timeline and chain of custody in one ZIP"
          @click="exportZip"
          >Export case ZIP</v-btn
        >
      </template>
    </case-header>

    <v-progress-linear v-if="isLoading" indeterminate color="evidence" class="mt-4" />
    <v-alert v-else-if="error" type="error" variant="tonal" class="mt-4" :text="error" />

    <template v-else>
      <!-- Verification result -->
      <div v-if="verifyError" class="verify-bar bad mt-5">
        <v-icon color="error">mdi-alert-circle-outline</v-icon>
        <span>{{ verifyError }}</span>
      </div>
      <div v-else-if="verification" class="verify-bar mt-5" :class="verifyClean ? 'ok' : 'bad'">
        <status-stamp
          :label="verifyClean ? 'Intact' : 'Check'"
          :tone="verifyClean ? 'success' : 'error'"
          animate
        />
        <div class="vb-text">
          <b>{{ verification.verified }} of {{ plural(verification.total, "file") }} in this case {{ verification.verified === 1 ? "matches its" : "match their" }} recorded SHA-256.</b>
          <span>{{ verification.detail }}</span>
        </div>
        <span class="vb-time">checked {{ when(verifiedAt) }}</span>
      </div>

      <!-- Files -->
      <section class="card mt-5">
        <header class="ch">
          <h2>Evidence and outputs</h2>
          <div class="ch-tools">
            <div class="seg" role="group" aria-label="Which files">
              <button :class="{ on: fileScope === 'evidence' }" @click="fileScope = 'evidence'">
                Evidence <span>{{ evidenceFiles.length }}</span>
              </button>
              <button :class="{ on: fileScope === 'all' }" @click="fileScope = 'all'">
                All files <span>{{ files.length }}</span>
              </button>
            </div>
            <v-text-field
              v-model="fileQuery"
              variant="outlined"
              density="compact"
              placeholder="Filter by name or hash"
              prepend-inner-icon="mdi-magnify"
              hide-details
              clearable
              class="cu-search"
            />
          </div>
        </header>
        <table class="ft">
          <thead>
            <tr>
              <th>File</th>
              <th>Added</th>
              <th class="r">Size</th>
              <th>SHA-256</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="f in shownFiles" :key="f.id">
              <tr :class="{ open: openFile === f.id }" @click="openFile = openFile === f.id ? null : f.id">
                <td class="nm">
                  <v-icon size="18">{{ f.origin === "evidence upload" ? "mdi-file-lock-outline" : "mdi-file-document-outline" }}</v-icon>
                  <div>
                    <span class="fname">{{ f.name }}</span>
                    <small>{{ f.origin }}</small>
                  </div>
                </td>
                <td class="mono-s">
                  {{ when(f.added) }}<br /><small>by {{ f.added_by || "unknown" }}</small>
                </td>
                <td class="r mono-s">{{ size(f.size) }}</td>
                <td class="hash">
                  <code :title="f.sha256">{{ f.sha256 ? f.sha256.slice(0, 16) + "…" : "not recorded" }}</code>
                  <v-btn
                    v-if="f.sha256"
                    icon="mdi-content-copy"
                    size="x-small"
                    variant="text"
                    :aria-label="`Copy SHA-256 of ${f.name}`"
                    title="Copy SHA-256"
                    @click.stop="copy(f.sha256, 'SHA-256')"
                  />
                </td>
                <td>
                  <status-stamp
                    v-if="results[f.id] || verification"
                    :label="stamp(f).label"
                    :tone="stamp(f).tone"
                    :animate="!!results[f.id]"
                  />
                  <span v-else class="muted-s">{{ f.origin === "evidence upload" ? "not checked" : "output" }}</span>
                </td>
              </tr>
              <tr v-if="openFile === f.id" class="detail">
                <td colspan="5">
                  <dl>
                    <template v-for="h in ['md5', 'sha1', 'sha256']" :key="h">
                      <dt>{{ h.toUpperCase() }}</dt>
                      <dd>
                        <code>{{ f[h] || "not recorded" }}</code>
                        <v-btn
                          v-if="f[h]"
                          icon="mdi-content-copy"
                          size="x-small"
                          variant="text"
                          :aria-label="`Copy ${h}`"
                          @click.stop="copy(f[h], h.toUpperCase())"
                        />
                      </dd>
                    </template>
                    <template v-if="results[f.id] && results[f.id].status === 'MISMATCH'">
                      <dt>Now</dt>
                      <dd><code class="err">{{ results[f.id].actual_sha256 }}</code></dd>
                    </template>
                  </dl>
                </td>
              </tr>
            </template>
            <tr v-if="!shownFiles.length">
              <td colspan="5" class="muted-s">No files match.</td>
            </tr>
          </tbody>
        </table>
        <div v-if="scopedFiles.length > fileLimit" class="more">
          Showing {{ fileLimit }} of {{ scopedFiles.length }} ·
          <a href="#" @click.prevent="fileLimit += 50">show more</a>
        </div>
      </section>

      <!-- Audit trail -->
      <section class="card mt-5">
        <header class="ch">
          <h2>Custody log</h2>
          <span class="ch-note">{{ plural(events.length, "recorded action") }} · generated {{ when(generated) }}</span>
        </header>
        <ul class="log">
          <li v-for="(e, idx) in shownEvents" :key="idx">
            <time>{{ when(e.time, true) }}</time>
            <span class="u">{{ e.user || "system" }}</span>
            <span class="what">
              <b>{{ describe(e) }}</b>
              <code>{{ e.method }} {{ e.path }}</code>
              <small v-if="e.detail">{{ e.detail }}</small>
            </span>
            <span class="st" :class="{ bad: e.status >= 400 }">{{ e.status }}</span>
            <span class="ip">{{ e.ip }}</span>
          </li>
          <li v-if="!events.length" class="muted-s">No recorded actions yet.</li>
        </ul>
        <div v-if="events.length > eventLimit" class="more">
          Showing {{ eventLimit }} of {{ events.length }} ·
          <a href="#" @click.prevent="eventLimit += 100">show more</a>
        </div>
      </section>
    </template>
  </div>
</template>

<script>
import { plural } from "@/components/case/taskControl";
import RestApiClient from "@/RestApiClient";
import { useUserSettings } from "@/composables/useUserSettings";
import { formatInZone, zoneName } from "@/utils/timeZone";
import CaseHeader from "@/components/case/CaseHeader.vue";
import StatusStamp from "@/components/case/StatusStamp.vue";
import { downloadUrl, formatBytes, verifyStamp } from "@/components/case/caseUtils";

const ACTIONS = [
  [/\/custody\/verify/, "Verified evidence hashes"],
  [/\/export\.zip/, "Exported case ZIP"],
  [/\/workflows\/\d+\/run/, "Ran a workflow"],
  [/\/workflows\/?$/, "Created a workflow"],
  [/\/workflows\/\d+$/, "Updated a workflow"],
  [/\/files\/upload|\/upload/, "Uploaded a file"],
  [/\/files\/\d+\/download|\/download/, "Downloaded a file"],
  [/\/report|\.pdf/, "Downloaded a report"],
  [/\/folders\/?$/, "Created a folder"],
  [/\/roles|\/share/, "Changed sharing"],
];

export default {
  name: "CaseCustody",
  components: { CaseHeader, StatusStamp },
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
      caseInfo: null,
      files: [],
      events: [],
      generated: null,
      isLoading: true,
      error: "",
      isVerifying: false,
      verification: null,
      verifyError: "",
      verifiedAt: null,
      results: {},
      fileScope: "evidence",
      fileQuery: "",
      fileLimit: 50,
      eventLimit: 50,
      openFile: null,
    };
  },
  computed: {
    caseName() {
      return this.caseInfo?.name || this.folder?.display_name || "";
    },
    subtitle() {
      if (!this.caseInfo) return "";
      return `Case opened ${this.when(this.caseInfo.created)} · ${plural(this.evidenceFiles.length, "evidence file")} · ${plural(this.files.length, "file")} in all · ${plural(this.events.length, "recorded action")}`;
    },
    evidenceFiles() {
      return this.files.filter((f) => f.origin === "evidence upload");
    },
    scopedFiles() {
      const base = this.fileScope === "evidence" ? this.evidenceFiles : this.files;
      const q = (this.fileQuery || "").trim().toLowerCase();
      if (!q) return base;
      return base.filter((f) =>
        [f.name, f.md5, f.sha1, f.sha256, f.origin].some((v) => String(v || "").toLowerCase().includes(q))
      );
    },
    shownFiles() {
      return this.scopedFiles.slice(0, this.fileLimit);
    },
    shownEvents() {
      return this.events.slice(0, this.eventLimit);
    },
    verifyClean() {
      const v = this.verification;
      return !!v && v.total > 0 && v.verified === v.total;
    },
  },
  watch: {
    folderId() {
      this.load();
    },
  },
  mounted() {
    this.load();
  },
  methods: {
    plural,
    async load() {
      this.isLoading = true;
      this.error = "";
      this.verification = null;
      this.results = {};
      RestApiClient.getFolder(this.folderId)
        .then((folder) => (this.folder = folder))
        .catch(() => {});
      try {
        const data = await RestApiClient.getCaseCustody(this.folderId);
        this.caseInfo = data.case || null;
        this.files = data.files || [];
        // Newest first reads better as a log.
        this.events = [...(data.events || [])].reverse();
        this.generated = data.generated;
      } catch (err) {
        const status = err?.response?.status;
        this.error =
          status === 403
            ? "You don't have access to this case."
            : `Could not load the chain of custody${status ? ` (HTTP ${status})` : ""}.`;
      } finally {
        this.isLoading = false;
      }
    },
    async verify() {
      this.isVerifying = true;
      this.verifyError = "";
      try {
        const data = await RestApiClient.verifyCaseEvidence(this.folderId);
        const results = {};
        for (const r of data.results || []) results[r.id] = r;
        this.results = results;
        this.verification = data;
        this.verifiedAt = new Date().toISOString();
        this.fileScope = "evidence";
      } catch (err) {
        const status = err?.response?.status;
        this.verifyError = `Verification failed${status ? ` (HTTP ${status})` : ""}. Try again.`;
      } finally {
        this.isVerifying = false;
      }
    },
    stamp(file) {
      const r = this.results[file.id];
      if (r) return verifyStamp(r.status);
      if (file.origin !== "evidence upload") return { label: "Output", tone: "muted" };
      return verifyStamp(null);
    },
    exportZip() {
      downloadUrl(RestApiClient.caseExportUrl(this.folderId, zoneName(this.settings.TimeZone)));
    },
    when(value, withSeconds = false) {
      return formatInZone(value, this.settings.TimeZone, withSeconds);
    },
    size: formatBytes,
    describe(e) {
      const named = { "file.download": "Downloaded a file", "file.upload": "Uploaded a file", "file.delete": "Deleted a file", "case.export": "Exported case ZIP", "custody.verify": "Verified evidence hashes" }[e.action];
      if (named) return named;
      const hit = ACTIONS.find(([re]) => re.test(e.path || ""));
      if (hit) return hit[1];
      if (e.action === "api.write") return e.method === "DELETE" ? "Deleted" : "Changed";
      return (e.action || "action").replace(/^api\./, "");
    },
    async copy(text, what) {
      try {
        await navigator.clipboard.writeText(text);
        this.$eventBus?.emit("showSnackbar", { message: `${what} copied`, color: "success" });
      } catch (e) {
        this.$eventBus?.emit("showSnackbar", { message: "Could not copy", color: "error" });
      }
    },
  },
};
</script>

<style scoped>
.cu-page {
  padding-bottom: 32px;
}
.card {
  background: rgb(var(--v-theme-surface));
  border: 1px solid rgb(var(--v-theme-custom-border-color));
}
.ch {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 12px 18px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
}
.ch h2 {
  font-size: 16px;
  font-weight: 600;
}
.ch-note {
  font: 12.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.ch-tools {
  display: flex;
  align-items: center;
  gap: 12px;
}
.cu-search {
  width: 280px;
}
.seg {
  display: inline-flex;
  border: 1px solid rgb(var(--v-theme-custom-border-color));
}
.seg button {
  padding: 0 12px;
  min-height: 38px;
  font-size: 13.5px;
  cursor: pointer;
}
.seg button span {
  font: 500 11.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  margin-left: 4px;
}
.seg button.on {
  background: rgb(var(--v-theme-on-surface));
  color: rgb(var(--v-theme-surface));
}
.seg button.on span {
  color: inherit;
  opacity: 0.75;
}
.verify-bar {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 14px 18px;
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  background: rgb(var(--v-theme-surface));
}
.verify-bar.ok {
  box-shadow: inset 4px 0 0 rgb(var(--v-theme-success));
}
.verify-bar.bad {
  box-shadow: inset 4px 0 0 rgb(var(--v-theme-error));
}
.vb-text {
  flex: 1;
  display: grid;
  gap: 2px;
}
.vb-text span {
  font-size: 13.5px;
  color: rgb(var(--v-theme-muted));
}
.vb-time {
  font: 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.ft {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}
.ft th {
  text-align: left;
  font-weight: 600;
  font-size: 12.5px;
  color: rgb(var(--v-theme-muted));
  padding: 10px 18px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  white-space: nowrap;
}
.ft td {
  padding: 10px 18px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  vertical-align: middle;
}
.ft tbody tr:not(.detail) {
  cursor: pointer;
}
.ft tbody tr:not(.detail):hover td {
  background: rgb(var(--v-theme-custom-hover-color));
}
.ft tr.open td {
  background: rgba(var(--v-theme-evidence), 0.08);
}
.ft tr.open td:first-child {
  box-shadow: inset 3px 0 0 rgb(var(--v-theme-evidence));
}
.ft .r {
  text-align: right;
}
.nm {
  display: flex;
  align-items: center;
  gap: 10px;
}
.nm .v-icon {
  color: rgb(var(--v-theme-muted));
}
.nm div {
  display: grid;
  min-width: 0;
}
.fname {
  overflow-wrap: anywhere;
}
.nm small,
.mono-s small {
  font: 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.mono-s {
  font: 13px var(--tt-font-mono);
  white-space: nowrap;
}
.hash {
  white-space: nowrap;
}
.hash code {
  font-size: 12.5px;
}
.muted-s {
  font: 12.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.detail td {
  background: rgb(var(--v-theme-background));
}
.detail dl {
  display: grid;
  grid-template-columns: 80px minmax(0, 1fr);
  gap: 4px 12px;
  align-items: center;
}
.detail dt {
  font: 500 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.detail dd {
  margin: 0;
}
.detail code {
  font-size: 12.5px;
  overflow-wrap: anywhere;
}
.detail code.err {
  color: rgb(var(--v-theme-error));
}
.more {
  padding: 10px 18px;
  font-size: 13.5px;
  color: rgb(var(--v-theme-muted));
}
.more a {
  color: rgb(var(--v-theme-on-surface));
}
.log {
  list-style: none;
  margin: 0;
  padding: 0;
}
.log li {
  display: grid;
  grid-template-columns: 190px 90px minmax(0, 1fr) 48px 110px;
  gap: 12px;
  align-items: baseline;
  padding: 9px 18px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
  font-size: 14px;
}
.log li:last-child {
  border-bottom: 0;
}
.log time {
  font: 12.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.log .u {
  font: 500 12.5px var(--tt-font-mono);
}
.log .what {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: baseline;
  min-width: 0;
}
.log .what b {
  font-weight: 500;
}
.log .what code {
  font-size: 12px;
  color: rgb(var(--v-theme-muted));
  overflow-wrap: anywhere;
}
.log .what small {
  font-size: 12.5px;
  color: rgb(var(--v-theme-muted));
}
.log .st {
  font: 12.5px var(--tt-font-mono);
  color: rgb(var(--v-theme-success));
}
.log .st.bad {
  color: rgb(var(--v-theme-error));
}
.log .ip {
  font: 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
  text-align: right;
}
</style>
