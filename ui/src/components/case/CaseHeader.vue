<!-- TetraTrace — b1tw1z:3 -->
<!-- Breadcrumbs, case title, actions and the case tabs for the timeline and custody views. -->
<template>
  <div class="case-header">
    <v-breadcrumbs style="font-size: 0.8125rem" density="compact" class="ml-n4 mt-n3">
        <v-breadcrumbs-item exact :to="{ name: 'home' }">Home</v-breadcrumbs-item>
        <template v-if="folder && folder.parent">
          <v-breadcrumbs-divider></v-breadcrumbs-divider>
          <breadcrumbs :folder="folder.parent"></breadcrumbs>
        </template>
        <v-breadcrumbs-divider></v-breadcrumbs-divider>
        <v-breadcrumbs-item exact :to="{ name: 'folder', params: { folderId: String(folderId) } }">
          {{ title || "Case" }}
        </v-breadcrumbs-item>
        <v-breadcrumbs-divider></v-breadcrumbs-divider>
        <v-breadcrumbs-item>
          <span style="opacity: 0.75">{{ section }}</span>
        </v-breadcrumbs-item>
    </v-breadcrumbs>

    <div class="ch-row">
      <div class="ch-title">
        <h1>{{ title || "Case" }}</h1>
        <p v-if="subtitle">{{ subtitle }}</p>
      </div>
      <div class="ch-acts">
        <slot name="actions"></slot>
      </div>
    </div>

    <case-tabs :folder-id="folderId" :active="active" />
  </div>
</template>

<script>
import Breadcrumbs from "@/components/Breadcrumbs.vue";
import CaseTabs from "./CaseTabs.vue";

export default {
  name: "CaseHeader",
  components: { Breadcrumbs, CaseTabs },
  props: {
    folderId: { type: [String, Number], required: true },
    folder: { type: Object, default: null },
    title: { type: String, default: "" },
    subtitle: { type: String, default: "" },
    section: { type: String, default: "" },
    active: { type: String, default: "folder" },
  },
};
</script>

<style scoped>
.ch-row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  flex-wrap: wrap;
  margin-top: 4px;
}
.ch-title h1 {
  font-size: 28px;
  font-weight: 700;
  letter-spacing: -0.01em;
  line-height: 1.2;
}
.ch-title p {
  color: rgb(var(--v-theme-muted));
  font-size: 14px;
  margin-top: 4px;
}
.ch-acts {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
