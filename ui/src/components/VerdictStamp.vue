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

<!--
  TetraTrace's signature moment: when a task finishes while you watch, its
  verdict lands on the task like an evidence stamp. Tasks that were already
  finished when the page loaded show the stamp without the animation.

  The verdict comes from the task status, the priority of its reports (40 and up
  is high), its output files, and the task report summary: TetraTrace workers
  start that summary with "SUCCESS:" or "FAILED:", because a worker still
  finishes (and keeps its FAILED report) when the tool it runs fails.
-->
<template>
  <span
    v-if="verdict"
    class="verdict-stamp"
    :class="[`verdict-${verdict.tone}`, { landing }]"
    :title="verdict.title"
    role="status"
    @animationend="landing = false"
    >{{ verdict.label }}</span
  >
</template>

<script>
import { isNotApplicable } from "@/components/case/taskControl";

const VERDICTS = {
  notApplicable: {
    label: "Not applicable",
    tone: "muted",
    title: "The step got no file it can read (for example LECmd with no .lnk files), so it had nothing to analyse.",
  },
  cancelled: {
    label: "Cancelled",
    tone: "muted",
    title: "Cancelled before it finished. Retry runs it again on the same input.",
  },
  failed: {
    label: "Failed",
    tone: "error",
    title: "The task failed. Open it to see the tool's error output.",
  },
  flagged: {
    label: "Flagged",
    tone: "error",
    title: "Finished with high-priority findings.",
  },
  empty: {
    label: "No output",
    tone: "warning",
    title: "Finished, but produced no output files.",
  },
  complete: {
    label: "Complete",
    tone: "success",
    title: "Finished with no high-priority findings.",
  },
};

export default {
  name: "VerdictStamp",
  props: {
    // Celery status_short: SUCCESS, FAILURE, PROGRESS, STARTED, ...
    status: { type: String, default: null },
    flagged: { type: Boolean, default: false },
    hasOutputFiles: { type: Boolean, default: true },
    // task_report.summary; "FAILED: ..." means the tool failed inside the worker.
    reportSummary: { type: String, default: "" },
    // error_exception of a failed task; tells "no matching input" apart from a broken tool.
    errorException: { type: String, default: "" },
  },
  data: () => ({ landing: false }),
  computed: {
    verdict() {
      if (this.status === "REVOKED" || this.status === "REJECTED") return VERDICTS.cancelled;
      if (isNotApplicable({ status_short: this.status, error_exception: this.errorException })) return VERDICTS.notApplicable;
      if (this.status === "FAILURE") return VERDICTS.failed;
      if (this.status !== "SUCCESS") return null;
      if (this.reportSummary.startsWith("FAILED")) return VERDICTS.failed;
      if (this.flagged) return VERDICTS.flagged;
      if (!this.hasOutputFiles) return VERDICTS.empty;
      return VERDICTS.complete;
    },
  },
  watch: {
    // Animate only when a verdict appears or changes after mount.
    verdict(next, previous) {
      if (next && next !== previous) this.landing = true;
    },
  },
};
</script>

<style scoped>
.verdict-stamp {
  --stamp: var(--v-theme-success);
  display: inline-block;
  margin-inline-start: 8px;
  padding: 2px 7px;
  border: 2px solid rgb(var(--stamp));
  border-radius: 2px;
  color: rgb(var(--stamp));
  font-family: var(--tt-font-mono);
  font-size: 11px;
  font-weight: 500;
  line-height: 1.3;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  white-space: nowrap;
  vertical-align: middle;
  transform: rotate(-3deg);
}
.verdict-error {
  --stamp: var(--v-theme-error);
}
.verdict-warning {
  --stamp: var(--v-theme-warning);
}
.verdict-muted {
  --stamp: var(--v-theme-muted);
}
.verdict-success {
  --stamp: var(--v-theme-success);
}
.landing {
  animation: stamp-land 0.55s cubic-bezier(0.2, 0.9, 0.3, 1.25) both;
}
@keyframes stamp-land {
  from {
    transform: scale(1.9) rotate(-14deg);
    opacity: 0;
  }
  70% {
    transform: scale(0.94) rotate(-2deg);
    opacity: 1;
  }
  to {
    transform: scale(1) rotate(-3deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .landing {
    animation: none;
  }
}
</style>
