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
  <v-app-bar flat class="pr-4" color="transparent">
    <v-app-bar-title class="ml-n1">
      <span class="font-weight-bold" style="letter-spacing: -0.01em">{{
        appName
      }}</span>
    </v-app-bar-title>
    <template v-slot:prepend>
      <img
        src="/logo.svg"
        width="28"
        height="28"
        alt="TetraTrace home"
        class="ml-4 mr-3"
        style="cursor: pointer; display: block"
        @click="navigate('/')"
      />
    </template>
    <template v-slot:append>
      <v-btn
        variant="text"
        size="small"
        class="text-none mr-1 tz-toggle"
        prepend-icon="mdi-clock-outline"
        :title="`Times are shown in ${zoneTitle}. Click to switch (IST, UTC, local).`"
        @click="settings.TimeZone = nextZone(settings.TimeZone)"
        >{{ zoneShort }}</v-btn
      >
      <v-btn icon @click="$refs.userSettings.open()" class="mr-n2">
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
import settings from "@/settings";
import ProfileMenu from "@/components/ProfileMenu.vue";
import SystemMenu from "@/components/SystemMenu.vue";
import UserSettings from "@/components/UserSettings.vue";
import { useUserSettings } from "@/composables/useUserSettings";
import { TIME_ZONES, nextZone, shortLabel } from "@/utils/timeZone";

export default {
  components: {
    ProfileMenu,
    SystemMenu,
    UserSettings,
  },
  data() {
    return {
      appStore: useAppStore(),
      settings: useUserSettings().settings,
      appName: settings.appName,
    };
  },
  computed: {
    zoneShort() {
      return shortLabel(this.settings.TimeZone);
    },
    zoneTitle() {
      return (TIME_ZONES.find((z) => z.value === this.settings.TimeZone) || TIME_ZONES[0]).title;
    },
    systemConfig() {
      return this.appStore.systemConfig;
    },
  },
  methods: {
    nextZone,
    navigate(path) {
      if (
        this.$route.name === "myFolders" ||
        this.$route.name === "sharedWithMe"
      ) {
        return;
      }
      this.$router.push(path);
    },
  },
};
</script>
