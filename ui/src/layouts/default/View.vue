<!--
Copyright 2024 Google LLC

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
<!-- TetraTrace — b1tw1z:3: footer and case assistant on every signed-in page. -->
<template>
  <v-main id="main" tabindex="-1" class="d-flex flex-column">
    <v-divider></v-divider>
    <v-container fluid class="px-5 flex-grow-1">
      <router-view />
    </v-container>
    <app-footer @open-assistant="$refs.assistant.show()" />
    <assistant-chat ref="assistant" />
  </v-main>
</template>

<script setup>
import AppFooter from "@/components/AppFooter.vue";
import AssistantChat from "@/components/AssistantChat.vue";
</script>
