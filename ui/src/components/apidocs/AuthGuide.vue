<!-- TetraTrace — b1tw1z:3 -->
<!-- How scripts authenticate: key -> /auth/refresh -> access token, headers, lifetimes, roles and errors. -->
<template>
  <div class="tt-auth">
    <ol class="flow" aria-label="Authentication flow">
      <li>
        <span class="n">1</span>
        <b>API key</b>
        <p>A long-lived refresh token. Create it below, in the app (profile menu → API keys) or with <code>admin.py</code>.</p>
        <span class="life">7 days</span>
      </li>
      <li>
        <span class="n">2</span>
        <b>GET /auth/refresh</b>
        <p>Send the key in <code>x-openrelik-refresh-token</code>. The answer holds <code>new_access_token</code>.</p>
        <span class="life">no body</span>
      </li>
      <li>
        <span class="n">3</span>
        <b>Access token</b>
        <p>Send it in <code>x-openrelik-access-token</code> on every API call. When it expires, refresh again.</p>
        <span class="life">5 minutes</span>
      </li>
    </ol>

    <CodeBlock :code="exchange" label="bash" />

    <table class="tt-table">
      <thead>
        <tr><th>Header</th><th>Carries</th><th>Sent to</th><th>Lifetime (setting)</th></tr>
      </thead>
      <tbody>
        <tr>
          <td><code>x-openrelik-refresh-token</code></td>
          <td>Your API key</td>
          <td><code>/auth/refresh</code> only</td>
          <td>7 days <span class="cfg">auth.jwt_header_default_refresh_expire_minutes</span></td>
        </tr>
        <tr>
          <td><code>x-openrelik-access-token</code></td>
          <td>The access token</td>
          <td>Every <code>/api/v1/…</code> call</td>
          <td>5 minutes <span class="cfg">auth.jwt_header_default_access_expire_minutes</span></td>
        </tr>
      </tbody>
    </table>

    <div class="notes">
      <div class="note">
        <h4>No CSRF token needed</h4>
        <p>
          Requests that carry the token in a header skip the CSRF check, so POST, PATCH and DELETE work with just the
          access token. <code>X-CSRF-Token</code> is only for the browser session, which uses cookies.
        </p>
      </div>
      <div class="note">
        <h4>Revoking</h4>
        <p>
          A revoked key stops working at once: <code>/auth/refresh</code> answers 401. Access tokens already issued
          run out within five minutes.
        </p>
      </div>
    </div>

    <h3 id="roles">Roles decide what a key may do</h3>
    <p class="lead">
      A key acts as its owner. The platform role says whether it may change anything; the folder roles (Owner, Editor,
      Viewer) say which cases it can see at all.
    </p>
    <table class="tt-table">
      <thead>
        <tr><th>Role</th><th>Can</th><th>Changes data</th></tr>
      </thead>
      <tbody>
        <tr v-for="r in roles" :key="r.name">
          <td><span class="role">{{ r.name }}</span></td>
          <td>{{ r.can }}</td>
          <td :class="r.write ? 'yes' : 'no'">{{ r.write ? "Yes" : "No (403)" }}</td>
        </tr>
      </tbody>
    </table>
    <p class="small">
      Read-only roles still may search, run SQL over a file, ask the assistant, verify custody and manage their own API
      keys. Admin endpoints (<code>/admin/users</code>) need the admin role; the audit log needs admin, lead or auditor.
    </p>

    <h3 id="errors">Errors</h3>
    <table class="tt-table">
      <thead>
        <tr><th>Status</th><th>Means</th><th>Do</th></tr>
      </thead>
      <tbody>
        <tr v-for="e in errors" :key="e.code">
          <td><span class="code">{{ e.code }}</span></td>
          <td>{{ e.means }}</td>
          <td>{{ e.fix }}</td>
        </tr>
      </tbody>
    </table>
    <p class="small">Errors come back as JSON: <code>{"detail": "…"}</code>, or for 422 a list of <code>{loc, msg, type}</code>.</p>
  </div>
</template>

<script>
import CodeBlock from "./CodeBlock.vue";

export default {
  name: "AuthGuide",
  components: { CodeBlock },
  data: () => ({
    exchange: [
      `curl -s "$TT_URL/auth/refresh" -H "x-openrelik-refresh-token: $TT_API_KEY"`,
      `# {"new_access_token": "eyJhbGciOi…", "new_csrf_token": "…"}`,
      "",
      `curl -s "$TT_URL/api/v1/folders/" -H "x-openrelik-access-token: $TOKEN"`,
    ].join("\n"),
    roles: [
      { name: "admin", can: "Everything, including users and the audit log", write: true },
      { name: "lead", can: "Analyst rights plus reading the audit log", write: true },
      { name: "analyst", can: "Create cases, upload evidence, build and run workflows", write: true },
      { name: "auditor", can: "Read shared cases, plus the audit log", write: false },
      { name: "viewer", can: "Read shared cases", write: false },
    ],
    errors: [
      { code: 401, means: "Token missing, expired or revoked", fix: "Refresh the access token; if that fails, the key is gone" },
      { code: 403, means: "Your role or folder role does not allow it", fix: "Ask an admin for the role, or for access to the case" },
      { code: 404, means: "No such case, file or workflow", fix: "Check the id; deleted items stay gone" },
      { code: 422, means: "The request did not match the schema", fix: "Read detail[].loc and msg for the field" },
      { code: 429, means: "An upload chunk failed five times", fix: "Start the upload again with a new identifier" },
    ],
  }),
};
</script>

<style scoped>
.flow {
  list-style: none;
  padding: 0;
  margin: 0 0 18px;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border: 1px solid var(--ink);
}
.flow li {
  position: relative;
  padding: 18px 20px 16px;
  display: grid;
  gap: 6px;
  align-content: start;
}
.flow li + li {
  border-left: 1px solid var(--line);
}
.flow li + li::before {
  content: "";
  position: absolute;
  left: -8px;
  top: 22px;
  width: 14px;
  height: 14px;
  background: var(--bg);
  border-top: 1px solid var(--ink);
  border-right: 1px solid var(--ink);
  transform: rotate(45deg);
}
.flow .n {
  font: 700 12px var(--tt-font-mono);
  color: var(--muted);
}
.flow b {
  font: 600 15px var(--tt-font-mono);
}
.flow p {
  font-size: 14px;
  color: var(--muted);
}
.flow .life {
  justify-self: start;
  font: 600 11px var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  background: var(--ev);
  color: var(--onev);
  padding: 3px 7px;
  margin-top: 4px;
}
code {
  background: var(--sl);
  padding: 1px 5px;
  font-size: 12.5px;
}
.tt-table {
  margin-top: 18px;
}
.cfg {
  display: block;
  font: 11.5px var(--tt-font-mono);
  color: var(--muted);
}
.notes {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 18px;
}
.note {
  border-left: 3px solid var(--ev);
  padding: 4px 0 4px 14px;
}
.note h4 {
  font-size: 15px;
  margin-bottom: 4px;
}
.note p,
.small,
.lead {
  font-size: 14.5px;
  color: var(--muted);
  max-width: 72ch;
}
h3 {
  font-size: 20px;
  margin: 36px 0 6px;
  scroll-margin-top: 96px;
}
.small {
  margin-top: 10px;
}
.role {
  font: 600 11px var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  border: 1.5px solid var(--ink);
  padding: 2px 6px;
}
.yes {
  color: var(--ok);
}
.no {
  color: var(--warn);
}
.code {
  font: 700 13px var(--tt-font-mono);
  color: var(--err);
}
@media (max-width: 900px) {
  .flow {
    grid-template-columns: minmax(0, 1fr);
  }
  .flow li + li {
    border-left: 0;
    border-top: 1px solid var(--line);
  }
  .flow li + li::before {
    display: none;
  }
  .notes {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
