<!-- TetraTrace — b1tw1z:3 -->
<!-- 404: a hanging evidence tag, "EXHIBIT 404 · NOT IN CUSTODY". -->
<template>
  <div class="tt-public tt-error">
    <PublicHeader :signed-in="signedIn" />
    <main id="main" tabindex="-1" class="er">
      <div class="art" aria-hidden="true">
        <svg class="str" viewBox="0 0 160 150"><path d="M40 0C40 40 10 70 34 118" fill="none" stroke="currentColor" stroke-width="2" /></svg>
        <div class="bigtag">
          <b>EXHIBIT</b>
          <strong>404</strong>
          <span><span>NOT IN CUSTODY</span><span>TetraTrace</span></span>
        </div>
      </div>
      <div class="copy">
        <span class="kick">Error 404</span>
        <h1>Evidence not found</h1>
        <p class="l">
          Nothing in your case files matches this address. It may have been moved, renamed or
          deleted, or it is in a case that has not been shared with you.
        </p>
        <div class="path"><span>path</span> {{ path }}</div>
        <div class="acts">
          <v-btn variant="flat" color="primary" height="50" prepend-icon="mdi-home-outline" :to="{ path: '/' }">Go to Home</v-btn>
          <v-btn variant="outlined" class="tt-outline" height="50" prepend-icon="mdi-help-circle-outline" :to="{ name: 'faq' }"
            >Read the FAQ</v-btn
          >
          <v-btn variant="text" height="50" prepend-icon="mdi-arrow-left" @click="goBack">Go back</v-btn>
        </div>
        <p class="help">
          Deleted it by mistake? Deletions are recorded in the audit log, so an admin can tell you who
          removed it and when.
        </p>
      </div>
    </main>
    <PublicFooter />
  </div>
</template>

<script>
import "@/components/public/public.scss";
import PublicHeader from "@/components/public/PublicHeader.vue";
import PublicFooter from "@/components/public/PublicFooter.vue";
import { checkSignedIn } from "@/components/public/signedIn";

export default {
  name: "NotFound",
  components: { PublicHeader, PublicFooter },
  data: () => ({ signedIn: false }),
  computed: {
    path() {
      return this.$route?.fullPath || window.location.pathname;
    },
  },
  mounted() {
    document.title = "TetraTrace · Evidence not found";
    checkSignedIn().then((yes) => (this.signedIn = yes));
  },
  methods: {
    goBack() {
      if (window.history.length > 1) this.$router.back();
      else this.$router.push("/");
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
  position: relative;
  height: 440px;
  display: grid;
  place-items: center;
}
.str {
  position: absolute;
  top: 0;
  left: 50%;
  width: 160px;
  height: 150px;
  margin-left: -40px;
  color: var(--muted);
}
.bigtag {
  position: relative;
  margin-top: 60px;
  width: 440px;
  max-width: 100%;
  height: 240px;
  background: var(--ev);
  color: var(--onev);
  transform: rotate(-7deg);
  transform-origin: 70% 0;
  clip-path: polygon(54px 0, 100% 0, 100% 100%, 54px 100%, 0 50%);
  padding: 28px 30px 26px 80px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  filter: drop-shadow(0 30px 40px rgba(0, 0, 0, 0.25));
  animation: sway 1.8s cubic-bezier(0.3, 1.4, 0.5, 1) both;
}
.bigtag::before {
  content: "";
  position: absolute;
  left: 30px;
  top: 50%;
  width: 22px;
  height: 22px;
  margin-top: -11px;
  border-radius: 50%;
  background: var(--bg);
  box-shadow: inset 0 0 0 3px rgba(17, 19, 21, 0.5);
}
.bigtag b {
  font: 700 15px var(--tt-font-mono);
  letter-spacing: 0.2em;
}
.bigtag strong {
  font: 700 120px/0.9 var(--tt-font-mono);
  letter-spacing: -0.04em;
}
.bigtag > span {
  font: 600 13px var(--tt-font-mono);
  letter-spacing: 0.14em;
  display: flex;
  justify-content: space-between;
  gap: 12px;
}
@keyframes sway {
  from {
    transform: rotate(-16deg);
  }
  to {
    transform: rotate(-7deg);
  }
}
.kick {
  font: 600 13px var(--tt-font-mono);
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--muted);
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
.path {
  margin-top: 22px;
  border: 1px solid var(--line);
  background: var(--surface);
  font: 13.5px/1.8 var(--tt-font-mono);
  padding: 12px 16px;
  max-width: 520px;
  overflow-wrap: anywhere;
}
.path span {
  color: var(--muted);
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
    height: 300px;
  }
  .bigtag {
    width: 320px;
    height: 176px;
    padding: 20px 22px 18px 62px;
    clip-path: polygon(40px 0, 100% 0, 100% 100%, 40px 100%, 0 50%);
  }
  .bigtag::before {
    left: 22px;
    width: 16px;
    height: 16px;
    margin-top: -8px;
  }
  .bigtag strong {
    font-size: 84px;
  }
  .bigtag b,
  .bigtag > span {
    font-size: 11px;
  }
}
@media (max-width: 600px) {
  .acts .v-btn {
    flex: 1 1 100%;
  }
}
</style>
