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
<!-- TetraTrace — b1tw1z:3: profile menu (role, Admin / Audit log, API keys, Sign out) and the
     API keys dialog in the Case file look: keys show their expiry, revoking asks first, and a
     new key is shown in a field you can select, so a blocked clipboard never traps you. -->
<template>
  <v-snackbar v-model="showSnackbar" :timeout="2500" location="top" :color="snackbarColor">
    {{ snackbarText }}
  </v-snackbar>
  <v-dialog v-model="showApiKeysDialog" width="640">
    <v-card class="pa-2 tt-keys-dialog">
      <v-card-title class="d-flex align-center">
        API keys
        <v-spacer></v-spacer>
        <v-btn icon variant="text" size="small" aria-label="Close" @click="showApiKeysDialog = false">
          <v-icon>mdi-close</v-icon>
        </v-btn>
      </v-card-title>
      <v-card-text>
        <p class="text-body-2 text-medium-emphasis mb-4">
          A key acts as you, with your role ({{ role }}{{ readOnly ? ", read-only" : "" }}). Keys last
          7 days. Revoke one as soon as you stop using it.
        </p>
        <v-form v-if="showApiKeysForm" class="d-flex align-center ga-2 mb-4" @submit.prevent="createApiKey()">
          <v-text-field
            v-model="newApiKey.displayName"
            variant="outlined"
            density="compact"
            label="Key name"
            placeholder="e.g. nightly-export"
            hide-details
            autofocus
          ></v-text-field>
          <v-btn type="submit" color="primary" variant="flat" :disabled="!newApiKey.displayName.trim()" :loading="creating"
            >Create</v-btn
          >
          <v-btn variant="text" @click="showApiKeysForm = false">Cancel</v-btn>
        </v-form>
        <div v-else class="d-flex flex-wrap ga-2 mb-4">
          <v-btn color="primary" variant="flat" prepend-icon="mdi-key-plus" @click="showApiKeysForm = true">Create API key</v-btn>
          <v-btn variant="text" prepend-icon="mdi-book-open-variant" :to="{ name: 'apiDocs', hash: '#keys' }" @click="showApiKeysDialog = false"
            >How to use a key</v-btn
          >
        </div>
        <v-table v-if="apiKeys.length" density="compact" class="custom-border-color">
          <thead>
            <tr>
              <th>Name</th>
              <th>Expires</th>
              <th class="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="apiKey in apiKeys" :key="apiKey.id">
              <td class="mono">{{ apiKey.display_name }}</td>
              <td class="text-no-wrap" :class="{ 'text-error': isExpired(apiKey) }">
                {{ expiry(apiKey) }}
              </td>
              <td class="text-right text-no-wrap">
                <template v-if="confirming === apiKey.id">
                  <v-btn size="small" color="error" variant="flat" class="mr-1 revoke-now" @click="deleteUserApiKey(apiKey)">Revoke now</v-btn>
                  <v-btn size="small" variant="text" @click="confirming = null">Keep</v-btn>
                </template>
                <v-btn
                  v-else
                  size="small"
                  variant="text"
                  color="error"
                  prepend-icon="mdi-key-remove"
                  :aria-label="`Revoke ${apiKey.display_name}`"
                  @click="confirming = apiKey.id"
                  >Revoke</v-btn
                >
              </td>
            </tr>
          </tbody>
        </v-table>
        <p v-else class="text-body-2 text-medium-emphasis">You have no API keys.</p>
      </v-card-text>
    </v-card>
  </v-dialog>

  <v-dialog v-model="showApiKeyContent" persistent width="640">
    <v-card class="pa-2">
      <v-card-title>API key created</v-card-title>
      <v-card-text>
        <v-alert type="warning" variant="tonal" density="compact" class="mb-4">
          This is the only time the key is shown. Copy it now and keep it somewhere safe.
        </v-alert>
        <v-textarea
          :model-value="apiKeyContent && apiKeyContent.token"
          label="Key"
          variant="outlined"
          readonly
          rows="3"
          auto-grow
          class="mono key-field"
          @focus="$event.target.select()"
        ></v-textarea>
      </v-card-text>
      <v-card-actions>
        <v-spacer></v-spacer>
        <v-btn variant="text" @click="closeKey()">Done</v-btn>
        <v-btn color="primary" variant="flat" prepend-icon="mdi-content-copy" @click="copyToClipboard(apiKeyContent)">Copy key</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>

  <v-menu>
    <template v-slot:activator="{ props }">
      <!-- A real button, so the menu can be reached with Tab. -->
      <button v-bind="props" type="button" class="tt-profile-btn" :aria-label="`Account menu for ${user ? user.display_name : 'you'}`">
        <profile-picture v-if="user" :user="user" :size="size" />
      </button>
    </template>
    <v-list width="240">
      <v-list-item v-if="user" lines="two" class="mb-1">
        <v-list-item-title>{{ user.display_name }}</v-list-item-title>
        <v-list-item-subtitle class="text-capitalize">{{ role }}<span v-if="readOnly"> (read-only)</span></v-list-item-subtitle>
      </v-list-item>
      <v-list-item v-if="canSeeAdmin" :to="{ name: 'admin' }">
        <template v-slot:prepend>
          <v-icon size="small">mdi-shield-account-outline</v-icon>
        </template>
        <v-list-item-title>{{ role === "admin" ? "Admin" : "Audit log" }}</v-list-item-title>
      </v-list-item>
      <v-list-item @click="openKeys()">
        <template v-slot:prepend>
          <v-icon size="small">mdi-key-outline</v-icon>
        </template>
        <v-list-item-title>API keys</v-list-item-title>
      </v-list-item>
      <v-list-item @click="logout()">
        <template v-slot:prepend>
          <v-icon size="small">mdi-logout</v-icon>
        </template>
        <v-list-item-title>Sign out</v-list-item-title>
      </v-list-item>
    </v-list>
  </v-menu>
</template>

<script>
import axios from "axios";
import RestApiClient from "@/RestApiClient";
import settings from "@/settings";
import { useUserStore } from "@/stores/user";
import ProfilePicture from "./ProfilePicture.vue";

export default {
  props: {
    size: String,
  },
  components: {
    ProfilePicture,
  },
  data() {
    return {
      userStore: useUserStore(),
      apiKeys: [],
      newApiKey: {
        displayName: "",
      },
      apiKeyContent: null,
      showApiKeysDialog: false,
      showApiKeysForm: false,
      showApiKeyContent: false,
      showSnackbar: false,
      snackbarText: "",
      snackbarColor: undefined,
      confirming: null,
      creating: false,
    };
  },
  computed: {
    user() {
      return this.userStore.user;
    },
    role() {
      if (!this.user) return "";
      return this.user.is_admin ? "admin" : this.user.role || "analyst";
    },
    readOnly() {
      return ["auditor", "viewer"].includes(this.role);
    },
    canSeeAdmin() {
      return ["admin", "lead", "auditor"].includes(this.role);
    },
    logoutUrl() {
      return settings.apiServerUrl + "/auth/logout";
    },
  },
  methods: {
    toast(text, color) {
      this.snackbarText = text;
      this.snackbarColor = color;
      this.showSnackbar = true;
    },
    logout() {
      axios
        .delete(this.logoutUrl, { withCredentials: true })
        .then(() => {
          sessionStorage.removeItem("csrfToken");
          window.location.href = "/welcome"; // signed out: back to the landing page
        })
        .catch(() => {
          this.toast("Sign out failed. Is the server running?", "error");
        });
    },
    openKeys() {
      this.confirming = null;
      this.showApiKeysDialog = true;
      this.getApiKeys();
    },
    getApiKeys() {
      RestApiClient.getUserApiKeys()
        .then((response) => {
          this.apiKeys = response;
        })
        .catch(() => {});
    },
    createApiKey() {
      const name = this.newApiKey.displayName.trim();
      if (!name) return;
      const expireMinutes = 10080; // 7 days (the server may set its own lifetime)
      this.creating = true;
      RestApiClient.createUserApiKey(name, expireMinutes)
        .then((response) => {
          this.getApiKeys();
          this.showApiKeysForm = false;
          this.showApiKeysDialog = false;
          this.newApiKey.displayName = "";
          this.apiKeyContent = response;
          this.showApiKeyContent = true;
        })
        .catch((error) => {
          this.toast(error?.response?.data?.detail || "The key was not created.", "error");
        })
        .finally(() => {
          this.creating = false;
        });
    },
    deleteUserApiKey(apiKey) {
      RestApiClient.deleteUserApiKey(apiKey.id)
        .then(() => {
          this.confirming = null;
          this.toast(`Revoked "${apiKey.display_name}".`);
          this.getApiKeys();
        })
        .catch(() => {
          this.toast(`"${apiKey.display_name}" could not be revoked. Try again.`, "error");
        });
    },
    // token_exp comes as naive UTC.
    expiryDate(apiKey) {
      const raw = apiKey.token_exp;
      if (!raw) return null;
      return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(raw) ? raw : raw + "Z");
    },
    isExpired(apiKey) {
      const date = this.expiryDate(apiKey);
      return !!date && date.getTime() < Date.now();
    },
    expiry(apiKey) {
      const date = this.expiryDate(apiKey);
      if (!date) return "—";
      const text = this.$filters ? this.$filters.formatTime(date.toISOString()) : date.toISOString();
      return this.isExpired(apiKey) ? `expired ${text}` : text;
    },
    closeKey() {
      this.apiKeyContent = null;
      this.showApiKeyContent = false;
    },
    copyToClipboard(apiKey) {
      if (!apiKey) return;
      const done = () => this.toast(`Copied "${apiKey.display_name}" to the clipboard.`);
      const failed = () => this.toast("The browser blocked the clipboard. Select the key and copy it by hand.", "warning");
      try {
        navigator.clipboard.writeText(apiKey.token).then(done, failed);
      } catch {
        failed(); // no clipboard API outside https or localhost
      }
    },
  },
};
</script>

<style scoped>
.tt-profile-btn {
  display: inline-flex;
  border-radius: 50%;
  padding: 0;
  background: none;
  border: 0;
  cursor: pointer;
}
.tt-profile-btn:focus-visible {
  outline: 2px solid #ffd400;
  outline-offset: 2px;
}
.mono,
.key-field :deep(textarea) {
  font-family: var(--tt-font-mono, ui-monospace, monospace);
}
.key-field :deep(textarea) {
  font-size: 12px;
  word-break: break-all;
}
</style>
