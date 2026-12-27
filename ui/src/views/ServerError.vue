<!-- TetraTrace — b1tw1z:3 -->
<!--
  500 / unreachable: "Chain broken", a chain whose middle link has snapped in
  red. Shows the request, status, time and a reference an admin can match, with
  Try again, Copy details and Go to Home.
-->
<template>
  <div class="tt-public tt-error">
    <PublicHeader />
    <main id="main" tabindex="-1" class="er">
      <div class="art" aria-hidden="true">
        <svg class="chain" viewBox="0 0 520 300">
          <rect class="lk" x="20" y="115" width="150" height="70" rx="35" />
          <rect class="lk" x="350" y="115" width="150" height="70" rx="35" />
          <path class="br" d="M235 118 H205 a32 32 0 0 0 0 64 H232" transform="rotate(-10 220 150)" />
          <path class="br" d="M285 118 H315 a32 32 0 0 1 0 64 H288" transform="rotate(12 300 150)" />
          <path class="sp" d="M258 96 262 74M246 102 232 86M272 104 290 92M256 206 252 230M270 200 286 214" />
        </svg>
      </div>
      <div class="copy">
        <span class="kick">{{ kicker }}</span>
        <h1>Chain broken</h1>
        <p class="l">{{ lead }}</p>
        <dl class="path det">
          <template v-for="row in details" :key="row[0]">
            <dt>{{ row[0] }}</dt>
            <dd>{{ row[1] }}</dd>
          </template>
        </dl>
        <div class="acts">
          <v-btn variant="flat" color="primary" height="50" prepend-icon="mdi-refresh" @click="retry">Try again</v-btn>
          <v-btn variant="outlined" class="tt-outline" height="50" :prepend-icon="copied ? 'mdi-check' : 'mdi-content-copy'" @click="copyDetails">{{
            copied ? "Copied" : "Copy details"
          }}</v-btn>
          <v-btn variant="text" height="50" prepend-icon="mdi-home-outline" :to="{ path: '/' }">Go to Home</v-btn>
        </div>
        <p class="help">Admins can check the server and worker status from the System menu in the top bar.</p>
      </div>
    </main>
    <PublicFooter />
  </div>
</template>

<script>
import "@/components/public/public.scss";
import PublicHeader from "@/components/public/PublicHeader.vue";
import PublicFooter from "@/components/public/PublicFooter.vue";

const STATUS_TEXT = {
  500: "Internal Server Error",
  502: "Bad Gateway",
  503: "Service Unavailable",
  504: "Gateway Timeout",
};

function makeRef() {
  const bytes = new Uint8Array(4);
  window.crypto?.getRandomValues?.(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("") || "00000000";
}

export default {
  name: "ServerError",
  components: { PublicHeader, PublicFooter },
  props: {
    // The path the user was opening when the server failed.
    request: { type: String, default: "" },
    // HTTP status, or "unreachable" when the API did not answer.
    status: { type: [String, Number], default: "" },
  },
  data: () => ({
    // Time of day only (no date), in the browser's zone.
    time: new Date().toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
      timeZoneName: "short",
    }),
    ref: makeRef(),
    copied: false,
  }),
  computed: {
    unreachable() {
      return String(this.status) === "unreachable";
    },
    statusLine() {
      if (this.unreachable) return "No response from the API server";
      if (!this.status) return "Unknown";
      const text = STATUS_TEXT[Number(this.status)];
      return text ? `${this.status} ${text}` : String(this.status);
    },
    kicker() {
      if (this.unreachable) return "Server unreachable";
      return this.status ? `Error ${this.status}` : "Server error";
    },
    lead() {
      if (this.unreachable) {
        return "TetraTrace could not reach its API server. It may still be starting, or it has stopped. Try again in a moment; if it keeps happening, send the details below to an admin.";
      }
      return "The server hit an error while handling this request. Try again in a moment; if it keeps happening, send the details below to an admin.";
    },
    details() {
      return [
        ["request", this.request || "/"],
        ["status", this.statusLine],
        ["time", this.time],
        ["ref", this.ref],
      ];
    },
  },
  mounted() {
    document.title = "TetraTrace · Chain broken";
  },
  methods: {
    retry() {
      if (this.request) this.$router.replace(this.request);
      else window.location.reload();
    },
    async copyDetails() {
      const text = this.details.map(([key, value]) => `${key.padEnd(8)} ${value}`).join("\n");
      try {
        await navigator.clipboard.writeText(text);
        this.copied = true;
        setTimeout(() => (this.copied = false), 1600);
      } catch {
        this.copied = false;
      }
    },
  },
};
</script>

<style scoped>
.er {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  align-items: center;
  gap: 40px;
  padding: 64px var(--pad) 88px;
}
.art {
  display: grid;
  place-items: center;
  min-height: 360px;
}
.chain {
  width: 100%;
  max-width: 520px;
  height: auto;
}
.lk {
  fill: none;
  stroke: var(--muted);
  stroke-width: 14;
  stroke-linecap: round;
}
.br {
  fill: none;
  stroke: var(--err);
  stroke-width: 14;
  stroke-linecap: round;
}
.sp {
  stroke: #ffd400;
  stroke-width: 3;
  stroke-linecap: round;
  animation: spark 1.4s ease-in-out infinite alternate;
}
.v-theme--light .sp {
  stroke: #b89800;
}
@keyframes spark {
  from {
    opacity: 1;
  }
  to {
    opacity: 0.35;
  }
}
.kick {
  font: 600 13px var(--tt-font-mono);
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--err);
}
h1 {
  font-size: clamp(42px, 4.7vw, 68px);
  font-weight: 800;
  letter-spacing: -0.03em;
  line-height: 1;
  margin-top: 14px;
}
.l {
  font-size: 18px;
  color: var(--muted);
  margin-top: 18px;
  max-width: 46ch;
}
.det {
  display: grid;
  grid-template-columns: 90px 1fr;
  gap: 4px 14px;
  margin: 22px 0 0;
  border: 1px solid var(--line);
  background: var(--surface);
  font: 13.5px/1.8 var(--tt-font-mono);
  padding: 12px 16px;
  max-width: 520px;
}
.det dt {
  color: var(--muted);
}
.det dd {
  margin: 0;
  font-weight: 500;
  overflow-wrap: anywhere;
}
.acts {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 28px;
}
.help {
  font-size: 13.5px;
  color: var(--muted);
  margin-top: 22px;
  max-width: 56ch;
}
@media (max-width: 960px) {
  .er {
    grid-template-columns: minmax(0, 1fr);
    padding-top: 24px;
    gap: 8px;
  }
  .art {
    min-height: 0;
    padding: 24px 0 8px;
  }
  .chain {
    max-width: 360px;
  }
}
@media (max-width: 600px) {
  .acts .v-btn {
    flex: 1 1 100%;
  }
  .det {
    grid-template-columns: 70px 1fr;
    font-size: 12.5px;
  }
}
</style>
