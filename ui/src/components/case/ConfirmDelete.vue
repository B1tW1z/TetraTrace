<!-- TetraTrace — b1tw1z:3 -->
<!-- Delete confirmation in the app's own style (it was the browser's confirm() box),
     naming what goes. Open it with open(item, kind); emits "confirm" with the item. -->
<template>
  <v-dialog v-model="show" width="460">
    <v-card>
      <v-card-title class="pt-4">Delete {{ kind }}?</v-card-title>
      <v-card-text>
        <strong class="name">{{ item && item.display_name }}</strong>
        <span v-if="kind === 'case'"> and every file, workflow and result in it will be deleted.</span>
        <span v-else-if="kind === 'folder'"> and everything in it will be deleted.</span>
        <span v-else> will be deleted from this case.</span>
        The chain of custody keeps a record of the deletion.
      </v-card-text>
      <v-card-actions>
        <v-spacer></v-spacer>
        <v-btn variant="text" class="text-none" @click="show = false">Cancel</v-btn>
        <v-btn variant="flat" color="error" class="text-none" :loading="busy" @click="confirm">Delete {{ kind }}</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script>
export default {
  name: "ConfirmDelete",
  emits: ["confirm"],
  data: () => ({ show: false, item: null, kind: "file", busy: false }),
  methods: {
    open(item, kind = "file") {
      this.item = item;
      this.kind = kind;
      this.busy = false;
      this.show = true;
    },
    close() {
      this.show = false;
      this.busy = false;
    },
    confirm() {
      this.busy = true;
      this.$emit("confirm", this.item);
    },
  },
};
</script>

<style scoped>
.name {
  word-break: break-word;
}
</style>
