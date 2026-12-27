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
<template>
  <v-menu>
    <template v-slot:activator="{ props }">
      <!-- TetraTrace — b1tw1z:3: a real button, so it can be reached with Tab and has a name. -->
      <v-btn v-bind="props" icon variant="text" size="small" class="ml-1" aria-label="More: theme and metrics" title="More">
        <v-icon>mdi-dots-vertical</v-icon>
      </v-btn>
    </template>
    <v-list width="200">
      <toggle-theme />
      <v-list-item :to="'/metrics'">
        <template v-slot:prepend>
          <v-icon size="small">mdi-chart-box-outline</v-icon>
        </template>
        <v-list-item-title>Metrics</v-list-item-title>
      </v-list-item>
    </v-list>
  </v-menu>
</template>

<script>
import { useTheme } from "vuetify";
import ToggleTheme from "./ToggleTheme.vue";

export default {
  data() {
    return {
      theme: useTheme(),
    };
  },
  components: {
    ToggleTheme,
  },
};
</script>
