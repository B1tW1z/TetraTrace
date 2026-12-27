<!--
Copyright 2024 Google LLC

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    https://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
-->
<template>
  <!-- TetraTrace — b1tw1z:3: a top-level folder is a case -->
  <v-dialog v-model="showNewFolderDialog" width="440">
    <v-card>
      <v-card-title class="pt-4">New case</v-card-title>
      <v-card-text>
        <v-form @submit.prevent="createFolder()">
          <v-text-field
            v-model="newFolderForm.name"
            variant="outlined"
            label="Case name"
            placeholder="e.g. INC-2026-014 web server compromise"
            autofocus
            :error-messages="createError"
            hide-details="auto"
          ></v-text-field>
        </v-form>
      </v-card-text>
      <v-card-actions>
        <v-spacer></v-spacer>
        <v-btn variant="text" class="text-none" @click="showNewFolderDialog = false">Cancel</v-btn>
        <v-btn
          variant="flat"
          color="primary"
          class="text-none"
          :disabled="!newFolderForm.name.trim()"
          :loading="creating"
          @click="createFolder()"
          >Create case</v-btn
        >
      </v-card-actions>
    </v-card>
  </v-dialog>

  <!-- TetraTrace — b1tw1z:3: triage dashboard above the case list on the home page -->
  <home-dashboard v-if="$route.name === 'home'" @new-case="showNewFolderDialog = true" />

  <v-card variant="flat" color="transparent">
    <h2 v-if="$route.name === 'home'" id="all-cases" class="all-cases">All cases</h2>
    <h1 v-else class="list-title">{{ listTitle }}</h1>
    <p v-if="$route.name === 'sharedWithMe'" class="list-note">Cases other people shared with you.</p>
    <v-row align="center">
      <v-col v-if="$route.name !== 'sharedWithMe' && canWrite" cols="auto">
        <v-btn
          variant="outlined"
          class="text-none custom-border-color mt-2"
          style="height: 40px"
          prepend-icon="mdi-folder-plus-outline"
          @click="showNewFolderDialog = true"
          >New case</v-btn
        >
      </v-col>
      <v-col cols="12" sm="6">
        <v-text-field
          v-model="searchTerm"
          variant="outlined"
          density="compact"
          label="Search cases"
          prepend-inner-icon="mdi-magnify"
          hide-details
          clearable
          class="mt-2"
          @keyup.enter="getFolders()"
        ></v-text-field>
      </v-col>
    </v-row>
    <br />
    <folder-list-root
      :root-folders="folders"
      :is-loading="isLoading"
      :empty-text="$route.name === 'sharedWithMe' ? 'Nobody has shared a case with you yet.' : searchTerm ? 'No case matches your search.' : canWrite ? 'No cases yet. Press New case to start one.' : 'No cases shared with you yet.'"
      @folder-deleted="removeFolder($event)"
      @get-folders="getFolders($event.page, $event.itemsPerPage)"
    ></folder-list-root>
  </v-card>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import FolderListRoot from "@/components/FolderListRoot";
import HomeDashboard from "@/components/HomeDashboard.vue";
import { canWritePlatform } from "@/components/case/roles";
import { useUserStore } from "@/stores/user";

export default {
  components: {
    FolderListRoot,
    HomeDashboard,
  },
  data() {
    return {
      isLoading: false,
      folders: { folders: [], total_count: 0 },
      showNewFolderDialog: false,
      newFolderForm: {
        name: "",
      },
      creating: false,
      createError: "",
      searchTerm: "",
    };
  },
  computed: {
    // Viewers and auditors are read-only (same role logic as the top bar).
    canWrite() {
      return canWritePlatform(useUserStore().user);
    },
    listTitle() {
      return this.$route.name === "sharedWithMe" ? "Shared with me" : "Cases";
    },
  },
  methods: {
    createFolder() {
      const name = this.newFolderForm.name.trim();
      if (!name || this.creating) {
        return;
      }
      this.creating = true;
      this.createError = "";
      RestApiClient.createFolder(name)
        .then((response) => {
          this.showNewFolderDialog = false;
          this.newFolderForm.name = "";
          this.folders.folders.unshift(response);
          this.$router.push({
            name: "folder",
            params: { folderId: response.id },
          });
        })
        .catch((error) => {
          const detail = error?.response?.data?.detail;
          this.createError = typeof detail === "string" ? detail : "Could not create the case.";
        })
        .finally(() => {
          this.creating = false;
        });
    },
    removeFolder(folder_to_remove) {
      this.folders.folders = this.folders.folders.filter(
        (folder) => folder.id != folder_to_remove.id
      );
    },
    getFolders(page = null, itemsPerPage = null) {
      this.isLoading = true;
      if (this.searchTerm) {
        this.$router.push({ query: { q: this.searchTerm } });
      } else {
        this.$router.push({ query: {} });
      }
      // "Shared with me" lists only cases other people shared (it listed every case).
      const request =
        this.$route.name === "sharedWithMe"
          ? RestApiClient.getSharedFolders().then((shared) => {
              const q = (this.searchTerm || "").toLowerCase();
              const list = (shared || []).filter((f) => !q || (f.display_name || "").toLowerCase().includes(q));
              return { folders: list, total_count: list.length, page: 1, page_size: Math.max(list.length, 40) };
            })
          : RestApiClient.getAllFolders(this.searchTerm, page, itemsPerPage);
      request
        .then((response) => {
          this.folders = response;
        })
        .finally(() => {
          this.isLoading = false;
        });
    },
  },
  watch: {
    // Home, Cases and Shared with me reuse this view: reload when switching between them.
    "$route.name"(next, previous) {
      if (next !== previous && ["home", "myFolders", "sharedWithMe"].includes(next)) {
        this.searchTerm = "";
        this.getFolders();
      }
    },
    showNewFolderDialog(open) {
      if (open) this.createError = "";
    },
    searchTerm(newVal) {
      // Only call getFolders when the search term is cleared
      // AND a 'q' query parameter exists in the URL
      if (newVal === null && this.$route.query.q) {
        this.getFolders();
      }
    },
  },
  mounted() {
    if (this.$route.query.q) {
      this.searchTerm = this.$route.query.q;
    }
    this.getFolders();
    // If there is a URL parameter 'redirect' then redirect the user to it. This will
    // preserve any URL that the user clicked when not authenticated. When the user has
    // authenticated they will be redirected to the original location they were trying
    // to access. The 'redirect' parameter is set in the Login view.
    const redirect_url = sessionStorage.getItem("redirect_url");
    sessionStorage.removeItem("redirect_url");
    if (redirect_url && redirect_url !== "/" && redirect_url !== this.$route.fullPath) {
      this.$router.replace(redirect_url);
    }
  },
};
</script>

<style scoped>
.list-title {
  font-size: 28px;
  font-weight: 700;
  letter-spacing: -0.01em;
  margin: 4px 0 2px;
}
.list-note {
  color: rgb(var(--v-theme-muted));
  font-size: 14px;
}
.all-cases {
  font-size: 18px;
  font-weight: 600;
  scroll-margin-top: 80px;
}
</style>
