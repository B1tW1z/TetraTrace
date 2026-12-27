<!-- TetraTrace — b1tw1z:3 -->
<!--
  "Your API keys" on the API page. Signed out: a sign-in link and the quick
  start with a placeholder. Signed in: create a key (shown once, with copy),
  list and revoke keys, and a quick start that fills in the new key.
-->
<template>
  <div class="tt-keys">
    <div v-if="checking" class="state"><LoadingScreen inline status="Checking sign-in" /> Checking sign-in…</div>

    <div v-else-if="!user" class="signed-out">
      <div>
        <h3>Sign in to manage keys</h3>
        <p>
          Keys belong to your account and act with your role. Sign in and come back here to create one; it then
          drops straight into the quick start below.
        </p>
      </div>
      <v-btn variant="flat" color="primary" height="44" prepend-icon="mdi-login" :to="{ name: 'login', query: { redirect: '/api' } }"
        >Sign in</v-btn
      >
    </div>

    <template v-else>
      <div class="who">
        Signed in as <b>{{ user.display_name || user.username }}</b>
        <span class="role" :class="{ ro: readOnly }">{{ role }}{{ readOnly ? " · read-only" : "" }}</span>
        <span v-if="readOnly" class="ro-note">Your key can read; calls that change data answer 403.</span>
      </div>

      <form class="create" @submit.prevent="create">
        <label class="fld">
          <span>Key name</span>
          <input v-model.trim="name" maxlength="80" placeholder="e.g. nightly-export" required />
        </label>
        <label class="fld grow">
          <span>Note (optional)</span>
          <input v-model.trim="description" maxlength="200" placeholder="What the key is for" />
        </label>
        <v-btn type="submit" variant="flat" color="primary" height="44" :loading="creating" :disabled="!name" prepend-icon="mdi-key-plus"
          >Create key</v-btn
        >
      </form>
      <p class="life">
        Keys last {{ lifetimeText }}, set by the server (<code>auth.jwt_header_default_refresh_expire_minutes</code>).
        Revoke a key the moment you stop using it.
      </p>
      <p v-if="error" class="err" role="alert">{{ error }}</p>

      <div v-if="newKey" class="fresh" role="status">
        <div class="fresh-h">
          <span class="tt-ftag inv">Shown once</span>
          <b>{{ newKey.display_name }}</b>
          <span v-if="newKeyExpiry" class="exp">expires {{ formatDate(newKeyExpiry) }}</span>
          <button type="button" class="dismiss" @click="hideKey">Hide</button>
        </div>
        <p>Copy it now. TetraTrace keeps only a fingerprint, so this is the only time you will see the key.</p>
        <div class="keyrow">
          <code class="key">{{ newKey.token }}</code>
          <v-btn variant="flat" class="copybtn" height="40" :prepend-icon="copied ? 'mdi-check' : 'mdi-content-copy'" @click="copyKey">
            {{ copied ? "Copied" : "Copy key" }}
          </v-btn>
        </div>
      </div>

      <table v-if="keys.length" class="tt-table keys">
        <thead>
          <tr><th>Name</th><th>Note</th><th>Created</th><th>Expires</th><th></th></tr>
        </thead>
        <tbody>
          <tr v-for="key in keys" :key="key.id" :class="{ expired: isExpired(key) }">
            <td><b>{{ key.display_name }}</b></td>
            <td class="muted">{{ key.description || "—" }}</td>
            <td class="mono">{{ formatDate(key.created_at) }}</td>
            <td class="mono">
              {{ formatDate(key.token_exp) }}<span v-if="isExpired(key)" class="tag">expired</span>
            </td>
            <td class="act">
              <template v-if="confirming === key.id">
                <button type="button" class="revoke really" @click="revoke(key)">Revoke now</button>
                <button type="button" class="revoke" @click="confirming = null">Keep</button>
              </template>
              <button v-else type="button" class="revoke" :aria-label="`Revoke ${key.display_name}`" @click="confirming = key.id">
                Revoke
              </button>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else-if="loaded" class="none">No keys yet.</p>
    </template>

    <div id="quick-start" class="qs">
      <h3>Quick start</h3>
      <p v-if="newKey">Your new key is filled in. Paste this into a terminal (needs curl and jq).</p>
      <p v-else>Replace the key placeholder with yours, then paste this into a terminal (needs curl and jq).</p>
      <CodeBlock :code="quick" label="bash" :secret="!!newKey" />
    </div>
  </div>
</template>

<script>
import RestApiClient from "@/RestApiClient";
import settings from "@/settings";
import { useUserStore } from "@/stores/user";
import LoadingScreen from "@/components/LoadingScreen.vue";
import CodeBlock from "./CodeBlock.vue";
import { quickStart } from "./recipes";
import { fetchSessionUser, tokenExpiry } from "./session";

export default {
  name: "ApiKeysPanel",
  components: { CodeBlock, LoadingScreen },
  emits: ["key"],
  data: () => ({
    userStore: useUserStore(),
    checking: true,
    loaded: false,
    keys: [],
    name: "",
    description: "",
    creating: false,
    newKey: null,
    copied: false,
    confirming: null,
    error: "",
  }),
  computed: {
    user() {
      return this.userStore.user;
    },
    role() {
      if (!this.user) return "";
      return this.user.is_admin ? "admin" : this.user.role || "analyst";
    },
    readOnly() {
      return ["auditor", "viewer"].includes(this.role);
    },
    quick() {
      return quickStart({ url: settings.apiServerUrl, key: this.newKey?.token });
    },
    newKeyExpiry() {
      return this.newKey ? tokenExpiry(this.newKey.token) : null;
    },
    // From an existing key: expiry minus creation, rounded to days.
    lifetimeText() {
      const key = this.keys.find((k) => k.created_at && k.token_exp);
      if (!key) return "7 days by default";
      const days = Math.round((this.parse(key.token_exp) - this.parse(key.created_at)) / 86400000);
      return days >= 1 ? `${days} day${days === 1 ? "" : "s"}` : "less than a day";
    },
  },
  async mounted() {
    if (!this.user) {
      const user = await fetchSessionUser();
      if (user) this.userStore.user = user;
    }
    this.checking = false;
    if (this.user) this.load();
  },
  methods: {
    async load() {
      try {
        const keys = await RestApiClient.getUserApiKeys();
        this.keys = Array.isArray(keys) ? [...keys].sort((a, b) => (b.id || 0) - (a.id || 0)) : [];
      } catch {
        this.error = "Your keys could not be loaded. Try again in a moment.";
      }
      this.loaded = true;
    },
    async create() {
      if (!this.name) return;
      this.creating = true;
      this.error = "";
      try {
        // The server sets the lifetime; expire_minutes is sent for older servers.
        const created = await RestApiClient.createUserApiKey(this.name, 10080, this.description);
        const keyName = created.display_name || this.name;
        this.newKey = { token: created.token, display_name: keyName, id: null };
        this.$emit("key", created.token);
        this.copied = false;
        this.name = "";
        this.description = "";
        await this.load();
        // The create call does not return the id; the newest key with this name is the one.
        const mine = this.keys.filter((k) => k.display_name === keyName).sort((a, b) => b.id - a.id)[0];
        if (this.newKey && mine) this.newKey.id = mine.id;
      } catch (error) {
        this.error = error?.response?.data?.detail
          ? `The key was not created: ${error.response.data.detail}`
          : "The key was not created. Check that the server is running.";
      }
      this.creating = false;
    },
    async revoke(key) {
      this.error = "";
      try {
        await RestApiClient.deleteUserApiKey(key.id);
        // Revoking the key that is still shown above: hide it, it no longer works.
        if (this.newKey && this.newKey.id === key.id) this.hideKey();
        this.confirming = null;
        await this.load();
      } catch {
        this.error = `“${key.display_name}” could not be revoked. Try again.`;
      }
    },
    hideKey() {
      this.newKey = null;
      this.$emit("key", "");
    },
    async copyKey() {
      try {
        await navigator.clipboard.writeText(this.newKey.token);
        this.copied = true;
      } catch {
        this.copied = false;
      }
    },
    // The server sends naive UTC times for token_exp.
    parse(value) {
      if (!value) return NaN;
      const text = String(value);
      return Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(text) ? text : `${text}Z`);
    },
    isExpired(key) {
      return this.parse(key.token_exp) < Date.now();
    },
    formatDate(value) {
      const time = value instanceof Date ? value.getTime() : this.parse(value);
      if (Number.isNaN(time)) return "—";
      return new Date(time).toLocaleString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    },
  },
};
</script>

<style scoped>
.tt-keys {
  border: 1px solid var(--ink);
  padding: 24px;
  background: var(--surface);
}
.state {
  display: flex;
  align-items: center;
  gap: 12px;
  color: var(--muted);
  font: 500 13px var(--tt-font-mono);
}
.signed-out {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  flex-wrap: wrap;
}
.signed-out h3,
.qs h3 {
  font-size: 18px;
  margin-bottom: 4px;
}
.signed-out p,
.qs p {
  color: var(--muted);
  font-size: 14.5px;
  max-width: 62ch;
}
.who {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  font-size: 15px;
}
.role {
  font: 600 11px var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  border: 1.5px solid var(--ink);
  padding: 3px 7px;
}
.role.ro {
  border-color: var(--warn);
  color: var(--warn);
}
.ro-note {
  color: var(--muted);
  font-size: 14px;
}
.create {
  display: flex;
  align-items: flex-end;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 18px;
}
.fld {
  display: grid;
  gap: 6px;
  font: 600 11.5px var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--muted);
}
.fld.grow {
  flex: 1;
  min-width: 220px;
}
.fld input {
  height: 44px;
  min-width: 220px;
  border: 1.5px solid var(--ink);
  background: var(--bg);
  color: var(--ink);
  padding: 0 12px;
  font: 400 15px var(--tt-font-sans);
  letter-spacing: 0;
  text-transform: none;
}
.fld input:focus-visible {
  outline: 2px solid var(--ev);
  outline-offset: 2px;
}
.life {
  font-size: 13.5px;
  color: var(--muted);
  margin-top: 10px;
}
.life code {
  background: var(--sl);
  padding: 1px 5px;
  font-size: 12px;
}
.err {
  color: var(--err);
  margin-top: 10px;
  font-size: 14px;
}
.fresh {
  margin-top: 18px;
  border: 2px solid var(--ev);
  padding: 16px;
}
.fresh-h {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.fresh .exp {
  font: 500 12.5px var(--tt-font-mono);
  color: var(--muted);
}
.dismiss {
  margin-left: auto;
  background: none;
  border: 1px solid var(--line);
  color: var(--ink);
  padding: 4px 10px;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.fresh p {
  font-size: 14px;
  margin-top: 10px;
}
.keyrow {
  display: flex;
  gap: 10px;
  align-items: center;
  margin-top: 10px;
}
.key {
  flex: 1;
  min-width: 0;
  font: 12.5px/1.5 var(--tt-font-mono);
  background: #111315;
  color: #ffd400;
  padding: 10px 12px;
  word-break: break-all;
  user-select: all;
}
.copybtn {
  background: #ffd400 !important;
  color: #111315 !important;
}
.keys {
  margin-top: 20px;
}
.keys .muted {
  color: var(--muted);
}
.keys .mono {
  font: 12.5px var(--tt-font-mono);
  white-space: nowrap;
}
.keys .tag {
  margin-left: 6px;
  font: 600 10.5px var(--tt-font-mono);
  text-transform: uppercase;
  color: var(--err);
}
.keys tr.expired td {
  opacity: 0.7;
}
.act {
  text-align: right;
  white-space: nowrap;
}
.revoke {
  background: none;
  border: 1px solid var(--line);
  color: var(--ink);
  padding: 4px 10px;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.revoke + .revoke {
  margin-left: 6px;
}
.revoke:hover {
  border-color: #c8102e;
}
.revoke.really {
  background: #c8102e;
  border-color: #c8102e;
  color: #fff;
}
.none {
  margin-top: 16px;
  color: var(--muted);
  font-size: 14px;
}
.qs {
  margin-top: 26px;
  padding-top: 22px;
  border-top: 1px solid var(--line);
  scroll-margin-top: 96px;
}
.qs .tt-code {
  margin-top: 12px;
}
@media (max-width: 700px) {
  .tt-keys {
    padding: 16px;
  }
  .keyrow {
    flex-direction: column;
    align-items: stretch;
  }
  .keys th:nth-child(2),
  .keys td:nth-child(2),
  .keys th:nth-child(3),
  .keys td:nth-child(3) {
    display: none;
  }
}
</style>
