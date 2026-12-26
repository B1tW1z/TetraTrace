<!--
Copyright 2024-2026 Google LLC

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
  <v-app-bar flat class="pr-4 tt-appbar" color="transparent">
    <template v-slot:prepend>
      <router-link :to="{ name: 'home' }" class="tt-brand" aria-label="TetraTrace dashboard">
        <img src="/logo.svg" width="28" height="28" alt="" class="ml-4 mr-3" style="display: block" />
        <span class="font-weight-bold" style="letter-spacing: -0.01em">{{ appName }}</span>
      </router-link>
    </template>

    <!-- TetraTrace — b1tw1z:3: main navigation -->
    <nav v-if="$vuetify.display.mdAndUp" class="tt-nav ml-6" aria-label="Main">
      <router-link
        v-for="item in items"
        :key="item.key"
        :to="item.to"
        class="tt-nav-link"
        :class="{ active: active === item.key }"
        :aria-current="active === item.key ? 'page' : undefined"
        >{{ item.title }}</router-link
      >
    </nav>

    <v-spacer />

    <template v-slot:append>
      <v-menu v-if="!$vuetify.display.mdAndUp">
        <template #activator="{ props }">
          <v-btn icon v-bind="props" aria-label="Open navigation" class="mr-n2">
            <v-icon>mdi-menu</v-icon>
          </v-btn>
        </template>
        <v-list density="compact" nav>
          <v-list-item
            v-for="item in items"
            :key="item.key"
            :to="item.to"
            :prepend-icon="item.icon"
            :title="item.title"
            :active="active === item.key"
          />
        </v-list>
      </v-menu>
      <v-btn icon @click="$refs.userSettings.open()" class="mr-n2" aria-label="Settings" title="Settings">
        <v-icon>mdi-cog-outline</v-icon>
      </v-btn>
      <system-menu />
      <div class="ml-5">
        <profile-menu size="30" />
      </div>
    </template>
    <user-settings ref="userSettings" />
  </v-app-bar>
</template>

<script>
import { useAppStore } from "@/stores/app";
import { useUserStore } from "@/stores/user";
import settings from "@/settings";
import ProfileMenu from "@/components/ProfileMenu.vue";
import SystemMenu from "@/components/SystemMenu.vue";
import UserSettings from "@/components/UserSettings.vue";
import { navItems, activeKey } from "./navItems";

export default {
  components: {
    ProfileMenu,
    SystemMenu,
    UserSettings,
  },
  data() {
    return {
      appStore: useAppStore(),
      userStore: useUserStore(),
      appName: settings.appName,
    };
  },
  computed: {
    systemConfig() {
      return this.appStore.systemConfig;
    },
    items() {
      return navItems(this.userStore.user);
    },
    active() {
      return activeKey(this.items, this.$route.name);
    },
  },
};
</script>

<style scoped>
.tt-brand {
  display: flex;
  align-items: center;
  color: inherit;
  text-decoration: none;
  font-size: 1.05rem;
}
.tt-nav {
  display: flex;
  align-items: stretch;
  gap: 4px;
  height: 100%;
}
.tt-nav-link {
  display: flex;
  align-items: center;
  padding: 0 10px;
  font-size: 0.875rem;
  font-weight: 500;
  color: rgba(var(--v-theme-on-surface), 0.72);
  text-decoration: none;
  border-bottom: 3px solid transparent;
  border-top: 3px solid transparent;
}
.tt-nav-link:hover {
  color: rgb(var(--v-theme-on-surface));
}
.tt-nav-link.active {
  color: rgb(var(--v-theme-on-surface));
  border-bottom-color: #ffd400;
}
.tt-nav-link:focus-visible,
.tt-brand:focus-visible {
  outline: 2px solid #ffd400;
  outline-offset: -2px;
}
</style>
