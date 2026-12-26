<!-- TetraTrace — b1tw1z:3 -->
<!-- The end-to-end recipes: setup, then numbered steps that build on each other, plus a one-file download. -->
<template>
  <div class="tt-recipes">
    <div class="setup">
      <div class="txt">
        <div>
          <h3>Before you start</h3>
          <p>
            Run the recipes in order, in one shell: each one sets a variable the next one uses (<code>CASE</code>,
            <code>FILE_ID</code>, <code>WF</code>). They need bash, curl and jq.
          </p>
        </div>
        <v-btn variant="outlined" class="tt-outline" prepend-icon="mdi-download" @click="download"
          >Download as one script</v-btn
        >
      </div>
      <CodeBlock :code="setup" label="setup" :secret="!!apiKey" />
    </div>

    <ol class="list">
      <li v-for="(recipe, i) in recipes" :id="`recipe-${recipe.id}`" :key="recipe.id" class="recipe">
        <div class="txt">
          <h3><span class="num">R{{ i + 1 }}</span>{{ recipe.title }}</h3>
          <p>{{ recipe.intro }}</p>
        </div>
        <CodeBlock :code="recipe.code" label="bash" />
      </li>
    </ol>
  </div>
</template>

<script>
import settings from "@/settings";
import CodeBlock from "./CodeBlock.vue";
import { RECIPES, recipeScript, recipeSetup } from "./recipes";

export default {
  name: "RecipeList",
  components: { CodeBlock },
  props: {
    // A key created on this page; filled into the setup.
    apiKey: { type: String, default: "" },
  },
  data: () => ({ recipes: RECIPES }),
  computed: {
    setup() {
      return recipeSetup({ url: settings.apiServerUrl, key: this.apiKey });
    },
  },
  methods: {
    download() {
      const script = recipeScript({ url: settings.apiServerUrl, key: this.apiKey });
      const url = URL.createObjectURL(new Blob([script + "\n"], { type: "text/x-shellscript" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = "tetratrace-recipes.sh";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
  },
};
</script>

<style scoped>
.setup,
.recipe {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
}
.txt {
  max-width: 78ch;
}
.setup .txt {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  max-width: none;
  flex-wrap: wrap;
}
.setup .txt p {
  max-width: 70ch;
}
.setup {
  padding-bottom: 28px;
  border-bottom: 2px solid var(--ink);
}
.list {
  list-style: none;
  padding: 0;
  margin: 0;
}
.recipe {
  padding: 26px 0;
  border-bottom: 1px solid var(--line);
  scroll-margin-top: 96px;
}
.num {
  font: 700 12px var(--tt-font-mono);
  background: var(--graphite);
  color: var(--ev);
  padding: 3px 7px;
}
.v-theme--dark .num {
  background: var(--ev);
  color: var(--onev);
}
h3 {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 19px;
  margin: 0 0 6px;
}
.setup h3 {
  margin-top: 0;
}
p {
  font-size: 14.5px;
  color: var(--muted);
  line-height: 1.6;
}
code {
  background: var(--sl);
  padding: 1px 5px;
  font-size: 12.5px;
}
</style>
