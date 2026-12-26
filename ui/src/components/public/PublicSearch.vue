<!-- TetraTrace — b1tw1z:3 -->
<!-- Big search box for the help pages. "/" focuses it from anywhere, Escape clears it. -->
<template>
  <label class="tt-search">
    <v-icon icon="mdi-magnify" size="22" />
    <span class="vh">{{ label }}</span>
    <input
      ref="input"
      type="search"
      :value="modelValue"
      :placeholder="placeholder"
      autocomplete="off"
      spellcheck="false"
      @input="$emit('update:modelValue', $event.target.value)"
      @keydown.esc="clear"
    />
    <button v-if="modelValue" type="button" class="clear" @click="clear">Clear</button>
    <kbd aria-hidden="true">/</kbd>
  </label>
</template>

<script>
export default {
  name: "PublicSearch",
  props: {
    modelValue: { type: String, default: "" },
    label: { type: String, default: "Search" },
    placeholder: { type: String, default: "Search" },
  },
  emits: ["update:modelValue"],
  mounted() {
    window.addEventListener("keydown", this.onKey);
  },
  beforeUnmount() {
    window.removeEventListener("keydown", this.onKey);
  },
  methods: {
    onKey(event) {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
      const tag = (event.target?.tagName || "").toLowerCase();
      if (tag === "input" || tag === "textarea" || event.target?.isContentEditable) return;
      event.preventDefault();
      this.$refs.input?.focus();
    },
    clear() {
      this.$emit("update:modelValue", "");
      this.$refs.input?.focus();
    },
  },
};
</script>

<style scoped>
.vh {
  position: absolute !important;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
</style>
