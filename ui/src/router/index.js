/*
Copyright 2024-2026 Google LLC

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    https://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.
*/

// Composables
import { createRouter, createWebHistory } from "vue-router";

// Import the default layout that wraps all other views with an AppBar etc.
import Default from "@/layouts/default/Default.vue";

// Import App views
import Login from "@/views/Login.vue";
import Home from "@/views/Home.vue";
import Folder from "@/views/Folder.vue";
import File from "@/views/File.vue";
import Metrics from "@/views/Metrics.vue";

// Import Pinia stores
import { useUserStore } from "@/stores/user";

// Public pages (no sign-in): TetraTrace — b1tw1z:3
export const PUBLIC_ROUTES = ["login", "welcome", "faq", "terms", "apiDocs", "notFound", "serverError"];

// Routes
const routes = [
  {
    path: "/login",
    name: "login",
    component: Login,
  },
  {
    path: "/welcome",
    name: "welcome",
    component: () => import("@/views/Landing.vue"),
  },
  {
    path: "/faq",
    name: "faq",
    component: () => import("@/views/Faq.vue"),
  },
  {
    path: "/terms",
    name: "terms",
    component: () => import("@/views/Terms.vue"),
  },
  {
    path: "/api",
    name: "apiDocs",
    component: () => import("@/views/ApiDocs.vue"),
  },
  {
    path: "/error",
    name: "serverError",
    component: () => import("@/views/ServerError.vue"),
    props: (route) => ({ request: route.query.request, status: route.query.status }),
  },
  {
    path: "/",
    component: Default,
    children: [
      {
        path: "",
        name: "home",
        component: Home,
      },
      {
        path: "my-folders",
        name: "myFolders",
        component: Home,
        props: true,
      },
      {
        path: "shared-with-me",
        name: "sharedWithMe",
        component: Home,
        props: true,
      },
      {
        path: "/metrics",
        name: "metrics",
        component: Metrics,
        props: true,
      },
      {
        path: "/admin",
        name: "admin",
        component: () => import("@/views/Admin.vue"),
      },

      {
        path: "/folder/:folderId",
        children: [
          {
            path: "",
            name: "folder",
            component: Folder,
            props: true,
          },
          {
            path: "file/:fileId",
            name: "file",
            component: File,
            props: true,
          },
          {
            path: "file/:fileId/details",
            name: "fileDetails",
            component: File,
            props: true,
          },
          {
            path: "file/:fileId/content",
            name: "fileContent",
            component: File,
            props: true,
          },
          {
            path: "investigation",
            name: "investigation",
            component: () => import("@/views/Investigation.vue"),
            props: true,
          },
          {
            path: "timeline",
            name: "caseTimeline",
            component: () => import("@/views/CaseTimeline.vue"),
            props: true,
          },
          {
            path: "custody",
            name: "caseCustody",
            component: () => import("@/views/CaseCustody.vue"),
            props: true,
          },
        ],
      },
    ],
  },
  {
    path: "/:pathMatch(.*)*",
    name: "notFound",
    component: () => import("@/views/NotFound.vue"),
  },
];

const router = createRouter({
  history: createWebHistory(process.env.BASE_URL),
  routes,
  // New pages open at the top; Back restores the old position; #anchors scroll to the section.
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) return savedPosition;
    if (to.hash) return { el: to.hash, behavior: "smooth" };
    if (to.path !== from.path) return { top: 0 };
    return false;
  },
});

router.beforeEach((to, _from, next) => {
  const userStore = useUserStore();
  if (PUBLIC_ROUTES.includes(to.name)) {
    next();
  } else if (userStore.user === null) {
    userStore
      .setUser()
      .then(() => {
        if (userStore.user !== null) {
          next();
        } else if (to.name === "home") {
          next({ name: "welcome" }); // visitors land on the landing page
        } else {
          next({ name: "login", query: { redirect: to.fullPath } });
        }
      })
      .catch((error) => {
        const status = error?.response?.status;
        if (status === 401 || status === 403) {
          next(to.name === "home" ? { name: "welcome" } : { name: "login", query: { redirect: to.fullPath } });
        } else {
          // Server down or failing: show the "chain broken" page instead of a blank screen.
          next({ name: "serverError", query: { status: status || "unreachable", request: to.fullPath } });
        }
      });
  } else {
    next();
  }
});

export default router;
