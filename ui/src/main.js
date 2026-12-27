/*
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
*/

// Plugins
import { registerPlugins } from "@/plugins";
import router from "@/router";

// Components
import App from "./App.vue";

// Composables
import { createApp } from "vue";

// EventBus
import eventBus from "./plugins/eventbus";

// Global snackbar
import AppSnackbar from "./components/AppSnackbar.vue";
import SkipLink from "./components/SkipLink.vue";

// DayJS for time functions
import dayjs from "dayjs";
import utc from "dayjs/plugin/utc";
dayjs.extend(utc);
import { formatInZone } from "./utils/timeZone";
import { useUserSettings } from "./composables/useUserSettings";
import { installApiErrorToasts } from "./utils/apiErrorToast";

import VueApexCharts from "vue3-apexcharts";

const app = createApp(App);

// Global filters
app.config.globalProperties.$filters = {
  formatBytes(num) {
    var exponent;
    var unit;
    var neg = num < 0;
    var units = ["B", "kB", "MB", "GB", "TB", "PB", "EB", "ZB", "YB"];

    if (neg) {
      num = -num;
    }

    if (num < 1) {
      return (neg ? "-" : "") + num + " B";
    }

    exponent = Math.min(
      Math.floor(Math.log(num) / Math.log(1000)),
      units.length - 1
    );
    num = (num / Math.pow(1000, exponent)).toFixed(2) * 1;
    unit = units[exponent];

    return (neg ? "-" : "") + num + unit;
  },
  formatTime(datetimeString, withSeconds = false) {
    // Shown in the user's chosen zone (IST by default, toggle in the top bar);
    // reading the reactive setting here re-renders every timestamp when it changes.
    const { settings } = useUserSettings();
    return formatInZone(datetimeString, settings.TimeZone, withSeconds);
  },
  pluralize(count, word) {
    if (count > 1 || count == 0) {
      return `${word}s`;
    } else {
      return word;
    }
  },
  capitalizeFirstLetter(str) {
    return str.charAt(0).toUpperCase() + str.slice(1);
  },
};

registerPlugins(app);

app.use(eventBus);
app.use(VueApexCharts);
app.component("AppSnackbar", AppSnackbar);
app.component("SkipLink", SkipLink);

// TetraTrace — b1tw1z:3: a 403 nobody handled (read-only role, admin-only action) shows its reason.
installApiErrorToasts(app, (event) => app.config.globalProperties.$eventBus.emit("showSnackbar", event));
app.mount("#app");

// TetraTrace — b1tw1z:3
// Hide the boot splash from index.html once the first route has rendered
// (or after 15 s, so a hung request never leaves it up for good).
function removeBootSplash() {
  const splash = document.getElementById("tt-boot");
  if (!splash || splash.classList.contains("tt-boot-done")) return;
  splash.classList.add("tt-boot-done");
  setTimeout(() => splash.remove(), 300);
}
router
  .isReady()
  .catch(() => {})
  .finally(removeBootSplash);
setTimeout(removeBootSplash, 15000);

if (!window.__tetratraceBanner) {
  window.__tetratraceBanner = true;
  console.log(
    "%cTetraTrace%c — made by b1tw1z:3",
    "background:#ffd400;color:#111315;font-weight:700;padding:2px 6px",
    "background:#111315;color:#ffd400;padding:2px 6px"
  );
}
