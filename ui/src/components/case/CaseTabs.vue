<!-- TetraTrace — b1tw1z:3 -->
<!-- Files / Timeline / Chain of custody tabs shown on a case folder. -->
<template>
  <nav class="case-tabs" aria-label="Case views">
    <router-link
      v-for="tab in tabs"
      :key="tab.name"
      :to="{ name: tab.name, params: { folderId: String(folderId) } }"
      class="case-tab"
      :class="{ on: active === tab.name }"
      :aria-current="active === tab.name ? 'page' : undefined"
    >
      <v-icon size="18">{{ tab.icon }}</v-icon>
      {{ tab.title }}
    </router-link>
  </nav>
</template>

<script>
export default {
  name: "CaseTabs",
  props: {
    folderId: { type: [String, Number], required: true },
    active: { type: String, default: "folder" },
  },
  data: () => ({
    tabs: [
      { name: "folder", title: "Files", icon: "mdi-folder-outline" },
      { name: "caseTimeline", title: "Timeline", icon: "mdi-timeline-clock-outline" },
      { name: "caseCustody", title: "Chain of custody", icon: "mdi-link-variant" },
    ],
  }),
};
</script>

<style scoped>
.case-tabs {
  display: flex;
  gap: 4px;
  margin-top: 14px;
  border-bottom: 1px solid rgb(var(--v-theme-custom-border-color));
}
.case-tab {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  font-weight: 500;
  font-size: 15px;
  color: rgb(var(--v-theme-muted));
  text-decoration: none;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
}
.case-tab:hover {
  color: rgb(var(--v-theme-on-background));
  background: rgb(var(--v-theme-custom-hover-color));
}
.case-tab.on {
  color: rgb(var(--v-theme-on-background));
  border-bottom-color: rgb(var(--v-theme-on-background));
  box-shadow: inset 0 -4px 0 -2px rgb(var(--v-theme-evidence));
}
.case-tab:focus-visible {
  outline: 2px solid rgb(var(--v-theme-evidence));
  outline-offset: 2px;
}
</style>
