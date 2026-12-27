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
  <div>
    <v-data-table
      :headers="headers"
      :items="items"
      :loading="isLoading"
      v-model="selectedFiles"
      disable-sort
      item-key="uuid"
      item-selectable="selectable"
      items-per-page="50"
      select-strategy="all"
      :no-data-text="folder && folder.workflows && folder.workflows.length ? 'No results yet. Output files appear here as tasks finish.' : 'No evidence yet. Upload files to start.'"
      return-object
      style="background-color: transparent"
      @input="$emit('selected-files', selectedFiles)"
    >
      <!-- Prepend with ".." to navigate to parent folder -->
      <template v-slot:body.prepend v-if="folder">
        <tr>
          <td>
            <router-link
              v-if="folder.parent"
              style="text-decoration: none; color: inherit"
              :to="{ name: 'folder', params: { folderId: folder.parent.id } }"
            >
              <v-icon color="info" class="mr-2 mt-n1">mdi-folder</v-icon> ..
            </router-link>
            <router-link
              v-else
              style="text-decoration: none; color: inherit"
              :to="{ name: 'home' }"
            >
              <v-icon color="info" class="mr-2 mt-n1">mdi-folder</v-icon>
              ..
            </router-link>
          </td>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
          <td></td>
        </tr>
      </template>

      <!-- Display name -->
      <template v-slot:item.display_name="{ item: item }">
        <span v-if="isFile(item)" class="name-cell">
          <v-icon class="mr-2">mdi-file-outline</v-icon>
          <router-link
            style="text-decoration: none; color: inherit"
            :to="{ name: 'file', params: { fileId: item.id } }"
          >
            {{ item.display_name }}
          </router-link>
        </span>
        <span v-else class="name-cell">
          <v-icon
            v-if="item.workflows.length"
            class="mr-3 mt-n1"
            color="blue-grey"
          >
            mdi-folder-play</v-icon
          >
          <v-icon
            v-else-if="item.user.id !== currentUser.id"
            class="mr-3 mt-n1"
            color="info"
          >
            mdi-folder-account</v-icon
          >
          <v-icon v-else class="mr-3 mt-n1" color="info">mdi-folder</v-icon>

          <router-link
            style="text-decoration: none; color: inherit"
            :to="{ name: 'folder', params: { folderId: item.id } }"
          >
            {{ item.display_name }}
          </router-link>
        </span>
      </template>

      <!-- Filesize -->
      <template v-slot:item.filesize="{ item: file }">
        <span
          v-if="file.filesize || file.filesize === 0"
          :title="file.filesize"
        >
          {{ $filters.formatBytes(file.filesize) }}
        </span>
      </template>

      <!-- Screen readers announce the selection column (TetraTrace — b1tw1z:3). -->
      <template v-slot:header.data-table-select>
        <span class="d-sr-only">Select</span>
      </template>

      <!-- Only show select box for files. -->
      <template
        v-slot:item.data-table-select="{ item, isSelected, toggleSelect }"
      >
        <v-checkbox-btn
          v-if="item && isFile(item)"
          :aria-label="`Select ${item.display_name}`"
          :model-value="isSelected({ value: item })"
          @update:model-value="toggleSelect({ value: item })"
        >
        </v-checkbox-btn>
      </template>

      <!-- Time -->
      <template v-slot:item.updated_at="{ item }">
        <span :title="item.updated_at" class="text-no-wrap">{{
          $filters.formatTime(item.updated_at)
        }}</span>
      </template>

      <!-- Owner -->
      <template v-slot:item.user="{ item: file }">
        <profile-picture
          :user="file.user"
          :title="file.user.display_name"
          size="30"
        />
      </template>

      <!-- Actions -->
      <template v-slot:item.actions="{ item }">
        <v-btn
          v-if="item.user.id === currentUser.id"
          icon
          variant="text"
          size="small"
          :title="`Rename ${item.display_name}`"
          :aria-label="`Rename ${item.display_name}`"
          @click="openRename(item)"
        >
          <v-icon size="small">mdi-pencil-outline</v-icon>
        </v-btn>
        <v-btn
          v-if="item.user.id === currentUser.id"
          icon
          variant="text"
          size="small"
          :title="`Delete ${item.display_name}`"
          :aria-label="`Delete ${item.display_name}`"
          @click="deleteInventoryItem(item)"
        >
          <v-icon size="small"> mdi-trash-can-outline </v-icon>
        </v-btn>
      </template>
    </v-data-table>

    <confirm-delete ref="confirmDelete" @confirm="reallyDelete"></confirm-delete>

    <!-- Rename a file or folder -->
    <v-dialog v-model="rename.show" width="440">
      <v-card class="pa-2">
        <v-card-title>Rename {{ rename.isFile ? "file" : "folder" }}</v-card-title>
        <v-card-text>
          <v-form @submit.prevent="saveRename()">
            <v-text-field
              v-model="rename.name"
              label="Name"
              variant="outlined"
              autofocus
              :error-messages="rename.error"
              @focus="$event.target.select()"
            ></v-text-field>
          </v-form>
          <div v-if="rename.isFile" class="text-caption text-medium-emphasis">
            Only the name shown in TetraTrace changes. The stored evidence and its hashes stay the same.
          </div>
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="rename.show = false">Cancel</v-btn>
          <v-btn
            color="primary"
            variant="flat"
            :loading="rename.saving"
            :disabled="!rename.name.trim() || rename.name.trim() === rename.item?.display_name"
            @click="saveRename()"
            >Rename</v-btn
          >
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import ProfilePicture from "./ProfilePicture.vue";
import ConfirmDelete from "@/components/case/ConfirmDelete.vue";
import { useUserStore } from "@/stores/user";

export default {
  name: "FolderList",
  props: {
    items: Array,
    isLoading: Boolean,
    folder: Object,
  },
  components: {
    ProfilePicture,
    ConfirmDelete,
  },
  data() {
    return {
      userStore: useUserStore(),
      selectedFiles: [],
      rename: { show: false, item: null, name: "", isFile: false, saving: false, error: "" },
      headers: [
        { title: "Name", key: "display_name" },
        { title: "", key: "data-table-select" },
        { title: "Owner", key: "user" },
        { title: "Last modified", key: "updated_at" },
        { title: "Size", key: "filesize" },
        { title: "Type", key: "magic_mime" },
        { title: "Actions", key: "actions", sortable: false, width: "140px" },
      ],
    };
  },
  computed: {
    currentUser() {
      return this.userStore.user;
    },
  },
  methods: {
    openRename(item) {
      this.rename = { show: true, item, name: item.display_name, isFile: this.isFile(item), saving: false, error: "" };
    },
    async saveRename() {
      const name = this.rename.name.trim();
      if (!name || this.rename.saving || name === this.rename.item.display_name) return;
      this.rename.saving = true;
      this.rename.error = "";
      try {
        if (this.rename.isFile) {
          await RestApiClient.renameFile(this.rename.item, name);
        } else {
          await RestApiClient.updateFolder(this.rename.item, { display_name: name });
        }
        this.rename.item.display_name = name;
        this.rename.show = false;
      } catch (error) {
        this.rename.error = error.response?.data?.detail || "Could not rename.";
      } finally {
        this.rename.saving = false;
      }
    },
    // Files carry a MIME type and a size (0 bytes is still a file); folders carry workflows.
    isFile(item) {
      return !!item && item.magic_mime !== undefined && !Array.isArray(item.workflows);
    },
    deleteInventoryItem(item_to_delete) {
      this.$refs.confirmDelete.open(item_to_delete, this.isFile(item_to_delete) ? "file" : "folder");
    },
    reallyDelete(item_to_delete) {
      const done = () => this.$refs.confirmDelete.close();
      if (this.isFile(item_to_delete)) {
        RestApiClient.deleteFile(item_to_delete)
          .then(() => {
            this.selectedFiles = this.selectedFiles.filter((selected) => selected.uuid !== item_to_delete.uuid);
            this.$emit("selected-files", this.selectedFiles);
            this.$emit("file-deleted", item_to_delete);
          })
          .finally(done);
      } else {
        RestApiClient.deleteFolder(item_to_delete)
          .then(() => this.$emit("folder-deleted", item_to_delete))
          .finally(done);
      }
    },
    selectItem(item, isSelected) {
      const index = this.selectedFiles.findIndex(
        (selectedItem) => selectedItem.uuid === item.uuid
      );

      if (index > -1) {
        this.selectedFiles.splice(index, 1);
      } else {
        this.selectedFiles.push(item);
      }
    },
  },
  mounted() {
    this.$eventBus.on("clear-selected-files", () => {
      this.selectedFiles = [];
    });
  },
};
</script>

<style scoped>
/* TetraTrace — b1tw1z:3: the icon stays on the name's line and long names wrap after it */
.name-cell {
  display: inline-flex;
  align-items: flex-start;
}
.name-cell :deep(.v-icon) {
  flex: none;
}
</style>
