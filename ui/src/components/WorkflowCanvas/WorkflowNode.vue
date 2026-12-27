<!--
Copyright 2025 Google LLC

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
  <div
    class="workflow-node glass"
    :class="{
      grouped: node.groupId,
      input: node.type === 'Input',
      'group-dragging':
        externalDragGroupId && externalDragGroupId === node.groupId,
      'status-success': node.data && node.data.status_short === 'SUCCESS',
      'status-failure': node.data && node.data.status_short === 'FAILURE' && !isNotApplicableTask,
      'status-progress': node.data && node.data.status_short === 'PROGRESS',
      'status-skipped': node.data && node.data.status_short === 'SKIPPED',
      'status-cancelled': node.data && ['REVOKED', 'REJECTED'].includes(node.data.status_short),
      'status-not-applicable': isNotApplicableTask,
      'light-theme': isLightTheme,
      'dark-theme': !isLightTheme,
    }"
    :style="{
      transform: `translate(${node.x}px, ${node.y}px)`,
    }"
    @mousedown="onMouseDown"
    @mouseenter="$emit('node-hover', node)"
    @mouseleave="$emit('node-leave', node)"
  >
    <v-dialog v-model="showTaskConfigForm" width="600">
      <v-card width="600" class="mx-auto">
        <v-card-title>Config for {{ node.label }}</v-card-title>
        <v-card-text>
          <task-config-form
            :fields="node.data.task_config"
            @save="saveTaskConfig($event)"
            @cancel="showTaskConfigForm = false"
          ></task-config-form>
        </v-card-text>
      </v-card>
    </v-dialog>

    <!-- Debug Mode: Always show status badge -->
    <div
      v-if="node.data && node.data.status_short"
      class="running-badge"
      :class="{
        'starting-mode': ['STARTING', 'RECEIVED'].includes(
          node.data.status_short,
        ),
        'success-mode': node.data.status_short === 'SUCCESS',
        'failure-mode': node.data.status_short === 'FAILURE' && !isNotApplicableTask,
        'skipped-mode': node.data.status_short === 'SKIPPED' || isNotApplicableTask || ['REVOKED', 'REJECTED'].includes(node.data.status_short),
        'pending-mode': node.data.status_short === 'PENDING',
      }"
      :title="`Task Status: ${node.data.status_short}`"
    >
      <v-progress-circular
        v-if="
          ['PROGRESS', 'STARTING', 'STARTED'].includes(node.data.status_short)
        "
        indeterminate
        size="10"
        width="2"
        color="white"
        class="mr-1"
      ></v-progress-circular>
      {{
        ["STARTED", "PROGRESS"].includes(node.data.status_short)
          ? "RUNNING"
          : ["REVOKED", "REJECTED"].includes(node.data.status_short)
            ? "CANCELLED"
            : isNotApplicableTask
              ? "N/A"
              : node.data.status_short
      }}
    </div>

    <div class="content">
      <div class="title">
        <span class="node-icon" :class="`kind-${workerKind.kind}`" aria-hidden="true">
          <v-icon size="18">{{ workerKind.icon }}</v-icon>
        </span>
        <span v-if="node.type !== 'Input'" class="node-label">
          {{ node.label }}
        </span>
        <span v-else class="node-label">Evidence</span>

      </div>
      <!-- TetraTrace — b1tw1z:3: stamps get their own row under the title; in the title row
           they squeezed long labels to one word per line and nodes overlapped. -->
      <div v-if="hasHighPriorityReport || isSuccessNoOutput || isToolFailure || isNotApplicableTask" class="stamps">
        <span
          v-if="hasHighPriorityReport"
          class="alert-badge"
          title="High priority issues found"
          >Flagged</span
        >
        <span
          v-if="isSuccessNoOutput"
          class="no-output-badge"
          title="Task completed successfully but produced no output files"
          >No output</span
        >
        <span
          v-if="isToolFailure"
          class="alert-badge tool-failed-badge"
          title="The tool failed inside the worker; open the report for its error output"
          >Failed</span
        >
        <span
          v-if="isNotApplicableTask"
          class="na-badge"
          title="The step got no file it can read, so it had nothing to analyse"
          >Not applicable</span
        >
      </div>
      <task-controls
        v-if="node.type !== 'Input' && node.data && node.data.status_short"
        class="node-controls"
        :task="node.data"
        :task-name="node.label"
        :folder-id="controlFolderId"
        :workflow-id="controlWorkflowId"
        @changed="$emit('task-controlled', { node, ...$event })"
      />

      <!-- Configured Options List -->
      <div v-if="configuredOptions.length > 0" class="config-list">
        <div
          v-for="opt in configuredOptions"
          :key="opt.name"
          class="config-item"
        >
          <span class="config-key">
            {{ opt.name }}
            <span v-if="Array.isArray(opt.value)"
              >({{ opt.value.length }})
            </span>

            <span v-if="opt.type === 'checkbox'"
              >:
              <span :class="opt.value === true ? 'bool-true' : 'bool-false'">{{
                opt.value === true ? "true" : "false"
              }}</span></span
            >
            <span
              v-else-if="
                typeof opt.value === 'boolean' || opt.type === 'select'
              "
              >: {{ opt.value }}</span
            >
          </span>
        </div>
      </div>

      <!-- Creative Progress Effect Removed -->

      <!-- Input Files List -->
      <div
        v-if="node.type === 'Input' && node.data && node.data.files"
        class="input-files"
      >
        <div
          v-for="file in visibleFiles"
          :key="file.id"
          class="filename"
          :title="file.display_name"
        >
          {{ file.display_name }}
        </div>
        <div
          v-if="hasMoreFiles"
          class="show-more-btn"
          @click.stop="isFilesExpanded = !isFilesExpanded"
        >
          {{
            isFilesExpanded
              ? "Show less"
              : `Show all (+${node.data.files.length - 3})`
          }}
        </div>
      </div>
    </div>
    <div
      v-if="!readOnly && !isConnectedToGroup && !isGroupConnectedToCallback"
      class="handle output-handle"
      @click.stop="onHandleClick"
      title="Click to add connected node"
    ></div>
    <div
      v-if="node.data && node.data.runtime"
      class="runtime-badge-on-node"
      :class="{ 'with-delete': !readOnly }"
    >
      {{ formatRuntime(node.data.runtime) }}
    </div>

    <!-- Config Button -->
    <div
      v-if="showConfigButton"
      class="config-btn"
      :class="{ 'is-configured': hasConfiguredValue }"
      @click.stop="showTaskConfigForm = true"
      :title="hasConfiguredValue ? 'Re-configure node' : 'Configure node'"
    >
      <v-icon size="small">mdi-cog</v-icon>
      <span class="ml-1">configure</span>
    </div>

    <div
      v-if="!readOnly"
      class="delete-btn"
      @click.stop="$emit('remove-node', node.id)"
      title="Remove node"
    >
      ×
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onUnmounted } from "vue";
import TaskConfigForm from "../TaskConfigForm.vue";
import TaskControls from "@/components/case/TaskControls.vue";
import { isNotApplicable } from "@/components/case/taskControl";
import { useThemeInfo } from "@/composables/useThemeInfo";

const { isLightTheme } = useThemeInfo();

const props = defineProps({
  node: {
    type: Object,
    required: true,
  },
  scale: {
    type: Number,
    default: 1,
  },
  edges: {
    type: Array,
    default: () => [],
  },
  nodes: {
    type: Array,
    default: () => [],
  },
  externalDragGroupId: {
    type: String,
    default: null,
  },
  readOnly: {
    type: Boolean,
    default: false,
  },
  dragDisabled: {
    type: Boolean,
    default: false,
  },
  activeOverviewNodeId: {
    type: String,
    default: null,
  },
  // Cancel / Retry need the workflow and its folder (TetraTrace).
  controlFolderId: {
    type: [Number, String],
    default: null,
  },
  controlWorkflowId: {
    type: [Number, String],
    default: null,
  },
});

const emit = defineEmits([
  "update:position",
  "add-node",
  "drag-start",
  "drag-end",
  "remove-node",
  "node-hover",
  "node-leave",
  "toggle-overview",
  "update:node-config",
  "task-controlled",
]);

const isNotApplicableTask = computed(() => isNotApplicable(props.node.data));

// Data / State
const isDragging = ref(false);
const startX = ref(0);
const startY = ref(0);
const initialNodeX = ref(0);
const initialNodeY = ref(0);
const rafId = ref(null);
const dragThreshold = 3; // Pixels to distinguish click from drag
const hasMoved = ref(false);
const showTaskConfigForm = ref(false);
const isFilesExpanded = ref(false);

// Computed
const visibleFiles = computed(() => {
  if (!props.node.data || !props.node.data.files) return [];
  if (isFilesExpanded.value) {
    return props.node.data.files;
  }
  return props.node.data.files.slice(0, 3);
});

const hasMoreFiles = computed(() => {
  return (
    props.node.data && props.node.data.files && props.node.data.files.length > 3
  );
});

/**
 * Checks if the node is connected to any node that is part of a group.
 * Used to control displaying the output handle.
 * @returns {boolean} True if connected to a group member.
 */
const isConnectedToGroup = computed(() => {
  const outgoingEdges = props.edges.filter(
    (edge) => edge.from === props.node.id,
  );
  return outgoingEdges.some((edge) => {
    const targetNode = props.nodes.find((n) => n.id === edge.to);
    return targetNode && targetNode.groupId;
  });
});

/**
 * Checks if this node belongs to a group that is connected to a Callback node.
 * This implies the "Chord" pattern is fully formed.
 * @returns {boolean} True if the group connects to a callback.
 */
const isGroupConnectedToCallback = computed(() => {
  if (!props.node.groupId) return false;
  // Find all nodes in this group
  const groupNodes = props.nodes.filter(
    (n) => n.groupId === props.node.groupId,
  );
  // Check if ANY of them connects to a callback
  return groupNodes.some((groupNode) => {
    const outgoingEdges = props.edges.filter(
      (edge) => edge.from === groupNode.id,
    );
    return outgoingEdges.some((edge) => {
      const targetNode = props.nodes.find((n) => n.id === edge.to);
      return targetNode && targetNode.type === "Callback";
    });
  });
});

const outputFileCount = computed(() => {
  if (!props.node.data || !props.node.data.output_files) return 0;
  return props.node.data.output_files.length;
});

const isSuccessNoOutput = computed(() => {
  return (
    props.node.data &&
    props.node.data.status_short === "SUCCESS" &&
    outputFileCount.value === 0
  );
});

// Workers finish (keeping their FAILED report) when the tool fails; their task
// report summary then starts with "FAILED:".
const isToolFailure = computed(() => {
  const data = props.node.data;
  return !!(
    data &&
    data.status_short === "SUCCESS" &&
    data.task_report &&
    (data.task_report.summary || "").startsWith("FAILED")
  );
});

// n8n-style icon tile: which kind of worker this node runs, from its task name
// ("tetratrace-worker-disk.tasks.analyze" -> disk).
const WORKER_KINDS = [
  { match: "worker-disk", kind: "disk", icon: "mdi-harddisk" },
  { match: "worker-network", kind: "network", icon: "mdi-lan" },
  { match: "worker-memory", kind: "memory", icon: "mdi-memory" },
  { match: "worker-malware", kind: "malware", icon: "mdi-bug-outline" },
  { match: "worker-capa", kind: "malware", icon: "mdi-bug-outline" },
  { match: "worker-floss", kind: "malware", icon: "mdi-format-quote-close" },
  { match: "worker-plaso", kind: "timeline", icon: "mdi-timeline-clock-outline" },
  { match: "worker-hayabusa", kind: "timeline", icon: "mdi-shield-search" },
  { match: "worker-extraction", kind: "extract", icon: "mdi-package-variant" },
  { match: "worker-ioc", kind: "network", icon: "mdi-target" },
  { match: "worker-clamav", kind: "malware", icon: "mdi-shield-bug-outline" },
  { match: "worker-logs", kind: "timeline", icon: "mdi-text-box-search-outline" },
  { match: "worker-email", kind: "malware", icon: "mdi-email-alert-outline" },
  { match: "worker-documents", kind: "malware", icon: "mdi-file-document-alert-outline" },
  { match: "worker-suricata", kind: "network", icon: "mdi-radar" },
  { match: "worker-metadata", kind: "extract", icon: "mdi-tag-text-outline" },
  { match: "worker-eztools", kind: "timeline", icon: "mdi-microsoft-windows" },
  { match: "worker-bulkextractor", kind: "extract", icon: "mdi-text-search" },
  { match: "worker-strings", kind: "extract", icon: "mdi-format-letter-matches" },
  { match: "worker-grep", kind: "extract", icon: "mdi-magnify" },
];
const workerKind = computed(() => {
  if (props.node.type === "Input") return { kind: "input", icon: "mdi-folder-file-outline" };
  const taskName = (props.node.data && props.node.data.task_name) || "";
  return (
    WORKER_KINDS.find((k) => taskName.includes(k.match)) || { kind: "other", icon: "mdi-cog-outline" }
  );
});

const hasHighPriorityReport = computed(() => {
  if (!props.node.data) return false;
  const fileReportHigh =
    props.node.data.file_reports &&
    props.node.data.file_reports.some((report) => report.priority >= 40);

  const taskReportHigh =
    props.node.data.task_report && props.node.data.task_report.priority >= 40;

  return fileReportHigh || taskReportHigh;
});

const hasTaskConfig = computed(() => {
  // Check node.data.task_config
  return (
    props.node.data &&
    props.node.data.task_config &&
    props.node.data.task_config.length > 0
  );
});

const hasConfiguredValue = computed(() => {
  if (
    !props.node.data ||
    !props.node.data.task_config ||
    !Array.isArray(props.node.data.task_config)
  )
    return false;
  return props.node.data.task_config.some((option) => {
    return (
      Object.prototype.hasOwnProperty.call(option, "value") &&
      option.value !== null &&
      option.value !== undefined &&
      option.value !== ""
    );
  });
});

const showConfigButton = computed(() => {
  return (
    hasTaskConfig.value && !props.readOnly && !props.node.data.status_short
  );
});

const configuredOptions = computed(() => {
  if (
    !props.node.data ||
    !props.node.data.task_config ||
    !Array.isArray(props.node.data.task_config)
  ) {
    return [];
  }
  return props.node.data.task_config.filter((option) => {
    // Always show booleans (checkboxes)
    if (option.type === "checkbox") return true;

    // Check property existence for others
    if (
      !Object.prototype.hasOwnProperty.call(option, "value") ||
      option.value === null ||
      option.value === undefined
    ) {
      return false;
    }

    const val = option.value;
    // Check specific empty types
    if (typeof val === "string" && val.trim() === "") return false;
    if (Array.isArray(val) && val.length === 0) return false;

    // Everything else (numbers, booleans, non-empty strings/arrays) is considered configured
    return true;
  });
});

// Methods

/**
 * Initiates node dragging logic.
 * @param {MouseEvent} e - The mouse event.
 */
const onMouseDown = (e) => {
  if (props.dragDisabled) return;

  e.stopPropagation();
  isDragging.value = true;
  hasMoved.value = false; // Reset movement flag
  startX.value = e.clientX;
  startY.value = e.clientY;
  initialNodeX.value = props.node.x;
  initialNodeY.value = props.node.y;

  emit("drag-start", props.node);

  window.addEventListener("mousemove", onMouseMove);
  window.addEventListener("mouseup", onMouseUp);
};

/**
 * Handles mouse movement for updates node position via requestAnimationFrame.
 * @param {MouseEvent} e - The mouse event.
 */
const onMouseMove = (e) => {
  if (!isDragging.value) return;

  const dx = e.clientX - startX.value;
  const dy = e.clientY - startY.value;

  // Check if moved beyond threshold
  if (Math.abs(dx) > dragThreshold || Math.abs(dy) > dragThreshold) {
    hasMoved.value = true;
  }

  if (rafId.value) return; // Throttling

  rafId.value = requestAnimationFrame(() => {
    const scaledDx = dx / props.scale;
    const scaledDy = dy / props.scale;

    emit("update:position", {
      id: props.node.id,
      x: initialNodeX.value + scaledDx,
      y: initialNodeY.value + scaledDy,
    });

    rafId.value = null;
  });
};

/**
 * Ends the drag operation and cleans up listeners.
 */
const onMouseUp = () => {
  isDragging.value = false;
  if (rafId.value) {
    cancelAnimationFrame(rafId.value);
    rafId.value = null;
  }
  emit("drag-end", props.node);
  window.removeEventListener("mousemove", onMouseMove);
  window.removeEventListener("mouseup", onMouseUp);

  // Toggle overview if it was a click (not a drag)
  if (!hasMoved.value) {
    // Check if the task is complete (success or failure) to toggle overview
    if (
      props.node.data &&
      (props.node.data.status_short === "SUCCESS" ||
        props.node.data.status_short === "FAILURE")
    ) {
      emit("toggle-overview", props.node.id);
    }
  }
};

/**
 * Emits the add-node event when the output handle is clicked.
 */
const onHandleClick = () => {
  emit("add-node", props.node.id);
};

/**
 * Formats the runtime duration for display.
 * @param {number} seconds - The runtime in seconds.
 * @returns {string} Formatted string (e.g., "1.23s" or "< 1s").
 */
const formatRuntime = (seconds) => {
  if (!seconds) return "";
  if (seconds < 1) return "< 1s";
  return `${seconds.toFixed(2)}s`;
};

const saveTaskConfig = (formData) => {
  emit("update:node-config", {
    nodeId: props.node.id,
    formData,
  });
  showTaskConfigForm.value = false;
};

// Lifecycle Hooks

// Ensure cleanup even if component is unmounted while dragging
onUnmounted(() => {
  if (isDragging.value) {
    window.removeEventListener("mousemove", onMouseMove);
    window.removeEventListener("mouseup", onMouseUp);
    if (rafId.value) {
      cancelAnimationFrame(rafId.value);
    }
  }
});
</script>

<style scoped>
.workflow-node {
  position: absolute;
  width: 180px;
  min-height: 100px;
  height: auto;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: flex-start;
  text-align: left;
  padding: 12px;
  border-radius: 12px;
  cursor: grab;
  transition:
    transform 0.2s ease-out,
    box-shadow 0.2s;
  user-select: none;
  z-index: 10;
}

.workflow-node.light-theme {
  --node-bg: rgba(255, 255, 255, 0.7);
  --node-border: rgb(var(--v-theme-custom-border-color));
  --input-text-color: rgb(var(--v-theme-on-surface));
  --node-shadow: none;
}

.workflow-node.dark-theme {
  --node-bg: rgb(var(--v-theme-surface));
  --node-border: rgb(var(--v-theme-custom-border-color));
  --input-text-color: rgb(var(--v-theme-on-surface));
  --node-shadow: none;
}

.workflow-node:active,
.workflow-node.group-dragging {
  cursor: grabbing;
  box-shadow: 0 0 20px var(--accent-glow);
  border-color: var(--accent-color);
  transition: none !important;
}

.glass {
  background: var(--node-bg);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border: 1px solid var(--node-border);
  box-shadow: var(--node-shadow);
}

.content {
  min-width: 0;
  width: 100%;
}

.title {
  font-weight: 600;
  font-size: 0.95rem;
  margin-bottom: 4px;
}

.subtitle {
  font-size: 0.75rem;
  color: rgb(var(--v-theme-muted));
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.config-list {
  margin-bottom: 8px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.config-item {
  font-size: 0.7rem;
  line-height: 1.2;
  color: var(--input-text-color);
  opacity: 0.8;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%;
}

.config-key {
  font-weight: 600;
  margin-right: 4px;
}

.bool-true {
  color: rgb(var(--v-theme-success)); /* Green */
}

.bool-false {
  color: rgb(var(--v-theme-error)); /* Red */
}

/* Handles */
.handle {
  position: absolute;
  width: 12px;
  height: 12px;
  background: var(--accent-color);
  border-radius: 50%;
  top: 50px; /* Fixed offset */
  transform: translateY(-50%);
  box-shadow: 0 0 8px var(--accent-glow);
  transition:
    transform 0.2s,
    background 0.2s;
}

.output-handle {
  right: -10px;
  width: 20px;
  height: 20px;
  background: var(--node-bg);

  border: 2px solid var(--accent-color);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 20;
}

.output-handle::before,
.output-handle::after {
  content: "";
  position: absolute;
  background: var(--accent-color);
  border-radius: 2px;
}

/* Vertical bar */
.output-handle::before {
  width: 2px;
  height: 10px;
}

/* Horizontal bar */
.output-handle::after {
  width: 10px;
  height: 2px;
}

.output-handle:hover {
  transform: translateY(-50%) scale(1.1);
  background: var(--accent-color);
}

.output-handle:hover::before,
.output-handle:hover::after {
  background: white;
}

.delete-btn {
  position: absolute;
  top: -8px;
  right: -8px;
  width: 20px;
  height: 20px;
  background: rgb(var(--v-theme-error));
  color: white;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  font-size: 16px;
  line-height: 1;
  padding-bottom: 2px;
  opacity: 0;
  transition:
    opacity 0.2s,
    transform 0.2s;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
  z-index: 25;
}

.workflow-node:hover .delete-btn {
  opacity: 1;
}

.delete-btn:hover {
  transform: scale(1.1);
  background: rgb(var(--v-theme-error));
}

/* Specific Input behavior */

.workflow-node.input:active {
  box-shadow: 0 0 20px rgba(148, 163, 184, 0.2);
  border-color: rgba(148, 163, 184, 0.8);
}

.workflow-node.input .subtitle {
  color: rgba(148, 163, 184, 0.8);
}

.workflow-node.input {
  width: 200px;
}

/* Hide delete button for input nodes */
.workflow-node.input .delete-btn {
  display: none;
}

.input-files {
  font-size: 0.85rem;
  color: var(--input-text-color);
  margin-left: -12px;
  margin-right: -12px;
  width: auto;
  align-self: stretch;
  text-align: left;
  padding-left: 12px;
  padding-right: 12px;
}

.filename {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  padding: 2px 0;
  line-height: 1.4;
}

.show-more-btn {
  font-size: 0.75rem;
  color: var(--accent-color);
  cursor: pointer;
  margin-top: 4px;
  font-weight: 500;
}

.show-more-btn:hover {
  text-decoration: underline;
}

.workflow-node.status-success {
  border-color: rgb(var(--v-theme-success));
  background: rgba(34, 197, 94, 0.1);
}

.workflow-node.status-failure {
  border-color: rgb(var(--v-theme-error));
  background: rgba(239, 68, 68, 0.1);
}

.workflow-node.status-progress {
  border-color: rgb(var(--v-theme-warning));
}

.workflow-node.status-skipped {
  border-color: rgb(var(--v-theme-muted));
  background: rgba(148, 163, 184, 0.05);
  opacity: 0.8;
}

.workflow-node.light-theme.status-progress {
  border-color: rgb(var(--v-theme-warning));
}

.runtime-badge-on-node {
  position: absolute;
  top: -9px;
  right: 12px;
  background: var(--popup-bg, #ffffff);
  border: 1px solid;
  border-color: inherit;
  border-radius: 9px;
  padding: 1px 6px;
  font-size: 0.65rem;
  color: rgb(var(--v-theme-muted));
  font-family: monospace;
  height: 18px;
  line-height: 16px;
  z-index: 15;
}

.workflow-node.dark-theme .runtime-badge-on-node {
  background: rgb(var(--v-theme-surface-light));
  color: rgb(var(--v-theme-muted));
}
.workflow-node.light-theme .runtime-badge-on-node {
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-muted));
}

.runtime-badge-on-node.with-delete {
  right: 16px;
}

.alert-badge {
  background-color: rgb(var(--v-theme-error));
  color: white;
  font-size: 0.6rem;
  padding: 1px 4px;
  border-radius: 4px;
  margin-left: 6px;
  font-weight: 600;
  vertical-align: middle;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.no-output-badge {
  background-color: rgb(var(--v-theme-warning));
  color: white;
  font-size: 0.6rem;
  padding: 1px 4px;
  border-radius: 4px;
  margin-left: 6px;
  font-weight: 600;
  vertical-align: middle;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.running-badge {
  position: absolute;
  top: -9px;
  left: 9px;
  height: 18px;
  background-color: rgb(var(--v-theme-warning));
  color: white;
  font-size: 0.65rem;
  padding: 0 6px;
  border-radius: 9px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 25;
  border: 1px solid rgb(var(--v-theme-warning));
  line-height: 16px;
}

.running-badge.starting-mode {
  background-color: rgb(var(--v-theme-muted));
  border-color: rgb(var(--v-theme-muted));
}

.running-badge.success-mode {
  background-color: rgb(var(--v-theme-success));
  border-color: rgb(var(--v-theme-success));
}

.running-badge.failure-mode {
  background-color: rgb(var(--v-theme-error));
  border-color: rgb(var(--v-theme-error));
}

.running-badge.skipped-mode,
.workflow-node.status-skipped .running-badge {
  background-color: rgb(var(--v-theme-muted));
  border-color: rgb(var(--v-theme-muted));
}

.running-badge.pending-mode {
  background-color: rgb(var(--v-theme-muted));
  border-color: rgb(var(--v-theme-muted));
}

.fade-enter-active,
.fade-leave-active {
  transition:
    opacity 0.2s,
    transform 0.2s;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
  transform: translateY(-10px);
}

.config-btn {
  position: absolute;
  top: -12px;
  left: 9px;
  height: 25px;
  line-height: 16px;
  border-radius: 12px;
  border: 1px solid;
  border-color: inherit;

  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0 6px;

  cursor: pointer;
  transition: all 0.2s;
  z-index: 25;
  font-size: 0.65rem;
}

.workflow-node.dark-theme .config-btn {
  background: rgb(var(--v-theme-surface-light));
  color: rgb(var(--v-theme-muted));
  border-color: var(--node-border);
}

.workflow-node.light-theme .config-btn {
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-muted));
  border-color: var(--node-border);
}

.config-btn:hover {
  transform: scale(1.1);
  color: var(--accent-color);
  border-color: var(--accent-color);
}

.config-btn.is-configured {
  color: var(--accent-color);
  border-color: var(--accent-color);
}

/* ---- TetraTrace n8n-style node cards ---------------------------------- */
.workflow-node {
  border-radius: 6px;
  background: rgb(var(--v-theme-surface));
  border: 1px solid rgb(var(--v-theme-custom-border-color));
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.18);
}
.workflow-node:hover {
  border-color: rgb(var(--v-theme-on-surface), 0.45);
}
.title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}
.node-label {
  flex: 1 1 0;
  min-width: 0;
  line-height: 1.25;
}
.node-icon {
  flex: none;
  width: 32px;
  height: 32px;
  border-radius: 4px;
  display: grid;
  place-items: center;
  background: rgb(var(--node-kind), 0.16);
  color: rgb(var(--node-kind));
  border: 1px solid rgb(var(--node-kind), 0.45);
}
.kind-disk { --node-kind: var(--v-theme-evidence); }
.kind-network { --node-kind: var(--v-theme-info); }
.kind-memory { --node-kind: var(--v-theme-success); }
.kind-malware { --node-kind: var(--v-theme-error); }
.kind-timeline,
.kind-extract { --node-kind: var(--v-theme-warning); }
.kind-input,
.kind-other { --node-kind: var(--v-theme-muted); }
.light-theme .kind-disk {
  /* yellow on white is too faint: use ink with a yellow tile */
  background: rgb(var(--v-theme-evidence));
  color: rgb(var(--v-theme-on-evidence));
}
.workflow-node.status-success {
  border-left: 3px solid rgb(var(--v-theme-success));
}
.workflow-node.status-failure {
  border-left: 3px solid rgb(var(--v-theme-error));
}
.workflow-node.status-progress {
  border-left: 3px solid rgb(var(--v-theme-warning));
}
.workflow-node.status-cancelled,
.workflow-node.status-not-applicable {
  border-left: 3px solid rgb(var(--v-theme-muted));
}
.stamps {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: -2px 0 8px;
}
.node-controls {
  margin: 0 0 6px !important;
}
.na-badge {
  background: transparent;
  border: 2px solid currentColor;
  border-radius: 2px;
  font-family: var(--tt-font-mono);
  font-weight: 500;
  font-size: 0.62rem;
  letter-spacing: 0.08em;
  padding: 1px 5px;
  transform: rotate(-3deg);
  display: inline-block;
  color: rgb(var(--v-theme-muted));
  text-transform: uppercase;
}

/* Findings badges read as evidence stamps, like VerdictStamp in the tree view. */
.alert-badge,
.no-output-badge {
  background: transparent;
  border: 2px solid currentColor;
  border-radius: 2px;
  font-family: var(--tt-font-mono);
  font-weight: 500;
  font-size: 0.62rem;
  letter-spacing: 0.08em;
  padding: 1px 5px;
  transform: rotate(-3deg);
  display: inline-block;
}
.alert-badge {
  color: rgb(var(--v-theme-error));
}
.no-output-badge {
  color: rgb(var(--v-theme-warning));
}
</style>
