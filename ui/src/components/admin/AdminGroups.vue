<!-- TetraTrace — b1tw1z:3 -->
<!-- Admin > Groups: teams that cases can be shared with (Share on a case folder).
     Create and delete groups, add and remove members. "Everyone" is built in. -->
<template>
  <div class="admin-groups">
    <div class="d-flex align-center flex-wrap ga-3 mb-4">
      <p class="text-body-2 text-medium-emphasis mb-0">
        Share a case with a group from the case's Share button; every member then sees it with the group's role.
      </p>
      <v-spacer></v-spacer>
      <v-btn color="primary" variant="flat" prepend-icon="mdi-account-multiple-plus-outline" @click="openCreate()"
        >New group</v-btn
      >
    </div>

    <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mb-4">
      {{ error }}
      <template #append><v-btn variant="text" size="small" @click="load()">Try again</v-btn></template>
    </v-alert>

    <div v-if="loading && !groups.length" class="text-medium-emphasis pa-4">Loading groups…</div>

    <v-card
      v-for="g in groups"
      :key="g.name"
      variant="outlined"
      class="custom-border-color group-card mb-3"
      :data-group="g.name"
    >
      <div class="d-flex align-center flex-wrap ga-2 pa-4 pb-2">
        <v-icon size="20" class="mr-1">{{ g.name === everyone ? "mdi-earth" : "mdi-account-group-outline" }}</v-icon>
        <span class="font-weight-medium group-name">{{ g.name }}</span>
        <v-chip size="x-small" variant="tonal" class="ml-1">{{ members(g).length }} member{{ members(g).length === 1 ? "" : "s" }}</v-chip>
        <v-chip v-if="g.name === everyone" size="x-small" variant="outlined" class="ml-1">built in</v-chip>
        <v-spacer></v-spacer>
        <v-btn
          v-if="g.name !== everyone"
          size="small"
          variant="text"
          color="error"
          prepend-icon="mdi-delete-outline"
          class="delete-btn"
          @click="confirmDelete = g"
          >Delete</v-btn
        >
      </div>
      <div v-if="g.description" class="px-4 text-body-2 text-medium-emphasis">{{ g.description }}</div>
      <div class="px-4 pb-4 pt-2">
        <template v-if="g.name === everyone">
          <span class="text-body-2 text-medium-emphasis">Every account is a member; it cannot be changed here.</span>
        </template>
        <template v-else>
          <div class="d-flex flex-wrap ga-2 mb-3 members">
            <v-chip
              v-for="u in members(g)"
              :key="u.username"
              size="small"
              closable
              :close-label="`Remove ${u.username} from ${g.name}`"
              :disabled="busy === g.name"
              @click:close="removeMember(g, u.username)"
              ><span class="mono">{{ u.username }}</span></v-chip
            >
            <span v-if="!members(g).length" class="text-body-2 text-medium-emphasis">No members yet.</span>
          </div>
          <div class="d-flex align-center ga-2 add-row">
            <v-autocomplete
              v-model="adding[g.name]"
              v-model:search="searching[g.name]"
              :items="candidates(g)"
              label="Add members"
              density="compact"
              variant="outlined"
              multiple
              chips
              closable-chips
              hide-details
              style="max-width: 420px"
            ></v-autocomplete>
            <v-btn
              variant="outlined"
              class="custom-border-color add-btn"
              :disabled="!(adding[g.name] || []).length"
              :loading="busy === g.name"
              @click="addMembers(g)"
              >Add</v-btn
            >
          </div>
        </template>
      </div>
    </v-card>

    <!-- New group -->
    <v-dialog v-model="createDialog" width="480">
      <v-card class="pa-2">
        <v-card-title>New group</v-card-title>
        <v-form @submit.prevent="createGroup()">
          <v-card-text>
            <v-text-field
              v-model="form.name"
              label="Name"
              variant="outlined"
              class="mb-2"
              autofocus
              :error-messages="nameError ? [nameError] : []"
            ></v-text-field>
            <v-text-field v-model="form.description" label="Description (optional)" variant="outlined" class="mb-2"></v-text-field>
            <v-autocomplete
              v-model="form.users"
              :items="allUsernames"
              label="Members (optional)"
              variant="outlined"
              multiple
              chips
              closable-chips
            ></v-autocomplete>
          </v-card-text>
          <v-card-actions>
            <v-spacer></v-spacer>
            <v-btn variant="text" @click="createDialog = false">Cancel</v-btn>
            <v-btn type="submit" color="primary" variant="flat" :loading="creating" :disabled="!form.name.trim() || !!nameError"
              >Create group</v-btn
            >
          </v-card-actions>
        </v-form>
      </v-card>
    </v-dialog>

    <!-- Delete group -->
    <v-dialog :model-value="!!confirmDelete" width="440" @update:model-value="(v) => !v && (confirmDelete = null)">
      <v-card v-if="confirmDelete" class="pa-2">
        <v-card-title>Delete {{ confirmDelete.name }}?</v-card-title>
        <v-card-text>
          Cases shared with this group stop being shared with it.
          {{ memberNote(confirmDelete) }}
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="confirmDelete = null">Cancel</v-btn>
          <v-btn color="error" variant="flat" :loading="deleting" @click="deleteGroup()">Delete group</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";

const EVERYONE = "Everyone";

export default {
  name: "AdminGroups",
  emits: ["notify"],
  data: () => ({
    everyone: EVERYONE,
    groups: [],
    memberMap: {},
    users: [],
    loading: false,
    error: "",
    adding: {},
    searching: {},
    busy: null,
    createDialog: false,
    creating: false,
    form: { name: "", description: "", users: [] },
    confirmDelete: null,
    deleting: false,
  }),
  computed: {
    allUsernames() {
      return this.users.filter((u) => u.is_active).map((u) => u.username).sort();
    },
    nameError() {
      const name = this.form.name.trim();
      if (name && this.groups.some((g) => g.name.toLowerCase() === name.toLowerCase())) return "A group with this name exists.";
      if (/[/?#%]/.test(name)) return "Use letters, digits, spaces, dot, dash or underscore.";
      return "";
    },
  },
  mounted() {
    this.load();
  },
  methods: {
    errorText(error) {
      const detail = error?.response?.data?.detail;
      return (Array.isArray(detail) ? detail[0]?.msg : detail) || "Something went wrong.";
    },
    members(group) {
      return this.memberMap[group.name] || [];
    },
    memberNote(group) {
      const n = this.members(group).length;
      if (!n) return "It has no members.";
      return n === 1
        ? "Its one member keeps their account and any other access."
        : `Its ${n} members keep their accounts and any other access.`;
    },
    candidates(group) {
      const inGroup = new Set(this.members(group).map((u) => u.username));
      return this.allUsernames.filter((name) => !inGroup.has(name));
    },
    async load() {
      this.loading = true;
      this.error = "";
      try {
        const [groups, users] = await Promise.all([RestApiClient.getGroups(), RestApiClient.getAdminUsers()]);
        this.users = users;
        groups.sort((a, b) => (a.name === EVERYONE ? -1 : b.name === EVERYONE ? 1 : a.name.localeCompare(b.name)));
        const lists = await Promise.all(groups.map((g) => RestApiClient.getGroupUsers(g.name).catch(() => [])));
        const map = {};
        groups.forEach((g, i) => (map[g.name] = lists[i].filter((u) => !u.is_robot)));
        this.memberMap = map;
        this.groups = groups;
      } catch (error) {
        this.error = `Groups could not be loaded: ${this.errorText(error)}`;
      } finally {
        this.loading = false;
      }
    },
    async refreshMembers(group) {
      this.memberMap = { ...this.memberMap, [group.name]: await RestApiClient.getGroupUsers(group.name) };
    },
    openCreate() {
      this.form = { name: "", description: "", users: [] };
      this.createDialog = true;
    },
    async createGroup() {
      const name = this.form.name.trim();
      if (!name || this.nameError) return;
      this.creating = true;
      try {
        const group = await RestApiClient.createGroup(name, this.form.description.trim(), this.form.users);
        this.createDialog = false;
        this.$emit("notify", `Group ${group.name} created.`);
        await this.load();
      } catch (error) {
        this.$emit("notify", this.errorText(error), "error");
      } finally {
        this.creating = false;
      }
    },
    async addMembers(group) {
      const names = this.adding[group.name] || [];
      if (!names.length) return;
      this.busy = group.name;
      try {
        await RestApiClient.addGroupUsers(group.name, names);
        this.adding = { ...this.adding, [group.name]: [] };
        this.searching = { ...this.searching, [group.name]: "" };
        await this.refreshMembers(group);
        this.$emit("notify", `Added ${names.join(", ")} to ${group.name}.`);
      } catch (error) {
        this.$emit("notify", this.errorText(error), "error");
      } finally {
        this.busy = null;
      }
    },
    async removeMember(group, username) {
      this.busy = group.name;
      try {
        await RestApiClient.removeGroupUsers(group.name, [username]);
        await this.refreshMembers(group);
        this.$emit("notify", `Removed ${username} from ${group.name}.`);
      } catch (error) {
        this.$emit("notify", this.errorText(error), "error");
      } finally {
        this.busy = null;
      }
    },
    async deleteGroup() {
      const group = this.confirmDelete;
      this.deleting = true;
      try {
        await RestApiClient.deleteGroup(group.name);
        this.confirmDelete = null;
        this.$emit("notify", `Group ${group.name} deleted.`);
        await this.load();
      } catch (error) {
        this.$emit("notify", this.errorText(error), "error");
      } finally {
        this.deleting = false;
      }
    },
  },
};
</script>

<style scoped>
.mono {
  font-family: var(--tt-font-mono, ui-monospace, monospace);
}
</style>
