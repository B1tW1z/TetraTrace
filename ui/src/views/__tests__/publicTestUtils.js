// TetraTrace — b1tw1z:3
// Mount helper for the public pages: Vuetify plus a memory router that knows
// the public route names.
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";
import { createRouter, createMemoryHistory } from "vue-router";

const Stub = { template: "<div></div>" };

export async function mountPublic(component, { path = "/", props = {}, plugins = [] } = {}) {
  const vuetify = createVuetify({ components, directives });
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", name: "home", component: Stub },
      { path: "/welcome", name: "welcome", component: Stub },
      { path: "/login", name: "login", component: Stub },
      { path: "/faq", name: "faq", component: Stub },
      { path: "/terms", name: "terms", component: Stub },
      { path: "/api", name: "apiDocs", component: Stub },
      { path: "/error", name: "serverError", component: Stub },
      { path: "/:pathMatch(.*)*", name: "notFound", component: Stub },
    ],
  });
  router.push(path);
  await router.isReady();
  const wrapper = mount(component, { props, global: { plugins: [vuetify, router, ...plugins] } });
  await flushPromises();
  return { wrapper, router };
}
