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

// TetraTrace "Case file" themes: graphite and white surfaces, evidence-bag
// yellow as the signature colour, chain-of-custody red for errors and findings.
// Access any colour in templates with rgb(var(--v-theme-<name>)).
const caseFileDark = {
  dark: true,
  colors: {
    // Background colors
    background: "#121314",
    surface: "#1a1b1d",
    "surface-light": "#212225", // card appbar
    "surface-bright": "#ededeb",
    "surface-variant": "#ededeb", // tooltips: light chip on graphite
    "on-surface-variant": "#121314",

    // Font colors
    "on-background": "#ededeb",
    "on-surface": "#ededeb",
    "on-surface-light": "#ededeb",

    // Base colors
    primary: "#ffd400",
    "on-primary": "#121314",
    secondary: "#a3a3a0",
    "on-secondary": "#121314",
    error: "#ff4d5e",
    info: "#9fb3c8",
    success: "#5bd08a",
    warning: "#ffb020",

    // Custom colors
    evidence: "#ffd400", // highlight / stamp yellow, same in both themes
    "on-evidence": "#111315",
    muted: "#a3a3a0",
    "custom-hover-color": "#212225",
    "custom-border-color": "#333438",
  },
};

const caseFileLight = {
  dark: false,
  colors: {
    // Background colors
    background: "#ffffff",
    surface: "#ffffff",
    "surface-bright": "#ffffff",
    "surface-light": "#ededeb",
    "surface-variant": "#111315", // tooltips: graphite chip
    "on-surface-variant": "#ededeb",

    // Font colors
    "on-background": "#111315",
    "on-surface": "#111315",

    // Base colors: black buttons with evidence-yellow text
    primary: "#111315",
    "on-primary": "#ffd400",
    secondary: "#55575b",
    "on-secondary": "#ffffff",
    error: "#c8102e",
    info: "#3d5a80",
    success: "#1f7a4a",
    warning: "#8a6d00",

    // Custom colors
    evidence: "#ffd400",
    "on-evidence": "#111315",
    muted: "#55575b",
    "custom-hover-color": "#f5f5f3",
    "custom-border-color": "#dadad7",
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
      dark: caseFileDark,
      light: caseFileLight,
    },
  },
});
