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

    <v-breadcrumbs style="font-size: 0.8125rem" density="compact" class="ml-n4 mt-n3">
        <v-breadcrumbs-item exact :to="{ name: 'home' }">Home</v-breadcrumbs-item>
        <v-breadcrumbs-divider></v-breadcrumbs-divider>
        <v-breadcrumbs-item>{{ pageTitle }}</v-breadcrumbs-item>
    </v-breadcrumbs>

    <div class="d-flex align-center flex-wrap ga-3 mb-4">
      <h1 class="page-title" style="font-size: 1.5em">{{ pageTitle }}</h1>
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

    <v-alert v-if="!isAdmin && !canReadAudit" type="info" variant="tonal" class="no-access">
      Your role ({{ myRole }}) cannot open the admin page or the audit log. Ask an admin if you need access.
      <template #append><v-btn variant="text" :to="{ name: 'home' }">Back to the dashboard</v-btn></template>
    </v-alert>

    <template v-else>
      <v-tabs v-if="isAdmin" v-model="tab" class="mb-4" color="primary" show-arrows>
        <v-tab value="users">
          Users
          <v-chip v-if="pendingCount" size="x-small" color="error" class="ml-2" :title="`${pendingCount} pending or disabled`">{{
            pendingCount
          }}</v-chip>
        </v-tab>
        <v-tab value="groups">Groups</v-tab>
        <v-tab value="templates">Templates</v-tab>
        <v-tab value="workers">Workers</v-tab>
        <v-tab value="maintenance">Maintenance</v-tab>
        <v-tab value="audit">Audit log</v-tab>
      </v-tabs>

      <!-- TetraTrace — b1tw1z:3: admin tabs (QA pass A) -->
      <AdminGroups v-if="tab === 'groups' && isAdmin" @notify="notify" />
      <AdminTemplates v-if="tab === 'templates' && isAdmin" @notify="notify" />
      <AdminWorkers v-if="tab === 'workers' && isAdmin" />
      <AdminMaintenance v-if="tab === 'maintenance' && isAdmin" @notify="notify" />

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
                  :aria-label="`Role of ${u.username}`"
                  :items="roleItems"
                  density="compact"
                  variant="outlined"
                  hide-details
                  :disabled="isMe(u)"
                  :title="isMe(u) ? 'You cannot change your own role' : undefined"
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
                  v-else-if="!isMe(u)"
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
      <div v-if="tab === 'audit' && canReadAudit" class="audit">
        <div class="d-flex flex-wrap align-center ga-3 mb-3">
          <v-text-field
            v-model="auditFilter.username"
            label="User (exact)"
            density="compact"
            variant="outlined"
            hide-details
            clearable
            prepend-inner-icon="mdi-account-search-outline"
            style="max-width: 240px"
            class="audit-user"
            @keyup.enter="loadAudit(0)"
            @click:clear="clearUserFilter()"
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
            class="audit-action"
            @update:model-value="loadAudit(0)"
          ></v-select>
          <v-btn variant="text" prepend-icon="mdi-refresh" :loading="auditLoading" @click="loadAudit(auditOffset)">Refresh</v-btn>
          <v-spacer></v-spacer>
          <span class="text-caption text-medium-emphasis audit-range" role="status">{{ auditRangeText }}</span>
          <v-btn
            variant="outlined"
            class="custom-border-color"
            size="small"
            prepend-icon="mdi-chevron-left"
            :disabled="auditOffset === 0 || auditLoading"
            aria-label="Newer entries"
            @click="loadAudit(Math.max(0, auditOffset - auditPageSize))"
            >Newer</v-btn
          >
          <v-btn
            variant="outlined"
            class="custom-border-color"
            size="small"
            append-icon="mdi-chevron-right"
            :disabled="!auditHasMore || auditLoading"
            aria-label="Older entries"
            @click="loadAudit(auditOffset + auditPageSize)"
            >Older</v-btn
          >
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
                <td class="request">
                  <div class="mono request-line" :title="`${e.method} ${e.path}`">{{ e.method }} {{ e.path }}</div>
                  <div v-if="e.detail" class="text-caption text-medium-emphasis detail">{{ e.detail }}</div>
                </td>
                <td>
                  <span :class="e.status_code >= 400 ? 'text-error' : ''">{{
                    e.status_code
                  }}</span>
                </td>
                <td class="mono">{{ e.ip_address }}</td>
              </tr>
              <tr v-if="!audit.length">
                <td colspan="6" class="text-medium-emphasis">
                  {{ auditLoading ? "Loading…" : auditFiltered ? "No entries match these filters." : "No entries." }}
                </td>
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
        <v-form @submit.prevent="createUser()">
          <v-card-text>
            <v-text-field v-model="form.username" label="Username" variant="outlined" class="mb-2" autofocus></v-text-field>
            <v-text-field v-model="form.display_name" label="Display name (optional)" variant="outlined" class="mb-2"></v-text-field>
            <v-text-field v-model="form.password" label="Password (10+ characters)" type="password" variant="outlined" class="mb-2" autocomplete="new-password"></v-text-field>
            <v-select v-model="form.role" :items="roleItems" label="Role" variant="outlined"></v-select>
          </v-card-text>
          <v-card-actions>
            <v-spacer></v-spacer>
            <v-btn variant="text" @click="createDialog = false">Cancel</v-btn>
            <v-btn type="submit" color="primary" variant="flat" :disabled="!canCreate">Create</v-btn>
          </v-card-actions>
        </v-form>
      </v-card>
    </v-dialog>

    <!-- Reset password -->
    <v-dialog v-model="passwordDialog" width="420">
      <v-card class="pa-2">
        <v-card-title>Reset password for {{ passwordUser && passwordUser.username }}</v-card-title>
        <v-form @submit.prevent="resetPassword()">
          <v-card-text>
            <v-text-field v-model="newPassword" label="New password (10+ characters)" type="password" variant="outlined" autocomplete="new-password" autofocus></v-text-field>
          </v-card-text>
          <v-card-actions>
            <v-spacer></v-spacer>
            <v-btn variant="text" @click="passwordDialog = false">Cancel</v-btn>
            <v-btn type="submit" color="primary" variant="flat" :disabled="newPassword.length < 10">Set password</v-btn>
          </v-card-actions>
        </v-form>
      </v-card>
    </v-dialog>
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import { useUserStore } from "@/stores/user";
import AdminGroups from "@/components/admin/AdminGroups.vue";
import AdminTemplates from "@/components/admin/AdminTemplates.vue";
import AdminWorkers from "@/components/admin/AdminWorkers.vue";
import AdminMaintenance from "@/components/admin/AdminMaintenance.vue";

const AUDIT_READERS = ["admin", "lead", "auditor"];
export const ADMIN_TABS = ["users", "groups", "templates", "workers", "maintenance", "audit"];
const AUDIT_PAGE_SIZE = 50;

/** UUIDs come with dashes from /admin/users and without from /users/me. */
export function sameUuid(a, b) {
  const norm = (v) => String(v || "").replace(/-/g, "").toLowerCase();
  return !!a && !!b && norm(a) === norm(b);
}

export default {
  name: "AdminPage",
  components: { AdminGroups, AdminTemplates, AdminWorkers, AdminMaintenance },
  data() {
    return {
      userStore: useUserStore(),
      tab: null,
      users: [],
      roles: [],
      audit: [],
      auditFilter: { username: "", action: null },
      auditActions: [
        "login", "login.locked", "login.unlock", "register", "api.write", "admin.change",
        "file.download", "case.export", "report.download", "evidence.verify",
      ],
      auditOffset: 0,
      auditPageSize: AUDIT_PAGE_SIZE,
      auditHasMore: false,
      auditLoading: false,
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
    // Leads and auditors only get the audit log, and the top bar calls the page that.
    pageTitle() {
      return this.isAdmin || !this.canReadAudit ? "Admin" : "Audit log";
    },
    canCreate() {
      return !!this.form.username.trim() && this.form.password.length >= 10;
    },
    auditFiltered() {
      return !!(this.auditFilter.username || this.auditFilter.action);
    },
    auditRangeText() {
      if (!this.audit.length) return "";
      return `Entries ${this.auditOffset + 1}–${this.auditOffset + this.audit.length}${this.auditHasMore ? "" : " (oldest)"}`;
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
      // Hide first so a second message right after the first still shows up.
      this.snackbar = { ...this.snackbar, show: false };
      this.$nextTick(() => (this.snackbar = { show: true, text, color }));
    },
    errorText(error) {
      const detail = error && error.response && error.response.data && error.response.data.detail;
      return (Array.isArray(detail) ? detail[0] && detail[0].msg : detail) || "Something went wrong.";
    },
    isMe(user) {
      return sameUuid(user.uuid, this.me.uuid) || (!!this.me.username && user.username === this.me.username);
    },
    async loadUsers() {
      if (!this.isAdmin) return;
      [this.roles, this.users] = await Promise.all([
        RestApiClient.getPlatformRoles(),
        RestApiClient.getAdminUsers(),
      ]);
    },
    async loadAudit(offset = 0) {
      if (!this.canReadAudit) return;
      // One extra row tells whether there is an older page.
      const params = { limit: this.auditPageSize + 1, offset };
      const username = (this.auditFilter.username || "").trim();
      if (username) params.username = username;
      if (this.auditFilter.action) params.action = this.auditFilter.action;
      this.auditLoading = true;
      try {
        const rows = await RestApiClient.getAuditLog(params);
        this.auditHasMore = rows.length > this.auditPageSize;
        this.audit = rows.slice(0, this.auditPageSize);
        this.auditOffset = offset;
      } catch (error) {
        this.notify(this.errorText(error), "error");
      } finally {
        this.auditLoading = false;
      }
    },
    clearUserFilter() {
      this.auditFilter.username = "";
      this.loadAudit(0);
    },
    async update(user, changes) {
      try {
        const updated = await RestApiClient.updateAdminUser(user.uuid, changes);
        Object.assign(user, updated);
        let text = `${user.username} updated.`;
        if (changes.role) text = `${user.username} is now ${updated.role}.`;
        else if (changes.is_active === true) text = `${user.username} can sign in now.`;
        else if (changes.is_active === false) text = `${user.username} is disabled and cannot sign in.`;
        this.notify(text);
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
      if (!this.canCreate) return;
      try {
        const created = await RestApiClient.createAdminUser({ ...this.form, username: this.form.username.trim() });
        this.createDialog = false;
        this.notify(`${created.username || this.form.username} created as ${created.role || this.form.role}.`);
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
      if (this.newPassword.length < 10) return;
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
  watch: {
    tab(value, old) {
      // Keep the tab in the address (?tab=workers) so it survives a reload and can be linked.
      if (!value || !old || !this.$route || !this.$router) return;
      const query = { ...this.$route.query, tab: value === "users" ? undefined : value };
      this.$router.replace({ query }).catch(() => {});
    },
  },
  async mounted() {
    if (!this.userStore.user) await this.userStore.setUser();
    const wanted = this.$route && this.$route.query && this.$route.query.tab;
    if (!this.isAdmin) this.tab = "audit";
    else this.tab = ADMIN_TABS.includes(wanted) ? wanted : "users";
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
.request-line {
  max-width: 420px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.detail {
  max-width: 420px;
  white-space: normal;
}
.table-scroll {
  overflow-x: auto;
}
</style>
