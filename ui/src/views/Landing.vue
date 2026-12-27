<!-- TetraTrace — b1tw1z:3 -->
<!--
  Public landing page ("Evidence board"). The page reads as a case file:
  folder tabs label each section, a yellow exhibit tag and a FLAGGED stamp sit
  on a real product shot, and the how-it-works section runs a live console
  (scan line over a hex dump, verdict stamps landing on each task).
  Motion respects prefers-reduced-motion.
-->
<template>
  <div class="tt-public tt-landing">
    <PublicHeader :active="activeSection" :signed-in="signedIn" />

    <main id="main" tabindex="-1">
      <!-- Hero -->
      <section id="top" class="hero">
        <div class="hero-copy">
          <span class="tt-ftag">Case file · open-source DFIR</span>
          <h1>Every artefact.<br />One <span class="hl">case file.</span></h1>
          <p class="lede only-d">
            TetraTrace runs disk, memory, network, malware, log, email, document and metadata
            analysis as one workflow, stamps a verdict on every task and writes a PDF report with
            the evidence hashes. All of it on your own machine.
          </p>
          <p class="lede only-m">
            Disk, memory, network, malware, log, email, document and metadata forensics in one
            workflow, with a verdict on every task. On your own machine.
          </p>
          <div class="cta only-d">
            <v-btn v-if="signedIn" variant="flat" color="primary" height="50" class="big" :to="{ name: 'home' }">Open dashboard</v-btn>
            <template v-else>
              <v-btn variant="flat" color="primary" height="50" class="big" :to="{ name: 'login' }">Sign in</v-btn>
              <v-btn variant="outlined" class="tt-outline big" height="50" :to="requestAccess">Request access</v-btn>
            </template>
            <v-btn variant="text" height="50" class="big" :href="githubUrl" target="_blank" rel="noopener" prepend-icon="mdi-github"
              >View on GitHub</v-btn
            >
          </div>
          <div class="facts only-d">
            <span><b>11</b> workers</span><span><b>7</b> templates</span><span>Docker or Podman</span><span>WTFPL</span>
          </div>
        </div>

        <div class="board" role="img" aria-label="Product screenshot: a case folder in TetraTrace with an exhibit tag and a Flagged stamp">
          <svg class="string" viewBox="0 0 120 60" aria-hidden="true">
            <path d="M2 4C30 6 50 40 92 38" fill="none" stroke="currentColor" stroke-width="1.5" />
          </svg>
          <div class="etag">
            <b>EXHIBIT A</b>
            <span>c2-beacon.pcap</span>
            <small>sha256 9f86d081…0f00a08</small>
          </div>
          <div class="shot">
            <div class="shot-bar"><i></i><i></i><span>tetratrace.local · case folder</span></div>
            <img src="/landing/case-folder.webp" alt="" width="1428" height="830" />
          </div>
          <div class="bigstamp">FLAGGED</div>
          <div class="sheet">
            <div class="sheet-h"><span>Network triage</span><span>6 tasks</span></div>
            <ol>
              <li>Full assessment <VerdictStamp status="SUCCESS" /></li>
              <li>Cleartext protocols <VerdictStamp status="SUCCESS" flagged /></li>
              <li>Suricata IDS alerts <VerdictStamp status="SUCCESS" flagged /></li>
              <li>IOCs <VerdictStamp status="SUCCESS" /></li>
            </ol>
          </div>
        </div>

        <div class="mcta only-m">
          <v-btn v-if="signedIn" variant="flat" color="primary" height="52" block :to="{ name: 'home' }">Open dashboard</v-btn>
          <template v-else>
            <v-btn variant="flat" color="primary" height="52" block :to="{ name: 'login' }">Sign in</v-btn>
            <v-btn variant="outlined" class="tt-outline" height="52" block :to="requestAccess">Request access</v-btn>
          </template>
        </div>
        <div class="mfacts only-m">
          <span>11 workers</span>·<span>7 templates</span>·<span>WTFPL</span>·<a :href="githubUrl" target="_blank" rel="noopener">GitHub</a>
        </div>
      </section>

      <!-- Workers -->
      <section id="workers" class="sec">
        <div class="sh">
          <div>
            <span class="tt-ftag">02 · Workers</span>
            <h2>Eleven workers.<br />One intake.</h2>
          </div>
          <p>
            Each worker is a container that runs a proven open-source tool and reports a priority.
            Add the upstream OpenRelik workers when a case needs more.
          </p>
        </div>
        <ul class="wk">
          <li v-for="(worker, i) in workers" :key="worker.name">
            <span class="no">ITEM {{ String(i + 1).padStart(2, "0") }}<v-icon :icon="worker.icon" size="24" /></span>
            <b>{{ worker.name }}</b>
            <code>{{ worker.tool }}</code>
            <small>{{ worker.does }}</small>
          </li>
          <li class="up">
            <span class="no">OPTIONAL<v-icon icon="mdi-plus" size="24" /></span>
            <b>Upstream workers</b>
            <code>OpenRelik</code>
            <small>Hayabusa, capa, Plaso and more</small>
          </li>
        </ul>
      </section>

      <!-- How it works: four steps beside the live console -->
      <section id="how-it-works" class="sec dark">
        <div class="sh">
          <div>
            <span class="tt-ftag inv">03 · Procedure</span>
            <h2>From evidence<br />to report in four steps.</h2>
          </div>
          <p>
            No scripts to glue together. The case folder holds the evidence, the workflow, the
            results and the report.
          </p>
        </div>
        <div class="proc">
          <ol class="steps">
            <li v-for="(step, i) in steps" :key="step.title" :class="{ done: i < activeStep, on: i === activeStep }">
              <span class="n">{{ String(i + 1).padStart(2, "0") }}</span>
              <div>
                <h3>{{ step.title }}</h3>
                <p>{{ step.text }}</p>
              </div>
            </li>
          </ol>

          <div ref="console" class="con" role="img" aria-label="Example run: the Network triage workflow on c2-beacon.pcap">
            <div class="con-h">
              <span class="lbl">workflow</span><b>Network triage</b><span class="dot-sep">·</span><b>c2-beacon.pcap</b>
              <span class="sp"></span>
              <span class="rec" :class="{ idle: !scanning }">{{ scanning ? "scanning" : "complete" }}</span>
            </div>
            <div class="con-hash"><span>sha256</span> 9f86d081884c7d65…5d6c15b0f00a08</div>
            <div class="hex" aria-hidden="true">
              <!-- eslint-disable-next-line vue/no-v-html -- constant markup defined in this file -->
              <div v-html="hexDump"></div>
              <span v-if="scanning" class="scan"></span>
            </div>
            <ul class="tasks">
              <li v-for="(task, i) in tasks" :key="task.name">
                <span class="t">{{ task.t }}</span>
                <span class="w">{{ task.worker }}</span>
                <span class="d">{{ task.name }}</span>
                <span class="v">
                  <VerdictStamp :status="i < done ? 'SUCCESS' : 'PROGRESS'" :flagged="task.flagged" />
                  <span v-if="i >= done" class="running">running</span>
                </span>
              </li>
            </ul>
            <div class="con-f">
              <span>{{ done }}/{{ tasks.length }} tasks</span>
              <span class="bar"><i :style="{ width: (done / tasks.length) * 100 + '%' }"></i></span>
              <span v-if="flaggedLanded" class="prio">priority HIGH</span>
              <span v-if="done === tasks.length">PDF ready</span>
              <button v-if="!reducedMotion && done === tasks.length" type="button" class="replay" aria-label="Replay the example" @click="replay">
                <v-icon icon="mdi-replay" size="16" />
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- Templates -->
      <section id="templates" class="sec">
        <div class="sh">
          <div>
            <span class="tt-ftag">04 · Templates</span>
            <h2>Seven workflows,<br />ready to run.</h2>
          </div>
          <p>
            Pick the template that fits the evidence. Every one also runs the metadata step, and you
            can save your own workflow as a template.
          </p>
        </div>
        <ul class="tpl">
          <li v-for="(tpl, i) in templates" :key="tpl.name" class="tc" :data-n="'T' + (i + 1)">
            <div>
              <b>{{ tpl.name }}</b>
              <p>{{ tpl.text }}</p>
              <code>{{ tpl.tools }}</code>
            </div>
          </li>
        </ul>
      </section>

      <!-- Privacy / custody -->
      <section id="privacy" class="sec">
        <div class="priv">
          <div>
            <span class="tt-ftag">05 · Custody</span>
            <h2>Evidence never<br />leaves the room.</h2>
            <p class="sub">
              Every worker runs in a container on your machine under Docker or Podman. There is no
              cloud account and nothing to upload anywhere else.
            </p>
            <ul class="ck">
              <li v-for="row in custody" :key="row[0]">
                <v-icon icon="mdi-check" size="20" /><b>{{ row[0] }}</b><span>{{ row[1] }}</span>
              </li>
            </ul>
            <p class="fine">
              Optional outbound lookups only: ClamAV and Suricata signature updates, and the CIRCL
              hash lookup in the IOC worker, which is off by default.
            </p>
          </div>
          <div class="room" role="img" aria-label="Diagram: browser, TetraTrace, Ollama and eleven worker containers all inside your machine; nothing goes to the cloud">
            <span class="lab">YOUR MACHINE</span>
            <span class="nocloud"><v-icon icon="mdi-close" size="16" /><s>evidence → cloud</s></span>
            <div class="rg">
              <div class="col">
                <div class="rb">Browser<small>investigators · admin · auditor</small></div>
                <div class="rb y"><b>TetraTrace</b><small>UI · API · audit log · PDF</small></div>
                <div class="rb">Ollama<small>Qwen2.5 3B</small></div>
              </div>
              <div class="rb">
                Workers <small>11 containers</small>
                <div class="minis">
                  <span v-for="worker in workers" :key="worker.name" :title="worker.name"><v-icon :icon="worker.icon" size="16" /></span>
                  <span title="Upstream workers"><v-icon icon="mdi-plus" size="16" /></span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- Assistant -->
      <section id="assistant" class="sec tint">
        <div class="asst">
          <div>
            <span class="tt-ftag">06 · Assistant</span>
            <h2>A briefing,<br />not a black box.</h2>
            <p class="sub">
              Ask the built-in assistant to summarise a case. The findings come straight from the
              worker reports; the small local model only rewrites them into a short briefing, and
              says it may be wrong.
            </p>
            <ul class="ck">
              <li v-for="row in assistantFacts" :key="row[0]">
                <v-icon icon="mdi-check" size="20" /><b>{{ row[0] }}</b><span>{{ row[1] }}</span>
              </li>
            </ul>
          </div>
          <div class="chat" role="img" aria-label="Example: the case assistant summarising a case with findings linked to worker reports">
            <div class="chat-h">
              <img src="/logo.svg" width="24" height="24" alt="" />
              <span class="t">Case assistant</span>
              <span class="sp"></span>
              <span class="badge-off">Qwen2.5 3B · offline</span>
            </div>
            <div class="chat-b">
              <div class="msg-u">Summarise this case</div>
              <div class="msg-a">
                <div class="caveat"><v-icon icon="mdi-information-outline" size="16" />AI briefing · local model, may be wrong</div>
                <p>
                  The network capture shows a host talking to 203.0.113.50 on a regular interval,
                  and Suricata raised alerts on it. Cleartext telnet and FTP sessions also appear.
                  Confirm both in the reports.
                </p>
                <span class="ghead"><span>Grounded findings</span><span>from worker reports</span></span>
                <ul class="finds">
                  <li><span class="tt-sev high">HIGH</span><span>Suricata IDS: alerts on c2-beacon.pcap</span><span class="src">c2-beacon.pcap-suricata.txt</span></li>
                  <li><span class="tt-sev high">HIGH</span><span>Cleartext protocols: telnet and FTP sessions</span><span class="src">c2-beacon.pcap-threat-report.txt</span></li>
                  <li><span class="tt-sev med">MEDIUM</span><span>IOCs: 4 external IPv4 addresses</span><span class="src">c2-beacon.pcap-iocs.csv</span></li>
                </ul>
              </div>
            </div>
            <div class="chat-in">
              <div class="fld">Ask about this case…</div>
              <span class="send"><v-icon icon="mdi-send" size="20" /></span>
            </div>
          </div>
        </div>
      </section>

      <!-- Call to action -->
      <section class="cta-band">
        <div>
          <h2>Open a case.</h2>
          <p>
            Sign in with your investigator account, or request access and an admin will approve it
            and pick your role.
          </p>
          <code>git clone {{ githubUrl }} &amp;&amp; ./start.sh</code>
        </div>
        <div class="cta-acts">
          <v-btn v-if="signedIn" variant="flat" class="btn-ink" height="50" :to="{ name: 'home' }">Open dashboard</v-btn>
          <template v-else>
            <v-btn variant="flat" class="btn-ink" height="50" :to="{ name: 'login' }">Sign in</v-btn>
            <v-btn variant="outlined" color="#111315" height="50" :to="requestAccess">Request access</v-btn>
          </template>
          <v-btn variant="outlined" color="#111315" height="50" :href="githubUrl" target="_blank" rel="noopener" prepend-icon="mdi-github">GitHub</v-btn>
        </div>
      </section>
    </main>

    <PublicFooter />
  </div>
</template>

<script>
import "@/components/public/public.scss";
import PublicHeader, { GITHUB_URL } from "@/components/public/PublicHeader.vue";
import { checkSignedIn } from "@/components/public/signedIn";
import PublicFooter from "@/components/public/PublicFooter.vue";
import VerdictStamp from "@/components/VerdictStamp.vue";

// A slice of c2-beacon.pcap: the C2 address and a telnet login light up.
const HEX_DUMP = [
  ["00000000", "d4 c3 b2 a1 02 00 04 00  00 00 00 00 00 00 00 00", "................"],
  ["00000010", "ff ff 00 00 01 00 00 00  5b 1a 4e 67 2c 8f 0a 00", "........[.Ng,..."],
  ["00000020", "4a 00 00 00 4a 00 00 00  00 0c 29 3e 1a 2b 00 50", "J...J.....)&gt;.+.P"],
  ["00000030", "56 c0 00 08 08 00 45 00  00 3c 1c 46 40 00 40 06", "V.....E..&lt;.F@.@."],
  ["00000040", "b1 e6 0a 14 1e 28 <mark>cb 00  71 32</mark> c3 5a 00 50 9e 21", ".....(..<mark>q2</mark>.Z.P.!"],
  ["00000050", "a3 5c 00 00 00 00 a0 02  fa f0 2f 21 00 00 02 04", ".\\......../!...."],
  ["00000060", "50 4f 53 54 20 2f 20 48  54 54 50 2f 31 2e 31 0d", "POST / HTTP/1.1."],
  ["00000070", "0a 48 6f 73 74 3a 20 <mark>32  30 33 2e 30 2e 31 31 33</mark>", ".Host: <mark>203.0.113</mark>"],
  ["00000080", "<mark>2e 35 30</mark> 0d 0a 55 73 65  72 2d 41 67 65 6e 74 3a", "<mark>.50</mark>..User-Agent:"],
  ["00000090", "20 63 75 72 6c 2f 37 2e  38 31 0d 0a 0d 0a 75 73", " curl/7.81....us"],
  ["000000a0", "65 72 3d 72 6f 6f 74 00  74 65 6c 6e 65 74 20 6c", "er=root.telnet l"],
  ["000000b0", "6f 67 69 6e 3a 20 61 64  6d 69 6e 0d 0a 00 00 00", "ogin: admin....."],
]
  .map(([off, hex, ascii]) => `<span class="o">${off}</span>  ${hex}  <span class="a">${ascii}</span>`)
  .join("\n");

const STEP_MS = 450; // between stamps
const FIRST_MS = 1100; // let the scan line pass once first

export default {
  name: "Landing",
  components: { PublicHeader, PublicFooter, VerdictStamp },
  data: () => ({
    signedIn: false,
    githubUrl: GITHUB_URL,
    requestAccess: { name: "login", query: { register: "1" } },
    hexDump: HEX_DUMP,
    reducedMotion: false,
    done: 0,
    started: false,
    timers: [],
    observer: null,
    activeSection: "",
    workers: [
      { name: "Disk", tool: "The Sleuth Kit", does: "Partitions, filesystems, deleted files", icon: "mdi-harddisk" },
      { name: "Memory", tool: "Volatility 3", does: "Process tree, command lines, injected code", icon: "mdi-memory" },
      { name: "Network", tool: "TShark", does: "Threat assessment, DNS, cleartext passes", icon: "mdi-lan" },
      { name: "IDS", tool: "Suricata", does: "Alerts with the ET Open rules", icon: "mdi-shield-alert-outline" },
      { name: "Malware", tool: "YARA + pefile", does: "Built-in or your own rules", icon: "mdi-bug-outline" },
      { name: "Antivirus", tool: "ClamAV", does: "Signature scan of any file or image", icon: "mdi-virus-outline" },
      { name: "Logs", tool: "auth · syslog · EVTX · web", does: "Brute force, new accounts, log clearing", icon: "mdi-text-box-outline" },
      { name: "Email", tool: ".eml · .msg", does: "Sender authentication, links, attachments", icon: "mdi-email-outline" },
      { name: "Documents", tool: "oletools", does: "Macros, DDE, PDF actions", icon: "mdi-file-document-outline" },
      { name: "IOC extractor", tool: "IPs · domains · hashes", does: "Indicators from any file", icon: "mdi-target" },
      { name: "Metadata", tool: "ExifTool", does: "Authors, software, embedded details", icon: "mdi-tag-outline" },
    ],
    steps: [
      { title: "Upload evidence", text: "Drop files into a case folder. Each one is hashed (MD5, SHA1, SHA256) on arrival." },
      { title: "Build a workflow", text: "Start from one of seven templates or wire your own on the canvas editor." },
      { title: "Read the verdicts", text: "Every task gets a stamp: Complete, Flagged, No output or Failed. Findings are ranked from CRITICAL down to INFO." },
      { title: "Export the PDF", text: "One report per workflow: the verdict, every finding and the evidence hashes." },
    ],
    tasks: [
      { t: "0:01", worker: "network", name: "Full assessment", flagged: false },
      { t: "0:01", worker: "network", name: "DNS", flagged: false },
      { t: "0:02", worker: "network", name: "Cleartext protocols", flagged: true },
      { t: "0:04", worker: "suricata", name: "IDS alerts", flagged: true },
      { t: "0:05", worker: "ioc", name: "IOCs", flagged: false },
      { t: "0:05", worker: "metadata", name: "Capture metadata", flagged: false },
    ],
    templates: [
      { name: "Disk image triage", text: "Partitions, deleted files and unallocated space, plus YARA, ClamAV and IOC scans.", tools: "Sleuth Kit · YARA · ClamAV · IOCs · ExifTool" },
      { name: "Memory triage", text: "Process tree, command lines, injected code and network connections.", tools: "Volatility 3 · YARA · IOCs · ExifTool" },
      { name: "Network triage", text: "Threat assessment with DNS and cleartext passes and IDS alerts.", tools: "TShark ×3 · Suricata · IOCs · ExifTool" },
      { name: "Phishing email", text: "Sender authentication, spoofing and links; attachments scanned next.", tools: "Email → YARA · ClamAV · oletools" },
      { name: "Suspicious document", text: "Macros, DDE and PDF actions in Office files and PDFs.", tools: "oletools · YARA · ClamAV · IOCs" },
      { name: "Log review", text: "auth, syslog, EVTX and web logs: brute force, privilege use, log clearing.", tools: "Log rules · IOCs · ExifTool" },
      { name: "Disk deep dive", text: "Extract artefacts, run every analyser and build a super-timeline.", tools: "Sleuth Kit · Hayabusa · capa · Plaso" },
    ],
    custody: [
      ["Analysis", "Local containers, one per worker"],
      ["Assistant", "Qwen2.5 3B via Ollama, offline"],
      ["Access", "Admin-approved accounts, five roles"],
      ["Audit log", "Sign-ins, changes and every download"],
      ["Case records", "Timeline, chain-of-custody check, export ZIP"],
    ],
    assistantFacts: [
      ["Greetings & FAQ", "Answered without a model"],
      ["Summaries", "Grounded in task reports, with links"],
      ["Model", "Qwen2.5 3B, runs offline"],
    ],
  }),
  computed: {
    scanning() {
      return this.done < this.tasks.length;
    },
    flaggedLanded() {
      return this.tasks.some((task, i) => task.flagged && i < this.done);
    },
    // 0 upload, 1 workflow running, 2 verdicts landing, 3 PDF ready.
    activeStep() {
      if (this.done === this.tasks.length) return 3;
      return this.done > 0 ? 2 : 1;
    },
  },
  watch: {
    "$route.hash"(hash) {
      this.scrollTo(hash);
    },
  },
  mounted() {
    checkSignedIn().then((yes) => (this.signedIn = yes));
    document.title = "TetraTrace · Every artefact. One case file.";
    this.reducedMotion = !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (this.reducedMotion) {
      // Stamps are simply there; no scan line.
      this.done = this.tasks.length;
    } else if (typeof IntersectionObserver === "function" && this.$refs.console) {
      this.observer = new IntersectionObserver(
        (entries) => {
          if (entries.some((entry) => entry.isIntersecting)) this.startConsole();
        },
        { threshold: 0.35 }
      );
      this.observer.observe(this.$refs.console);
    } else {
      this.startConsole();
    }
    if (this.$route.hash) this.$nextTick(() => this.scrollTo(this.$route.hash, true));
  },
  beforeUnmount() {
    this.observer?.disconnect();
    this.clearTimers();
  },
  methods: {
    startConsole() {
      if (this.started) return;
      this.started = true;
      this.observer?.disconnect();
      this.runStamps();
    },
    runStamps() {
      this.clearTimers();
      this.done = 0;
      this.tasks.forEach((_, i) => {
        this.timers.push(setTimeout(() => (this.done = i + 1), FIRST_MS + i * STEP_MS));
      });
    },
    replay() {
      this.runStamps();
    },
    clearTimers() {
      this.timers.forEach(clearTimeout);
      this.timers = [];
    },
    scrollTo(hash, instant = false) {
      this.activeSection = (hash || "").replace("#", "");
      const target = hash && document.getElementById(hash.slice(1));
      if (!target) return;
      target.scrollIntoView({ behavior: instant || this.reducedMotion ? "auto" : "smooth", block: "start" });
    },
  },
};
</script>

<style scoped>
.tt-landing {
  --shadow: #111315;
  --paper: #ffffff;
  --tint: #f5f5f3;
}
.v-theme--dark .tt-landing {
  --shadow: #000000;
  --paper: #1a1b1d;
  --tint: #161719;
}

.only-m {
  display: none;
}
.big {
  font-size: 16px;
  padding: 0 24px;
}
section[id] {
  scroll-margin-top: 72px;
}

/* ---------- Hero ---------- */
.hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.05fr);
  gap: 72px;
  padding: 72px var(--pad) 120px;
  align-items: center;
}
h1 {
  font-size: clamp(46px, 6.4vw, 92px);
  line-height: 0.96;
  font-weight: 800;
  letter-spacing: -0.035em;
  margin-top: 26px;
}
.hl {
  background: linear-gradient(transparent 60%, var(--ev) 60%, var(--ev) 92%, transparent 92%);
}
.v-theme--dark .hl {
  background: none;
  color: var(--ev);
}
.lede {
  font-size: 20px;
  line-height: 1.5;
  color: var(--muted);
  max-width: 50ch;
  margin-top: 26px;
}
.cta {
  display: flex;
  gap: 10px;
  margin-top: 34px;
  flex-wrap: wrap;
}
.facts {
  display: flex;
  flex-wrap: wrap;
  margin-top: 44px;
  border-top: 1px solid var(--ink);
  padding-top: 14px;
  font: 500 13px var(--tt-font-mono);
  row-gap: 6px;
}
.facts span {
  padding-right: 18px;
  margin-right: 18px;
  border-right: 1px solid var(--line);
}
.facts span:last-child {
  border: 0;
}
.facts b {
  font-weight: 600;
}

.board {
  position: relative;
  padding: 28px 0 40px 28px;
}
.string {
  position: absolute;
  z-index: 2;
  top: 30px;
  left: -70px;
  width: 120px;
  height: 60px;
  color: var(--ink);
}
.etag {
  position: absolute;
  z-index: 3;
  top: -6px;
  left: -14px;
  width: 232px;
  padding: 18px 18px 16px 40px;
  background: var(--ev);
  color: var(--onev);
  transform: rotate(-7deg);
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.18);
  clip-path: polygon(22px 0, 100% 0, 100% 100%, 22px 100%, 0 50%);
}
.etag::before {
  content: "";
  position: absolute;
  left: 16px;
  top: 50%;
  width: 12px;
  height: 12px;
  margin-top: -6px;
  border-radius: 50%;
  background: var(--bg);
  box-shadow: inset 0 0 0 2px rgba(17, 19, 21, 0.5);
}
.etag b {
  display: block;
  font: 700 13px var(--tt-font-mono);
  letter-spacing: 0.14em;
}
.etag span {
  display: block;
  font: 500 13px var(--tt-font-mono);
  margin-top: 6px;
}
.etag small {
  display: block;
  font: 11.5px var(--tt-font-mono);
  opacity: 0.75;
  margin-top: 2px;
}
.shot {
  border: 1px solid var(--graphite);
  background: #121314;
  overflow: hidden;
  position: relative;
  height: 470px;
  box-shadow: 16px 16px 0 var(--shadow);
}
.v-theme--dark .shot {
  border-color: #3a3b3f;
}
.shot-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 30px;
  padding: 0 12px;
  background: #0c0d0e;
  border-bottom: 1px solid #2a2b2e;
  font: 500 11.5px var(--tt-font-mono);
  color: #8a8a86;
}
.shot-bar i {
  width: 9px;
  height: 9px;
  border: 1.5px solid #444;
  display: inline-block;
}
.shot-bar span {
  margin-left: auto;
}
.shot img {
  display: block;
  width: 150%;
  max-width: none;
  height: auto;
}
.bigstamp {
  position: absolute;
  z-index: 4;
  right: 28px;
  top: 250px;
  font: 700 34px/1 var(--tt-font-mono);
  letter-spacing: 0.14em;
  color: #c8102e;
  border: 5px solid #c8102e;
  padding: 10px 18px;
  transform: rotate(-9deg);
  background: rgba(255, 255, 255, 0.88);
  animation: big-land 0.6s 0.5s cubic-bezier(0.2, 0.9, 0.3, 1.25) both;
}
@keyframes big-land {
  from {
    transform: scale(2.2) rotate(-20deg);
    opacity: 0;
  }
  70% {
    transform: scale(0.95) rotate(-8deg);
    opacity: 1;
  }
  to {
    transform: scale(1) rotate(-9deg);
  }
}
.sheet {
  position: absolute;
  z-index: 3;
  left: -10px;
  bottom: -4px;
  width: 372px;
  background: var(--paper);
  color: var(--ink);
  border: 1px solid var(--ink);
  padding: 14px 16px;
  box-shadow: 0 14px 30px rgba(0, 0, 0, 0.16);
}
.sheet .sheet-h {
  font: 600 11px var(--tt-font-mono);
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--muted);
  display: flex;
  justify-content: space-between;
}
.sheet ol {
  list-style: none;
  margin: 8px 0 0;
  padding: 0;
}
.sheet li {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 7px 0;
  border-top: 1px solid var(--line);
  font-size: 14px;
}

/* ---------- Sections ---------- */
.sec {
  padding: 112px var(--pad);
  border-top: 1px solid var(--line);
}
.sh {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  gap: 64px;
  align-items: end;
  margin-bottom: 48px;
}
h2 {
  font-size: clamp(36px, 3.9vw, 56px);
  line-height: 1.02;
  font-weight: 800;
  letter-spacing: -0.03em;
  margin-top: 18px;
}
.sh p,
.sub {
  font-size: 18px;
  color: var(--muted);
  max-width: 52ch;
}
.sub {
  margin-top: 18px;
  max-width: 50ch;
}

/* Workers */
.wk {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  border-top: 2px solid var(--ink);
  border-left: 1px solid var(--line);
}
.wk > li {
  border-right: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
  padding: 20px 22px 22px;
  min-height: 168px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  transition: background 0.2s;
}
.wk > li:hover {
  background: var(--hover);
}
.wk .no {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font: 500 12px var(--tt-font-mono);
  color: var(--muted);
  letter-spacing: 0.08em;
  margin-bottom: 14px;
}
.wk .no .v-icon {
  color: var(--ink);
}
.wk b {
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.01em;
}
.wk code {
  font-size: 13.5px;
}
.wk small {
  font-size: 14px;
  color: var(--muted);
  margin-top: auto;
  padding-top: 10px;
}
.wk .up {
  border: 1.5px dashed var(--muted);
  background: repeating-linear-gradient(-45deg, transparent 0 10px, var(--hover) 10px 20px);
}

/* How it works (dark band in both themes) */
.dark {
  --line: #333438;
  --muted: #a3a3a0;
  --ink: #ededeb;
  --hover: #1a1b1d;
  --ok: #5bd08a;
  --err: #ff4d5e;
  --warn: #ffb020;
  --info: #9fb3c8;
  background: #111315;
  color: #ededeb;
  border-top: 0;
}
.v-theme--dark .dark {
  background: #0b0c0d;
  border-top: 1px solid #333438;
  border-bottom: 1px solid #333438;
}
/* Stamps on the dark band use the dark-theme colours. */
.dark :deep(.verdict-stamp.verdict-success) {
  --stamp: 91, 208, 138;
}
.dark :deep(.verdict-stamp.verdict-error) {
  --stamp: 255, 77, 94;
}
.proc {
  display: grid;
  grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
  gap: 56px;
  align-items: start;
}
.steps {
  list-style: none;
  margin: 0;
  padding: 0;
  border-top: 1px solid var(--line);
}
.steps li {
  display: grid;
  grid-template-columns: 52px 1fr;
  gap: 12px;
  padding: 22px 0 22px 16px;
  border-bottom: 1px solid var(--line);
  box-shadow: inset 3px 0 0 transparent;
  transition: box-shadow 0.3s, background 0.3s;
}
.steps .n {
  font: 600 15px var(--tt-font-mono);
  color: var(--muted);
  padding-top: 4px;
}
.steps li.done .n,
.steps li.on .n {
  color: var(--ev);
}
.steps li.on {
  box-shadow: inset 3px 0 0 var(--ev);
  background: #17181a;
}
.steps h3 {
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.01em;
  margin-bottom: 6px;
}
.steps p {
  color: var(--muted);
  font-size: 15.5px;
  max-width: 44ch;
}

/* The live console (from the "Forensic lab" option). */
.con {
  border: 1px solid #3a3b3f;
  background: #0a0a0b;
  box-shadow: 0 30px 80px rgba(0, 0, 0, 0.5);
  color: #cfcfcb;
  min-width: 0;
}
.con-h {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 40px;
  padding: 0 14px;
  border-bottom: 1px solid #2a2b2e;
  font: 500 12.5px var(--tt-font-mono);
  color: var(--muted);
  white-space: nowrap;
  overflow: hidden;
}
.con-h b {
  color: var(--ink);
  font-weight: 500;
}
.con-h .sp {
  flex: 1;
}
.rec {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--err);
}
.rec::before {
  content: "";
  width: 8px;
  height: 8px;
  background: currentColor;
  animation: blink 1.2s steps(2) infinite;
}
.rec.idle {
  color: var(--ok);
}
.rec.idle::before {
  animation: none;
}
@keyframes blink {
  50% {
    opacity: 0;
  }
}
.con-hash {
  padding: 8px 16px;
  border-bottom: 1px solid #2a2b2e;
  font: 12px var(--tt-font-mono);
  color: #a3a3a0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.con-hash span {
  color: #9a9b97;
}
.hex {
  position: relative;
  height: 236px;
  overflow: hidden;
  padding: 12px 16px;
  font: 12.5px/1.6 var(--tt-font-mono);
  font-variant-ligatures: none;
  color: #a3a4a0;
  white-space: pre;
  border-bottom: 1px solid #2a2b2e;
}
.hex :deep(.o) {
  color: #8d8e8a;
}
.hex :deep(.a) {
  color: #a3a3a0;
}
.hex :deep(mark) {
  padding: 0;
  border-radius: 0;
}
.scan {
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  height: 46px;
  background: linear-gradient(180deg, transparent, rgba(255, 212, 0, 0.1) 70%, rgba(255, 212, 0, 0.5) 98%, #ffd400);
  border-bottom: 1px solid #ffd400;
  animation: scan 2.6s cubic-bezier(0.45, 0, 0.55, 1) infinite;
  pointer-events: none;
}
@keyframes scan {
  from {
    transform: translateY(-46px);
  }
  to {
    transform: translateY(236px);
  }
}
.tasks {
  list-style: none;
  margin: 0;
  padding: 8px 0;
  font: 13px var(--tt-font-mono);
}
.tasks li {
  display: grid;
  grid-template-columns: 44px 82px minmax(0, 1fr) 110px;
  gap: 12px;
  align-items: center;
  min-height: 34px;
  padding: 3px 16px;
}
.tasks .t {
  color: #9a9b97;
}
.tasks .w {
  color: var(--info);
}
.tasks .d {
  overflow: hidden;
  white-space: nowrap;
}
.tasks .d::after {
  content: " ........................................................................";
  color: #3c3d40;
}
.tasks .v {
  justify-self: end;
}
.tasks :deep(.verdict-stamp) {
  font-size: 10.5px;
  margin-inline-start: 0;
}
.running {
  font-size: 11px;
  color: #9a9b97;
}
.running::after {
  content: "…";
}
.con-f {
  display: flex;
  align-items: center;
  gap: 14px;
  min-height: 42px;
  padding: 6px 16px;
  border-top: 1px solid #2a2b2e;
  font: 12.5px var(--tt-font-mono);
  color: var(--muted);
  white-space: nowrap;
}
.con-f .bar {
  flex: 1;
  height: 4px;
  background: #2a2b2e;
  position: relative;
  min-width: 40px;
}
.con-f .bar i {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  background: var(--ok);
  transition: width 0.3s var(--ease);
}
.con-f .prio {
  color: var(--err);
}
.replay {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border: 1px solid #333438;
  background: none;
  color: var(--muted);
  cursor: pointer;
}
.replay:hover {
  color: var(--ink);
}

/* Templates */
.tpl {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 12px;
}
.tc {
  position: relative;
  padding-top: 22px;
}
.tc::before {
  content: attr(data-n);
  position: absolute;
  top: 0;
  left: 0;
  height: 24px;
  padding: 4px 18px 0 10px;
  background: var(--sl);
  font: 600 11px var(--tt-font-mono);
  clip-path: polygon(0 0, calc(100% - 10px) 0, 100% 100%, 0 100%);
}
.tc > div {
  background: var(--sl);
  padding: 16px 14px 18px;
  height: 236px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.tc b {
  font-size: 17px;
  line-height: 1.2;
  font-weight: 700;
}
.tc p {
  font-size: 13px;
  color: var(--muted);
  line-height: 1.45;
}
.tc code {
  margin-top: auto;
  font-size: 11.5px;
  line-height: 1.6;
  border-top: 1px solid var(--line);
  padding-top: 8px;
}
.tc:hover > div,
.tc:hover::before {
  background: var(--ev);
  color: var(--onev);
}
.tc:hover p {
  color: var(--onev);
}
.tc:hover code {
  border-color: rgba(17, 19, 21, 0.3);
}

/* Privacy */
.priv,
.asst {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr);
  gap: 72px;
  align-items: center;
}
.ck {
  list-style: none;
  padding: 0;
  margin: 30px 0 0;
  border-top: 1px solid var(--ink);
}
.ck li {
  display: grid;
  grid-template-columns: 28px 150px 1fr;
  gap: 10px;
  padding: 13px 0;
  border-bottom: 1px solid var(--line);
  font-size: 15.5px;
  align-items: baseline;
}
.ck li .v-icon {
  color: var(--ok);
  align-self: center;
}
.ck b {
  font-weight: 600;
}
.fine {
  font-size: 13.5px;
  color: var(--muted);
  margin-top: 16px;
  max-width: 60ch;
}
.room {
  position: relative;
  border: 2px dashed var(--ink);
  padding: 46px 30px 30px;
  background: var(--tint);
  margin-top: 40px;
}
.room > .lab {
  position: absolute;
  top: -13px;
  left: 20px;
  background: var(--graphite);
  color: var(--ev);
  font: 600 12px var(--tt-font-mono);
  letter-spacing: 0.12em;
  padding: 4px 10px;
}
.v-theme--dark .room > .lab {
  background: var(--ev);
  color: var(--onev);
}
.nocloud {
  position: absolute;
  right: -1px;
  top: -40px;
  display: flex;
  align-items: center;
  gap: 8px;
  font: 500 12px var(--tt-font-mono);
  color: var(--err);
}
.nocloud s {
  color: var(--muted);
}
.rg {
  display: grid;
  grid-template-columns: 1fr 1.2fr;
  gap: 20px;
}
.rg .col {
  display: grid;
  gap: 12px;
  align-content: start;
}
.rb {
  border: 1px solid var(--ink);
  background: var(--paper);
  padding: 12px 14px;
  font-size: 14px;
}
.rb small {
  display: block;
  font: 11.5px var(--tt-font-mono);
  color: var(--muted);
  margin-top: 2px;
}
.rb.y {
  background: var(--ev);
  border-color: var(--ev);
  color: var(--onev);
}
.rb.y small {
  color: var(--onev);
}
.minis {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 6px;
  margin-top: 10px;
}
.minis span {
  height: 30px;
  border: 1px solid var(--line);
  display: grid;
  place-items: center;
}

/* Assistant */
.tint {
  background: var(--tint);
}
.asst {
  grid-template-columns: minmax(0, 1fr) minmax(0, 460px);
  gap: 80px;
}
.chat {
  display: flex;
  flex-direction: column;
  background: var(--surface);
  border: 1px solid var(--ink);
  font-size: 14px;
  line-height: 1.5;
  box-shadow: 16px 16px 0 var(--ev);
}
.chat-h {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 12px 12px 16px;
  border-bottom: 1px solid var(--line);
  background: var(--sl);
}
.chat-h .t {
  font-weight: 600;
  font-size: 15px;
}
.chat-h .sp {
  flex: 1;
}
.badge-off {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font: 500 11px/1 var(--tt-font-mono);
  color: var(--muted);
  padding: 4px 7px;
  border: 1px solid var(--line);
  background: var(--bg);
  white-space: nowrap;
}
.badge-off::before {
  content: "";
  width: 7px;
  height: 7px;
  background: var(--ok);
}
.chat-b {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.msg-u {
  align-self: flex-end;
  max-width: 80%;
  background: var(--sl);
  padding: 8px 12px;
  border: 1px solid var(--line);
}
.msg-a {
  padding-left: 12px;
  border-left: 2px solid var(--ev);
}
.caveat {
  display: flex;
  gap: 8px;
  align-items: center;
  font: 500 11px/1.3 var(--tt-font-mono);
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--warn);
  margin-bottom: 6px;
}
.ghead {
  font: 600 11px var(--tt-font-mono);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--muted);
  margin-top: 12px;
  display: flex;
  justify-content: space-between;
  gap: 8px;
}
.finds {
  list-style: none;
  margin: 10px 0 0;
  padding: 0;
  border-top: 1px solid var(--line);
}
.finds li {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 4px 10px;
  padding: 9px 0;
  border-bottom: 1px solid var(--line);
  align-items: start;
}
.finds .tt-sev {
  min-width: 72px;
}
.finds .src {
  grid-column: 2;
  font: 12px var(--tt-font-mono);
  color: var(--muted);
  text-decoration: underline;
  text-underline-offset: 2px;
  overflow-wrap: anywhere;
}
.chat-in {
  display: flex;
  gap: 8px;
  padding: 12px;
  border-top: 1px solid var(--line);
}
.chat-in .fld {
  flex: 1;
  min-height: 44px;
  border: 1px solid var(--muted);
  padding: 11px 12px;
  color: var(--muted);
  background: var(--bg);
}
.chat-in .send {
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  background: var(--ev);
  color: var(--onev);
}

/* Call to action (yellow in both themes) */
.cta-band {
  background: var(--ev);
  color: #111315;
  padding: 96px var(--pad);
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 40px;
  align-items: end;
}
.cta-band h2 {
  font-size: clamp(52px, 5.8vw, 84px);
  margin: 0;
}
.cta-band p {
  font-size: 19px;
  margin-top: 14px;
  max-width: 52ch;
}
.cta-band code {
  display: inline-block;
  margin-top: 22px;
  font-size: 14px;
  background: #111315;
  color: #ffd400;
  padding: 10px 14px;
  overflow-wrap: anywhere;
}
.cta-acts {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}
.btn-ink {
  background: #111315 !important;
  color: #ffd400 !important;
}

/* ---------- Responsive ---------- */
@media (max-width: 1280px) {
  .tpl {
    display: flex;
    overflow-x: auto;
    scroll-snap-type: x mandatory;
    padding-bottom: 12px;
  }
  .tc {
    flex: 0 0 220px;
    scroll-snap-align: start;
  }
}
@media (max-width: 1100px) {
  .hero,
  .priv,
  .asst,
  .proc {
    grid-template-columns: minmax(0, 1fr);
  }
  .hero {
    gap: 56px;
    padding-bottom: 88px;
  }
  .board {
    max-width: 680px;
    margin-left: 14px;
  }
  .wk {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .asst .chat {
    max-width: 520px;
  }
  /* Console first: it is the picture, the steps explain it. */
  .con {
    order: -1;
  }
}
@media (max-width: 900px) {
  .sh {
    grid-template-columns: minmax(0, 1fr);
    gap: 18px;
  }
  .wk {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .cta-band {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 700px) {
  .only-d {
    display: none;
  }
  .only-m {
    display: block;
  }
  .hero {
    display: block;
    padding: 28px 20px 40px;
  }
  h1 {
    font-size: 46px;
    line-height: 0.98;
    margin-top: 18px;
  }
  .lede {
    font-size: 16.5px;
    margin-top: 16px;
  }
  .board {
    margin: 40px 10px 0 10px;
    padding: 0;
  }
  .shot {
    height: 230px;
    box-shadow: 10px 10px 0 var(--shadow);
  }
  .shot-bar {
    display: none;
  }
  .shot img {
    width: 190%;
  }
  .string,
  .sheet,
  .etag span,
  .etag small {
    display: none;
  }
  .etag {
    top: -22px;
    left: -14px;
    width: auto;
    padding: 10px 12px 10px 28px;
    clip-path: polygon(14px 0, 100% 0, 100% 100%, 14px 100%, 0 50%);
  }
  .etag::before {
    left: 9px;
    width: 8px;
    height: 8px;
    margin-top: -4px;
  }
  .etag b {
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.12em;
  }
  .bigstamp {
    top: auto;
    right: 10px;
    bottom: 22px;
    font-size: 20px;
    letter-spacing: 0.12em;
    border-width: 3px;
    padding: 6px 10px;
  }
  .mcta {
    display: grid;
    gap: 10px;
    margin-top: 40px;
  }
  .mcta .v-btn {
    font-size: 16px;
  }
  .mfacts {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 22px;
    font: 12.5px var(--tt-font-mono);
    color: var(--muted);
  }
  .sec {
    padding: 72px 20px;
  }
  h2 {
    font-size: 36px;
  }
  .sh p,
  .sub {
    font-size: 16px;
  }
  .wk > li {
    padding: 16px 14px;
    min-height: 150px;
  }
  .wk b {
    font-size: 18px;
  }
  .wk code {
    font-size: 12px;
  }
  .wk small {
    font-size: 13px;
  }
  .steps li {
    grid-template-columns: 40px 1fr;
    padding-left: 12px;
  }
  .steps h3 {
    font-size: 19px;
  }
  .con-h .lbl,
  .con-h .dot-sep {
    display: none;
  }
  .chat {
    box-shadow: 8px 8px 0 var(--ev);
  }
  .chat-h .t {
    white-space: nowrap;
  }
  .con-hash {
    font-size: 11px;
  }
  .hex {
    height: 145px;
    font-size: 10.5px;
    padding: 10px 12px;
  }
  .tasks li {
    grid-template-columns: 70px minmax(0, 1fr) auto;
    font-size: 11.5px;
    padding: 3px 12px;
    gap: 8px;
  }
  .tasks .t {
    display: none;
  }
  .con-f {
    gap: 10px;
    font-size: 11.5px;
    padding: 6px 12px;
  }
  .ck li {
    grid-template-columns: 26px 104px 1fr;
    font-size: 14.5px;
  }
  .room {
    padding: 40px 16px 18px;
  }
  .rg {
    grid-template-columns: minmax(0, 1fr);
  }
  .cta-band {
    padding: 64px 20px;
  }
  .cta-acts .v-btn {
    flex: 1 1 100%;
  }
}
</style>
