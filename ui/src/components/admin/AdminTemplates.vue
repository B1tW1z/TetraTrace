<!-- TetraTrace — b1tw1z:3 -->
<!-- Admin > Templates: the workflow templates offered in "Create workflow". Rename them,
     change their description, or delete them (workflows already made from one keep working). -->
<template>
  <div class="admin-templates">
    <div class="d-flex align-center flex-wrap ga-3 mb-4">
      <p class="text-body-2 text-medium-emphasis mb-0">
        New templates are saved from a workflow ("Save workflow as template" in a case).
      </p>
      <v-spacer></v-spacer>
      <v-text-field
        v-model="filter"
        label="Filter"
        density="compact"
        variant="outlined"
        prepend-inner-icon="mdi-magnify"
        hide-details
        clearable
        style="max-width: 260px"
      ></v-text-field>
    </div>

    <v-alert v-if="error" type="error" variant="tonal" density="compact" class="mb-4">
      {{ error }}
      <template #append><v-btn variant="text" size="small" @click="load()">Try again</v-btn></template>
    </v-alert>

    <div class="table-scroll">
      <v-table class="custom-border-color" density="comfortable">
        <thead>
          <tr>
            <th>Template</th>
            <th>Runs</th>
            <th>Owner</th>
            <th>Created</th>
            <th class="text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="t in shown" :key="t.id" :data-template="t.id">
            <td>
              <div class="font-weight-medium">{{ t.display_name }}</div>
              <div class="text-caption text-medium-emphasis">{{ t.description || "No description" }}</div>
            </td>
            <td>
              <span class="text-body-2">{{ t.tasks }} task{{ t.tasks === 1 ? "" : "s" }}</span>
              <div class="text-caption text-medium-emphasis mono">{{ t.workers.join(", ") || "—" }}</div>
            </td>
            <td class="mono">{{ ownerName(t.user_id) }}</td>
            <td class="text-no-wrap">{{ t.created_at ? formatTime(t.created_at) : "—" }}</td>
            <td class="text-right text-no-wrap">
              <v-btn size="small" variant="text" prepend-icon="mdi-pencil-outline" class="edit-btn" @click="openEdit(t)">Edit</v-btn>
              <v-btn size="small" variant="text" color="error" prepend-icon="mdi-delete-outline" class="delete-btn" @click="confirmDelete = t"
                >Delete</v-btn
              >
            </td>
          </tr>
          <tr v-if="!loading && !shown.length">
            <td colspan="5" class="text-medium-emphasis">
              {{ templates.length ? "No template matches the filter." : "No templates yet." }}
            </td>
          </tr>
          <tr v-if="loading && !templates.length">
            <td colspan="5" class="text-medium-emphasis">Loading templates…</td>
          </tr>
        </tbody>
      </v-table>
    </div>

    <!-- Edit -->
    <v-dialog v-model="editDialog" width="520">
      <v-card v-if="editing" class="pa-2">
        <v-card-title>Edit template</v-card-title>
        <v-form @submit.prevent="save()">
          <v-card-text>
            <v-text-field
              v-model="form.display_name"
              label="Name"
              variant="outlined"
              class="mb-2"
              autofocus
              :error-messages="form.display_name.trim() ? [] : ['A name is required.']"
            ></v-text-field>
            <v-textarea v-model="form.description" label="Description" variant="outlined" rows="3" auto-grow></v-textarea>
          </v-card-text>
          <v-card-actions>
            <v-spacer></v-spacer>
            <v-btn variant="text" @click="editDialog = false">Cancel</v-btn>
            <v-btn type="submit" color="primary" variant="flat" :loading="saving" :disabled="!form.display_name.trim()">Save</v-btn>
          </v-card-actions>
        </v-form>
      </v-card>
    </v-dialog>

    <!-- Delete -->
    <v-dialog :model-value="!!confirmDelete" width="440" @update:model-value="(v) => !v && (confirmDelete = null)">
      <v-card v-if="confirmDelete" class="pa-2">
        <v-card-title>Delete “{{ confirmDelete.display_name }}”?</v-card-title>
        <v-card-text>
          It leaves the template list and cannot start new workflows. Workflows already made from it are not changed.
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" @click="confirmDelete = null">Cancel</v-btn>
          <v-btn color="error" variant="flat" class="confirm-delete" :loading="deleting" @click="remove()">Delete template</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import { templateTasks, templateWorkers } from "./templates";

export default {
  name: "AdminTemplates",
  emits: ["notify"],
  data: () => ({
    templates: [],
    owners: {},
    loading: false,
    error: "",
    filter: "",
    editDialog: false,
    editing: null,
    form: { display_name: "", description: "" },
    saving: false,
    confirmDelete: null,
    deleting: false,
  }),
  computed: {
    shown() {
      const q = (this.filter || "").trim().toLowerCase();
      if (!q) return this.templates;
      return this.templates.filter((t) =>
        [t.display_name, t.description, ...t.workers].some((s) => (s || "").toLowerCase().includes(q)),
      );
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
    ownerName(id) {
      return this.owners[id] || (id ? `#${id}` : "—");
    },
    async load() {
      this.loading = true;
      this.error = "";
      try {
        const [templates, users] = await Promise.all([
          RestApiClient.getWorkflowTemplates(),
          RestApiClient.getAdminUsers().catch(() => []),
        ]);
        this.owners = Object.fromEntries(users.map((u) => [u.id, u.username]).filter(([id]) => id));
        this.templates = templates
          .map((t) => ({ ...t, tasks: templateTasks(t.spec_json).length, workers: templateWorkers(t.spec_json) }))
          .sort((a, b) => a.display_name.localeCompare(b.display_name));
      } catch (error) {
        this.error = `Templates could not be loaded: ${this.errorText(error)}`;
      } finally {
        this.loading = false;
      }
    },
    openEdit(template) {
      this.editing = template;
      this.form = { display_name: template.display_name, description: template.description || "" };
      this.editDialog = true;
    },
    async save() {
      const name = this.form.display_name.trim();
      if (!name) return;
      this.saving = true;
      try {
        const updated = await RestApiClient.updateWorkflowTemplate(this.editing.id, {
          display_name: name,
          description: this.form.description.trim(),
        });
        Object.assign(this.editing, { display_name: updated.display_name, description: updated.description });
        this.editDialog = false;
        this.$emit("notify", `Template “${updated.display_name}” saved.`);
      } catch (error) {
        this.$emit("notify", this.errorText(error), "error");
      } finally {
        this.saving = false;
      }
    },
    async remove() {
      const template = this.confirmDelete;
      this.deleting = true;
      try {
        await RestApiClient.deleteWorkflowTemplate(template.id);
        this.templates = this.templates.filter((t) => t.id !== template.id);
        this.confirmDelete = null;
        this.$emit("notify", `Template “${template.display_name}” deleted.`);
      } catch (error) {
        this.$emit("notify", this.errorText(error), "error");
      } finally {
        this.deleting = false;
      }
    },
    formatTime(value) {
      return this.$filters ? this.$filters.formatTime(value) : value;
    },
  },
};
</script>

<style scoped>
.table-scroll {
  overflow-x: auto;
}
.mono {
  font-family: var(--tt-font-mono, ui-monospace, monospace);
}
</style>
