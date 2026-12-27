<!-- TetraTrace — b1tw1z:3 -->
<!-- "Add from evidence share": browse a read-only evidence share mounted into the
     server (docker-compose.evidence.yml) and add files to this case in place, without
     copying them. Hashes are computed in the background by the server. -->
<template>
  <v-dialog :model-value="modelValue" width="760" @update:model-value="$emit('update:modelValue', $event)">
    <v-card>
      <v-card-title class="pt-4 d-flex align-center">
        <v-icon class="mr-2" size="small">mdi-folder-network-outline</v-icon>
        Add from evidence share
        <v-spacer></v-spacer>
        <v-btn icon="mdi-close" variant="text" size="small" aria-label="Close" @click="close"></v-btn>
      </v-card-title>
      <v-card-text>
        <p class="text-body-2 text-medium-emphasis mb-3">
          Files stay where they are: TetraTrace reads them from the share and never copies or
          changes them. Their hashes are recorded in the chain of custody.
        </p>

        <v-select
          v-if="providers.length > 1"
          v-model="provider"
          :items="providers"
          item-title="display_name"
          item-value="name"
          label="Share"
          variant="outlined"
          density="compact"
          hide-details
          class="mb-3"
        ></v-select>

        <div class="crumbs" aria-label="Location in the share">
          <a href="#" @click.prevent="open('')">{{ providerName }}</a>
          <template v-for="(part, i) in pathParts" :key="i">
            <span class="sep">/</span>
            <a href="#" @click.prevent="open(pathParts.slice(0, i + 1).join('/'))">{{ part }}</a>
          </template>
        </div>

        <v-alert v-if="error" type="error" variant="tonal" density="compact" class="my-2" :text="error"></v-alert>

        <div class="listing" role="list">
          <div v-if="loading" class="empty"><v-progress-circular indeterminate size="18" width="2" /> Loading…</div>
          <template v-else>
            <div v-if="path" class="row dir" role="listitem" @click="open(parentPath)">
              <v-icon size="small">mdi-arrow-up</v-icon><span class="nm">..</span>
            </div>
            <div
              v-for="entry in entries"
              :key="entry.path"
              class="row"
              :class="{ dir: entry.is_dir, picked: !entry.is_dir && picked.includes(entry.path) }"
              role="listitem"
              @click="entry.is_dir ? open(entry.path) : toggle(entry.path)"
            >
              <v-checkbox-btn
                v-if="!entry.is_dir"
                :model-value="picked.includes(entry.path)"
                density="compact"
                :aria-label="`Select ${entry.name}`"
                @click.stop="toggle(entry.path)"
              ></v-checkbox-btn>
              <v-icon v-else size="small" color="info">mdi-folder</v-icon>
              <span class="nm" :title="entry.path">{{ entry.name }}</span>
              <span class="sz">{{ entry.is_dir ? "" : $filters.formatBytes(entry.size) }}</span>
            </div>
            <div v-if="!entries.length" class="empty">This folder is empty.</div>
            <div v-if="truncated" class="empty">Only the first entries are shown. Open a subfolder to see more.</div>
          </template>
        </div>
      </v-card-text>
      <v-card-actions>
        <span class="text-body-2 text-medium-emphasis ml-2">{{ picked.length }} file{{ picked.length === 1 ? "" : "s" }} selected</span>
        <v-spacer></v-spacer>
        <v-btn variant="text" class="text-none" @click="close">Cancel</v-btn>
        <v-btn
          variant="flat"
          color="primary"
          class="text-none"
          :disabled="!picked.length || importing"
          :loading="importing"
          @click="importPicked"
          >Add to case</v-btn
        >
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script>
import RestApiClient from "@/RestApiClient";

export default {
  name: "EvidenceShareDialog",
  props: {
    modelValue: { type: Boolean, default: false },
    folderId: { type: [Number, String], required: true },
    providers: { type: Array, default: () => [] },
  },
  emits: ["update:modelValue", "imported"],
  data: () => ({
    provider: null,
    path: "",
    entries: [],
    truncated: false,
    picked: [],
    loading: false,
    importing: false,
    error: "",
  }),
  computed: {
    providerName() {
      const p = this.providers.find((x) => x.name === this.provider);
      return (p && p.display_name) || this.provider || "Share";
    },
    pathParts() {
      return this.path ? this.path.split("/") : [];
    },
    parentPath() {
      return this.pathParts.slice(0, -1).join("/");
    },
  },
  watch: {
    modelValue(open) {
      if (open) {
        this.picked = [];
        this.error = "";
        if (!this.provider) this.provider = this.providers[0] && this.providers[0].name;
        this.open(this.path);
      }
    },
    provider(next, previous) {
      if (previous && next !== previous) {
        this.picked = [];
        this.open("");
      }
    },
  },
  methods: {
    close() {
      this.$emit("update:modelValue", false);
    },
    toggle(path) {
      const i = this.picked.indexOf(path);
      if (i >= 0) this.picked.splice(i, 1);
      else this.picked.push(path);
    },
    async open(path) {
      if (!this.provider) return;
      this.loading = true;
      this.error = "";
      try {
        const listing = await RestApiClient.browseStorageProvider(this.provider, path);
        this.path = listing.path || "";
        this.entries = listing.entries || [];
        this.truncated = !!listing.truncated;
      } catch (error) {
        const detail = error?.response?.data?.detail;
        this.error = typeof detail === "string" ? detail : "Could not list this folder of the share.";
        this.entries = [];
      } finally {
        this.loading = false;
      }
    },
    async importPicked() {
      if (!this.picked.length || this.importing) return;
      this.importing = true;
      this.error = "";
      try {
        const added = await RestApiClient.importFromStorageProvider(this.provider, this.folderId, this.picked);
        this.$emit("imported", added);
        this.picked = [];
        this.close();
      } catch (error) {
        const detail = error?.response?.data?.detail;
        this.error = typeof detail === "string" ? detail : "Could not add the files.";
      } finally {
        this.importing = false;
      }
    },
  },
};
</script>

<style scoped>
.crumbs {
  font: 500 13px var(--tt-font-mono);
  margin-bottom: 8px;
  word-break: break-all;
}
.crumbs a {
  color: inherit;
}
.crumbs .sep {
  margin: 0 4px;
  opacity: 0.5;
}
.listing {
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  max-height: 360px;
  overflow-y: auto;
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 38px;
  padding: 0 10px;
  cursor: pointer;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
}
.row:last-child {
  border-bottom: 0;
}
.row:hover,
.row.picked {
  background: rgba(var(--v-theme-on-surface), 0.06);
}
.row .nm {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.row .sz {
  font: 500 12px var(--tt-font-mono);
  color: rgb(var(--v-theme-muted));
}
.empty {
  padding: 14px;
  color: rgb(var(--v-theme-muted));
  font-size: 14px;
}
</style>
