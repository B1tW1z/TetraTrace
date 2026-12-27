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
  <main id="main" tabindex="-1" class="login">

    <!-- Brand panel: graphite in both themes, evidence-tag yellow mark. -->
    <section class="login-brand">
      <svg class="brand-art" viewBox="0 0 400 360" aria-hidden="true">
        <path d="M200 20 380 340H20Z" />
        <path d="M200 20V250M20 340l180-90 180 90" />
        <circle cx="200" cy="250" r="14" />
      </svg>
      <img src="/logo.svg" width="56" height="56" alt="" class="brand-logo" />
      <h1 class="brand-name">TetraTrace</h1>
      <p class="brand-lede">
        Disk, memory, network, malware, log, email, document and metadata
        forensics in one workflow.
      </p>
      <ul class="brand-workers">
        <li v-for="worker in workers" :key="worker.name">
          <span class="worker-name">{{ worker.name }}</span>
          <span class="worker-tool mono">{{ worker.tool }}</span>
        </li>
      </ul>
    </section>

    <!-- Sign-in form -->
    <section class="login-form">
      <div class="form-inner">
        <!-- Create account (self-registration, if the server allows it) -->
        <template v-if="mode === 'register'">
          <h2 class="form-title">Create account</h2>
          <p class="text-body-2 text-medium-emphasis mb-6">
            {{
              registration.require_approval
                ? "An admin approves new accounts before they can sign in."
                : "You can sign in as soon as the account exists."
            }}
          </p>
          <!-- TetraTrace — b1tw1z:3: errors stay next to the form (role=alert) instead of a toast. -->
          <v-alert
            v-if="showError && !registered"
            type="error"
            variant="tonal"
            density="compact"
            class="mb-4 form-error"
            role="alert"
            >{{ error }}</v-alert
          >
          <v-alert v-if="registered" type="success" variant="tonal" class="mb-4">{{
            registered
          }}</v-alert>
          <v-form v-else @submit.prevent="submitRegistration">
            <v-text-field
              v-model="reg.username"
              label="Username"
              prepend-inner-icon="mdi-account-outline"
              variant="outlined"
              class="mb-3"
              autocomplete="username"
              hint="3-64 characters: letters, digits, dot, dash, underscore"
            ></v-text-field>
            <v-text-field
              v-model="reg.display_name"
              label="Full name (optional)"
              variant="outlined"
              class="mb-3"
              hide-details
            ></v-text-field>
            <v-text-field
              v-model="reg.password"
              label="Password"
              type="password"
              prepend-inner-icon="mdi-lock-outline"
              variant="outlined"
              class="mb-3"
              autocomplete="new-password"
              hint="At least 10 characters"
            ></v-text-field>
            <v-text-field
              v-model="reg.confirm"
              label="Repeat password"
              type="password"
              variant="outlined"
              class="mb-4"
              autocomplete="new-password"
              :error-messages="reg.confirm && reg.confirm !== reg.password ? ['Passwords do not match'] : []"
            ></v-text-field>
            <v-btn
              type="submit"
              variant="flat"
              size="large"
              class="text-none"
              block
              color="primary"
              :loading="registering"
              :disabled="!canRegister"
            >
              Create account
            </v-btn>
          </v-form>
          <v-btn variant="text" class="text-none mt-4 px-0" @click="mode = 'signin'"
            >Back to sign in</v-btn
          >
        </template>

        <template v-else>
        <h2 class="form-title">Sign in</h2>
        <p class="text-body-2 text-medium-emphasis mb-6">
          Use your investigator account.
        </p>
        <v-sheet v-if="authMethods.includes('local')" color="transparent">
          <v-alert
            v-if="showError && !lockout"
            type="error"
            variant="tonal"
            density="compact"
            class="mb-4 form-error"
            role="alert"
            >{{ error }}</v-alert
          >
          <!-- TetraTrace — b1tw1z:3: sign-in lockout after repeated failures (HTTP 429). -->
          <v-alert
            v-if="lockout"
            type="warning"
            variant="tonal"
            density="compact"
            class="mb-4 lockout"
            title="Sign-in locked"
            role="alert"
            >{{ lockout }}</v-alert
          >
          <v-form @submit.prevent>
            <v-text-field
              v-model="username"
              label="Username"
              prepend-inner-icon="mdi-account-outline"
              variant="outlined"
              class="mb-3"
              autocomplete="username"
              required
              hide-details
            ></v-text-field>
            <v-text-field
              v-model="password"
              label="Password"
              variant="outlined"
              prepend-inner-icon="mdi-lock-outline"
              type="password"
              class="mb-4"
              autocomplete="current-password"
              required
              hide-details
            ></v-text-field>
            <v-btn
              type="submit"
              variant="flat"
              size="large"
              class="text-none"
              block
              color="primary"
              @click="submitUsernamePassword"
            >
              Sign in
            </v-btn>
          </v-form>
        </v-sheet>

        <div
          v-if="
            authMethods.includes('local') &&
            authMethods.filter((item) => item !== 'local').length
          "
          class="text-center text-medium-emphasis my-6"
        >
          Or sign in with
        </div>

        <v-btn
          v-for="authMethod in authMethods.filter((item) => item !== 'local')"
          :key="authMethod"
          variant="outlined"
          :prepend-icon="getAuthIcon(authMethod)"
          :href="loginUrl + '/' + authMethod"
          class="text-none mb-3"
          size="large"
          block
        >
          {{ $filters.capitalizeFirstLetter(authMethod) }}
        </v-btn>
        <p
          v-if="registration.enabled && authMethods.includes('local')"
          class="text-body-2 text-medium-emphasis mt-6"
        >
          New here?
          <a href="#" class="create-link" @click.prevent="mode = 'register'">Create an account</a>
        </p>
        </template>

        <!-- TetraTrace — b1tw1z:3: way back to the public pages, and the signature. -->
        <nav class="login-links" aria-label="About TetraTrace">
          <router-link :to="{ name: 'welcome' }">About TetraTrace</router-link>
          <router-link :to="{ name: 'faq' }">FAQ</router-link>
          <router-link :to="{ name: 'terms' }">Terms</router-link>
        </nav>
        <p class="login-sig mono">made by b1tw1z:3</p>
      </div>
    </section>
  </main>
</template>

<script>
import settings from "@/settings";
import axios from "axios";
import { useTheme } from "vuetify";
import { useUserSettings } from "@/composables/useUserSettings";
import { localizeUtcClock } from "@/utils/timeZone";

export default {
  name: "Login",
  data: () => ({
    workers: [
      { name: "Disk", tool: "Sleuth Kit" },
      { name: "Memory", tool: "Volatility 3" },
      { name: "Network", tool: "TShark" },
      { name: "IDS", tool: "Suricata" },
      { name: "Malware", tool: "YARA + pefile" },
      { name: "Antivirus", tool: "ClamAV" },
      { name: "Logs", tool: "Linux, EVTX, web" },
      { name: "Email", tool: "SPF, DKIM, links" },
      { name: "Documents", tool: "oletools, PDF" },
      { name: "IOCs", tool: "10 indicator types" },
      { name: "Metadata", tool: "ExifTool" },
    ],
    mode: "signin",
    registration: { enabled: false, require_approval: true },
    reg: { username: "", display_name: "", password: "", confirm: "" },
    registering: false,
    registered: "",
    username: "",
    password: "",
    showError: false,
    error: "",
    lockout: "",
    redirect_url: null,
  }),
  watch: {
    username() {
      this.lockout = ""; // the lock is per username
      this.showError = false;
    },
    mode() {
      this.showError = false;
    },
  },
  computed: {
    canRegister() {
      return (
        this.reg.username.length >= 3 &&
        this.reg.password.length >= 10 &&
        this.reg.password === this.reg.confirm
      );
    },
    loginUrl() {
      return settings.apiServerUrl + "/login";
    },
    authMethods() {
      return settings.authMethods;
    },
  },
  methods: {
    async loadRegistrationInfo() {
      try {
        const response = await axios.get(`${settings.apiServerUrl}/auth/registration`, {
          withCredentials: true,
        });
        this.registration = response.data;
      } catch {
        this.registration = { enabled: false, require_approval: true };
      }
      // "Request access" on the public pages links here with ?register=1.
      if (this.mode === "register" && !this.registration.enabled) this.mode = "signin";
    },
    async submitRegistration() {
      if (!this.canRegister) return;
      this.registering = true;
      try {
        const response = await axios.post(
          `${settings.apiServerUrl}/auth/register`,
          {
            username: this.reg.username,
            password: this.reg.password,
            display_name: this.reg.display_name || null,
          },
          { withCredentials: true }
        );
        this.showError = false;
        this.registered = response.data.detail;
        this.username = this.reg.username;
        this.reg = { username: "", display_name: "", password: "", confirm: "" };
      } catch (err) {
        this.handleError(err);
      } finally {
        this.registering = false;
      }
    },
    async submitUsernamePassword() {
      if (!this.username.trim() || !this.password) {
        // Say what is missing instead of doing nothing.
        this.error = !this.username.trim() ? "Enter your username." : "Enter your password.";
        this.showError = true;
        return;
      }

      try {
        await this.loginUser(); // 1. Attempt to log in the user
        this.lockout = "";
        this.showError = false;
        this.$router.replace({ name: "home" }); // 2. Redirect to the home page
      } catch (err) {
        if (err.response?.status === 429) {
          // Locked after repeated failures: keep the message (with its retry time) on screen,
          // with the time in the user's zone.
          const detail = err.response.data?.detail;
          const text = typeof detail === "string" ? detail : "Too many failed sign-in attempts. Try again later.";
          this.lockout = localizeUtcClock(text, useUserSettings().settings.TimeZone);
          this.showError = false;
          this.password = "";
          return;
        }
        this.handleError(err);
      }
    },

    async loginUser() {
      // Prepare form data for login request
      const formData = new FormData();
      formData.append("username", this.username);
      formData.append("password", this.password);

      // Send login request
      const response = await axios.post(
        `${settings.apiServerUrl}/auth/local`,
        formData,
        {
          headers: {
            "Content-Type": "multipart/form-data",
          },
          withCredentials: true, // Include credentials for cross-origin requests
        }
      );

      // Check if login was successful
      if (response.status !== 200) {
        throw new Error("Login failed");
      }
    },

    handleError(err) {
      // Display error message to the user
      const detail = err.response?.data?.detail;
      this.error = (Array.isArray(detail) ? detail[0]?.msg : detail) || "An error occurred.";
      this.showError = true;
      // Clear password field after error
      this.password = "";
    },

    getAuthIcon(authMethod) {
      // Map authentication methods to icons
      const iconMap = {
        google: "mdi-google",
      };
      return iconMap[authMethod] || "mdi-account";
    },
  },
  mounted() {
    this.loadRegistrationInfo();
    const theme = useTheme();
    if (localStorage.getItem("theme")) {
      theme.change(localStorage.getItem("theme"));
    } else {
      theme.change(
        window.matchMedia?.("(prefers-color-scheme: dark)").matches
          ? "dark"
          : "light"
      );
    }
  },
  created() {
    const urlParams = new URLSearchParams(window.location.search);
    // Only a real deep link is remembered; otherwise clear any stale one from an earlier visit.
    const redirect_url = this.$route?.query?.redirect || urlParams.get("redirect");
    if (redirect_url && redirect_url !== "/") sessionStorage.setItem("redirect_url", redirect_url);
    else sessionStorage.removeItem("redirect_url");
    if (urlParams.get("register") || this.$route?.query?.register) this.mode = "register";
  },
};
</script>

<style scoped>
.login {
  min-height: 100vh;
  display: grid;
  grid-template-columns: minmax(0, 5fr) minmax(0, 4fr);
  background: rgb(var(--v-theme-background));
}

/* Brand panel stays graphite in light and dark themes. */
.login-brand {
  position: relative;
  overflow: hidden;
  background: #121314;
  color: #ededeb;
  padding: clamp(32px, 6vw, 88px);
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 18px;
}
.brand-art {
  position: absolute;
  right: -8%;
  bottom: -10%;
  width: min(62%, 520px);
  fill: none;
  stroke: #ffd400;
  stroke-width: 3;
  stroke-linejoin: round;
  opacity: 0.16;
  pointer-events: none;
}
.brand-art circle {
  fill: #ff4d5e;
  stroke: none;
  opacity: 1;
}
.brand-logo {
  display: block;
  position: relative;
}
.brand-name {
  position: relative;
  margin: 0;
  font-size: clamp(40px, 5.2vw, 64px);
  font-weight: 700;
  line-height: 1.02;
  letter-spacing: -0.02em;
}
.brand-lede {
  position: relative;
  margin: 0;
  max-width: 34ch;
  font-size: 18px;
  line-height: 1.45;
  color: #c9c9c4;
}
.brand-workers {
  position: relative;
  list-style: none;
  margin: 18px 0 0;
  padding: 0;
  max-width: 620px;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  column-gap: 32px;
}
.brand-workers li {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  padding: 11px 0;
  border-top: 1px solid #333438;
}
.brand-workers li:nth-last-child(-n + 2) {
  border-bottom: 1px solid #333438;
}
.worker-name {
  font-weight: 600;
}
.worker-tool {
  color: #a3a3a0;
  font-size: 13px;
  text-align: end;
}

.login-form {
  /* Surface colour so the form reads as its own panel next to the graphite brand panel in dark mode. */
  background: rgb(var(--v-theme-surface));
  display: grid;
  place-items: center;
  padding: clamp(32px, 5vw, 72px) 24px;
}
.form-inner {
  width: 100%;
  max-width: 380px;
}
.create-link {
  color: rgb(var(--v-theme-on-surface));
  font-weight: 600;
}
.login-links {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 18px;
  margin-top: 40px;
  padding-top: 16px;
  border-top: 1px solid rgb(var(--v-theme-custom-border-color));
  font-size: 13.5px;
}
.login-links a {
  color: rgb(var(--v-theme-muted));
  text-decoration: none;
}
.login-links a:hover {
  color: rgb(var(--v-theme-on-surface));
  text-decoration: underline;
}
.login-sig {
  margin: 10px 0 0;
  font-size: 12px;
  color: rgb(var(--v-theme-muted));
}
.form-title {
  font-size: 28px;
  font-weight: 700;
  letter-spacing: -0.01em;
  margin: 0 0 4px;
}

@media (max-width: 860px) {
  .login {
    grid-template-columns: minmax(0, 1fr);
  }
  .login-brand {
    padding-block: 40px 32px;
  }
  .brand-workers {
    display: none;
  }
}
</style>
