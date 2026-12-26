<!--
Copyright 2026 TetraTrace contributors
TetraTrace — b1tw1z:3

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
  <div class="admin-page">
    <v-snackbar v-model="snackbar.show" :color="snackbar.color" location="top">
      {{ snackbar.text }}
    </v-snackbar>

    <v-breadcrumbs density="compact" class="ml-n4 mt-n3">
      <small>
        <v-breadcrumbs-item :to="{ name: 'home' }">Home</v-breadcrumbs-item>
        <v-breadcrumbs-divider></v-breadcrumbs-divider>
        <v-breadcrumbs-item>Admin</v-breadcrumbs-item>
      </small>
    </v-breadcrumbs>

    <div class="d-flex align-center flex-wrap ga-3 mb-4">
      <h2>Admin</h2>
      <v-spacer></v-spacer>
      <v-btn
        v-if="isAdmin && tab === 'users'"
        color="primary"
        variant="flat"
        prepend-icon="mdi-account-plus-outline"
        @click="openCreate()"
        >Create user</v-btn
      >
    </div>

    <p v-if="!isAdmin && !canReadAudit" class="text-medium-emphasis">
      Your role ({{ myRole }}) has no admin access.
    </p>

    <template v-else>
      <v-tabs v-model="tab" class="mb-4" color="primary">
        <v-tab v-if="isAdmin" value="users">
          Users
          <v-chip v-if="pendingCount" size="x-small" color="error" class="ml-2">{{
            pendingCount
          }}</v-chip>
        </v-tab>
        <v-tab v-if="canReadAudit" value="audit">Audit log</v-tab>
      </v-tabs>

      <!-- Users -->
      <div v-if="tab === 'users' && isAdmin">
        <v-alert
          v-if="lockedUsers.length"
          type="warning"
          variant="tonal"
          density="compact"
          class="mb-4 locked-banner"
          >{{ lockedUsers.length }} account{{ lockedUsers.length === 1 ? " is" : "s are" }} locked after
          repeated failed sign-ins: {{ lockedUsers.map((u) => u.username).join(", ") }}. They unlock by
          themselves, or use Unlock.</v-alert
        >
        <v-table class="custom-border-color" density="comfortable">
          <thead>
            <tr>
              <th>User</th>
              <th>Status</th>
              <th style="width: 200px">Role</th>
              <th>Sign-in</th>
              <th class="text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="u in users" :key="u.uuid" :class="{ pending: !u.is_active, locked: !!u.locked_until }">
              <td>
                <div class="font-weight-medium">{{ u.display_name }}</div>
                <div class="text-caption text-medium-emphasis mono">{{ u.username }}</div>
              </td>
              <td>
                <v-chip
                  size="small"
                  :color="u.is_active ? 'success' : 'warning'"
                  variant="tonal"
                  >{{ u.is_active ? "Active" : "Pending / disabled" }}</v-chip
                >
                <v-chip
                  v-if="u.locked_until"
                  size="small"
                  color="error"
                  variant="tonal"
                  class="ml-1 locked-chip"
                  prepend-icon="mdi-lock-outline"
                  :title="`${u.failed_sign_ins || 'Repeated'} failed sign-ins`"
                  >Locked until {{ formatTime(u.locked_until) }}</v-chip
                >
              </td>
              <td>
                <v-select
                  :model-value="u.role"
                  :items="roleItems"
                  density="compact"
                  variant="outlined"
                  hide-details
                  :disabled="u.uuid === me.uuid"
                  @update:model-value="(role) => update(u, { role })"
                ></v-select>
              </td>
              <td class="text-medium-emphasis">{{ u.auth_method }}</td>
              <td class="text-right text-no-wrap">
                <v-btn
                  v-if="u.locked_until"
                  size="small"
                  color="error"
                  variant="flat"
                  class="mr-2 unlock-btn"
                  prepend-icon="mdi-lock-open-variant-outline"
                  :loading="unlocking === u.uuid"
                  @click="unlock(u)"
                  >Unlock</v-btn
                >
                <v-btn
                  v-if="!u.is_active"
                  size="small"
                  color="primary"
                  variant="flat"
                  class="mr-2"
                  @click="update(u, { is_active: true })"
                  >Approve</v-btn
                >
                <v-btn
                  v-else-if="u.uuid !== me.uuid"
                  size="small"
                  variant="text"
                  class="mr-2"
                  @click="update(u, { is_active: false })"
                  >Disable</v-btn
                >
                <v-btn
                  v-if="u.auth_method === 'local'"
                  size="small"
                  variant="text"
                  @click="openPassword(u)"
                  >Reset password</v-btn
                >
              </td>
            </tr>
            <tr v-if="!users.length">
              <td colspan="5" class="text-medium-emphasis">No users yet.</td>
            </tr>
          </tbody>
        </v-table>

        <v-card variant="outlined" class="custom-border-color mt-6 pa-4">
          <div class="font-weight-medium mb-2">Roles</div>
          <div v-for="r in roles" :key="r.name" class="text-body-2 mb-1">
            <span class="mono role-name">{{ r.name }}</span> {{ r.description }}
          </div>
          <div class="text-caption text-medium-emphasis mt-2">
            Folder sharing (Owner / Editor / Viewer) still decides which cases a user sees.
            A read-only role makes every case read-only for that user.
          </div>
        </v-card>
      </div>

      <!-- Audit log -->
      <div v-if="tab === 'audit' && canReadAudit">
        <div class="d-flex flex-wrap ga-3 mb-3">
          <v-text-field
            v-model="auditFilter.username"
            label="User"
            density="compact"
            variant="outlined"
            hide-details
            style="max-width: 220px"
            @keyup.enter="loadAudit()"
          ></v-text-field>
          <v-select
            v-model="auditFilter.action"
            :items="auditActions"
            label="Action"
            density="compact"
            variant="outlined"
            hide-details
            clearable
            style="max-width: 220px"
            @update:model-value="loadAudit()"
          ></v-select>
          <v-btn variant="text" prepend-icon="mdi-refresh" @click="loadAudit()">Refresh</v-btn>
        </div>
        <div class="table-scroll">
          <v-table class="custom-border-color" density="compact">
            <thead>
              <tr>
                <th>Time</th>
                <th>User</th>
                <th>Action</th>
                <th>Request</th>
                <th>Status</th>
                <th>Address</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="e in audit" :key="e.id">
                <td class="text-no-wrap">{{ formatTime(e.created_at) }}</td>
                <td>{{ e.username || "—" }}</td>
                <td><span class="mono">{{ e.action }}</span></td>
                <td class="mono request">{{ e.method }} {{ e.path }}</td>
                <td>
                  <span :class="e.status_code >= 400 ? 'text-error' : ''">{{
                    e.status_code
                  }}</span>
                </td>
                <td class="mono">{{ e.ip_address }}</td>
              </tr>
              <tr v-if="!audit.length">
                <td colspan="6" class="text-medium-emphasis">No entries.</td>
              </tr>
            </tbody>
          </v-table>
        </div>
      </div>
    </template>

    <!-- Create user -->
    <v-dialog v-model="createDialog" width="460">
      <v-card class="pa-2">
        <v-card-title>Create user</v-card-title>
        <v-card-text>
          <v-form @submit.prevent="createUser()">
            <v-text-field v-model="form.username" label="Username" variant="outlined" class="mb-2" autofocus></v-text-field>
            <v-text-field v-model="form.display_name" label="Display name (optional)" variant="outlined" class="mb-2"></v-text-field>
            <v-text-field v-model="form.password" label="Password (10+ characters)" type="password" variant="outlined" class="mb-2"></v-text-field>
            <v-select v-model="form.role" :items="roleItems" label="Role" variant="outlined"></v-select>
          </v-form>
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="createDialog = false">Cancel</v-btn>
          <v-btn color="primary" variant="flat" :disabled="!form.username || form.password.length < 10" @click="createUser()">Create</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>

    <!-- Reset password -->
    <v-dialog v-model="passwordDialog" width="420">
      <v-card class="pa-2">
        <v-card-title>Reset password for {{ passwordUser && passwordUser.username }}</v-card-title>
        <v-card-text>
          <v-text-field v-model="newPassword" label="New password (10+ characters)" type="password" variant="outlined" autofocus></v-text-field>
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="passwordDialog = false">Cancel</v-btn>
          <v-btn color="primary" variant="flat" :disabled="newPassword.length < 10" @click="resetPassword()">Set password</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import { useUserStore } from "@/stores/user";

const AUDIT_READERS = ["admin", "lead", "auditor"];

export default {
  name: "AdminPage",
  data() {
    return {
      userStore: useUserStore(),
      tab: null,
      users: [],
      roles: [],
      audit: [],
      auditFilter: { username: "", action: null },
      auditActions: ["login", "login.locked", "login.unlock", "register", "api.write", "file.download", "admin.change"],
      unlocking: null,
      createDialog: false,
      form: { username: "", display_name: "", password: "", role: "analyst" },
      passwordDialog: false,
      passwordUser: null,
      newPassword: "",
      snackbar: { show: false, text: "", color: "success" },
    };
  },
  computed: {
    me() {
      return this.userStore.user || {};
    },
    myRole() {
      return this.me.is_admin ? "admin" : this.me.role || "analyst";
    },
    isAdmin() {
      return this.myRole === "admin";
    },
    canReadAudit() {
      return AUDIT_READERS.includes(this.myRole);
    },
    roleItems() {
      return this.roles.map((r) => r.name);
    },
    pendingCount() {
      return this.users.filter((u) => !u.is_active).length;
    },
    lockedUsers() {
      return this.users.filter((u) => u.locked_until);
    },
  },
  methods: {
    notify(text, color = "success") {
      this.snackbar = { show: true, text, color };
    },
    errorText(error) {
      return (error.response && error.response.data && error.response.data.detail) || "Something went wrong.";
    },
    async loadUsers() {
      if (!this.isAdmin) return;
      [this.roles, this.users] = await Promise.all([
        RestApiClient.getPlatformRoles(),
        RestApiClient.getAdminUsers(),
      ]);
    },
    async loadAudit() {
      if (!this.canReadAudit) return;
      const params = { limit: 200 };
      if (this.auditFilter.username) params.username = this.auditFilter.username;
      if (this.auditFilter.action) params.action = this.auditFilter.action;
      this.audit = await RestApiClient.getAuditLog(params);
    },
    async update(user, changes) {
      try {
        const updated = await RestApiClient.updateAdminUser(user.uuid, changes);
        Object.assign(user, updated);
        this.notify(`${user.username} updated.`);
        this.users.sort((a, b) => a.is_active - b.is_active);
      } catch (error) {
        this.notify(this.errorText(error), "error");
        this.loadUsers();
      }
    },
    openCreate() {
      this.form = { username: "", display_name: "", password: "", role: "analyst" };
      this.createDialog = true;
    },
    async createUser() {
      try {
        await RestApiClient.createAdminUser(this.form);
        this.createDialog = false;
        this.notify(`${this.form.username} created.`);
        this.loadUsers();
      } catch (error) {
        this.notify(this.errorText(error), "error");
      }
    },
    openPassword(user) {
      this.passwordUser = user;
      this.newPassword = "";
      this.passwordDialog = true;
    },
    async resetPassword() {
      try {
        await RestApiClient.resetUserPassword(this.passwordUser.uuid, this.newPassword);
        this.passwordDialog = false;
        this.notify(`Password reset for ${this.passwordUser.username}.`);
        if (this.passwordUser.locked_until) this.loadUsers(); // a reset also unlocks
      } catch (error) {
        this.notify(this.errorText(error), "error");
      }
    },
    async unlock(user) {
      this.unlocking = user.uuid;
      try {
        await RestApiClient.unlockUser(user.uuid);
        user.locked_until = null;
        user.failed_sign_ins = 0;
        this.notify(`${user.username} can sign in again.`);
      } catch (error) {
        this.notify(this.errorText(error), "error");
      } finally {
        this.unlocking = null;
      }
    },
    formatTime(value) {
      return this.$filters.formatTime(value, true);
    },
  },
  async mounted() {
    if (!this.userStore.user) await this.userStore.setUser();
    this.tab = this.isAdmin ? "users" : "audit";
    try {
      await Promise.all([this.loadUsers(), this.loadAudit()]);
    } catch (error) {
      this.notify(this.errorText(error), "error");
    }
  },
};
</script>

<style scoped>
.admin-page {
  max-width: 1280px;
  margin: 0 auto;
}
tr.pending td {
  background: rgba(var(--v-theme-warning), 0.08);
}
tr.locked td {
  background: rgba(var(--v-theme-error), 0.07);
}
.role-name {
  display: inline-block;
  min-width: 80px;
  font-weight: 500;
}
.request {
  max-width: 420px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.table-scroll {
  overflow-x: auto;
}
</style>
