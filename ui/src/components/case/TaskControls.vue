<!-- TetraTrace — b1tw1z:3 -->
<!-- Cancel a running task or retry a failed one, from the workflow tree and the canvas.
     Cancel asks first (it also stops the tasks waiting on this one). Emits "changed"
     with the server's answer so the parent reloads the workflow and shows the new state. -->
<template>
  <span v-if="enabled && (showCancel || showRetry)" class="task-controls" @mousedown.stop @click.stop>
    <v-btn
      v-if="showCancel"
      size="x-small"
      variant="outlined"
      color="error"
      class="text-none"
      prepend-icon="mdi-stop-circle-outline"
      :loading="busy"
      :disabled="busy"
      :aria-label="`Cancel ${taskName}`"
      title="Stop this task and the tasks waiting on it"
      @click.stop="confirmOpen = true"
      >Cancel</v-btn
    >
    <v-btn
      v-if="showRetry"
      size="x-small"
      variant="outlined"
      class="text-none custom-border-color"
      prepend-icon="mdi-restart"
      :loading="busy"
      :disabled="busy"
      :aria-label="`Retry ${taskName}`"
      title="Run this task again, with its children, on the same input"
      @click.stop="retry"
      >Retry</v-btn
    >

    <v-dialog v-model="confirmOpen" width="440">
      <v-card>
        <v-card-title class="pt-4">Cancel this task?</v-card-title>
        <v-card-text>
          <strong>{{ taskName }}</strong> stops now. Tasks that wait for its output are cancelled
          too. Files it already wrote stay. You can retry it later.
        </v-card-text>
        <v-card-actions>
          <v-spacer></v-spacer>
          <v-btn variant="text" class="text-none" @click="confirmOpen = false">Keep running</v-btn>
          <v-btn variant="flat" color="error" class="text-none" :loading="busy" @click="cancel">Cancel task</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </span>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import { canCancel, canRetry } from "./taskControl";

export default {
  name: "TaskControls",
  inject: { canControlTasks: { default: true } },
  props: {
    task: { type: Object, default: null },
    folderId: { type: [Number, String], default: null },
    workflowId: { type: [Number, String], default: null },
    taskName: { type: String, default: "this task" },
  },
  emits: ["changed"],
  data: () => ({ busy: false, confirmOpen: false }),
  computed: {
    enabled() {
      const allowed = typeof this.canControlTasks === "object" && this.canControlTasks !== null && "value" in this.canControlTasks
        ? this.canControlTasks.value
        : this.canControlTasks;
      return !!(allowed && this.folderId && this.workflowId);
    },
    showCancel() {
      return canCancel(this.task);
    },
    showRetry() {
      return canRetry(this.task);
    },
  },
  methods: {
    async cancel() {
      await this.run("cancel", () => RestApiClient.cancelTask(this.folderId, this.workflowId, this.task.id), "Task cancelled");
      this.confirmOpen = false;
    },
    async retry() {
      await this.run("retry", () => RestApiClient.retryTask(this.folderId, this.workflowId, this.task.id), "Task queued again");
    },
    async run(action, call, message) {
      if (this.busy) return;
      this.busy = true;
      try {
        const response = await call();
        this.$emit("changed", { action, response });
        this.$eventBus?.emit("showSnackbar", { message, color: "success" });
      } catch (error) {
        const detail = error?.response?.data?.detail;
        const status = error?.response?.status;
        this.$eventBus?.emit("showSnackbar", {
          message:
            (action === "cancel" ? "Could not cancel the task" : "Could not retry the task") +
            (typeof detail === "string" ? `: ${detail}` : status ? ` (HTTP ${status}).` : "."),
          color: "error",
          timeout: 8000,
        });
        // 409: it finished (or changed) meanwhile; reload so the buttons match reality.
        if (status === 409) this.$emit("changed", { action, response: null });
      } finally {
        this.busy = false;
      }
    },
  },
};
</script>

<style scoped>
.task-controls {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  margin-inline-start: 8px;
  vertical-align: middle;
}
</style>
