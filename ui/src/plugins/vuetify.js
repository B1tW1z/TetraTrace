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

// Styles
import "@mdi/font/css/materialdesignicons.css";
import "vuetify/styles";

// Composables
import { createVuetify } from "vuetify";

// TetraTrace themes: neutral surfaces, one blue accent, muted status colours.
const relikDark = {
  dark: true,
  colors: {
    // Background colors
    background: "#0e1116",
    surface: "#151a21",
    "surface-light": "#1c232c", // card appbar
    "surface-bright": "#e6e9ee",
    "surface-variant": "#3a4452",

    // Font colors
    "on-background": "#e6e9ee",
    "on-surface": "#e6e9ee",
    "on-surface-light": "#e6e9ee",

    // Base colors
    primary: "#8aaef0",
    secondary: "#7fb8b4",
    error: "#f28b82",
    info: "#8aaef0",
    success: "#6cc490",
    warning: "#f0b357",

    // Custom colors
    // Access in templates with rgb(var(--v-theme-workflow-line-color))
    "custom-hover-color": "#1a2029",
    "custom-border-color": "#2a323d",
  },
};

const relikLight = {
  dark: false,
  colors: {
    // Background colors
    background: "#ffffff",
    surface: "#ffffff",
    "surface-bright": "#ffffff",
    "surface-light": "#f4f6f8",
    "surface-variant": "#3a4452",

    // Font colors
    "on-background": "#1b2027",
    "on-surface": "#1b2027",

    // Base colors
    primary: "#2b59c3",
    secondary: "#3d8a85",
    error: "#c5372c",
    info: "#2b59c3",
    success: "#2e8a57",
    warning: "#b86e00",

    // Custom colors
    // Access in templates with rgb(var(--v-theme-workflow-line-color))
    "custom-hover-color": "#f6f7f9",
    "custom-border-color": "#e1e5ea",
  },
};

export default createVuetify({
  theme: {
    // Follow the OS preference until the user picks a theme in settings.
    defaultTheme:
      localStorage.getItem("theme") ||
      (window.matchMedia?.("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light"),
    options: {
      customProperties: true,
    },
    themes: {
      dark: relikDark,
      light: relikLight,
    },
  },
});
