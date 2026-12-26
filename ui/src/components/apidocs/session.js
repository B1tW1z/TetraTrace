// TetraTrace — b1tw1z:3
// Sign-in check for public pages. RestApiClient sends visitors to /login when
// a refresh fails, which a public page must not do, so this uses plain axios:
// ask for the user, and if the access cookie expired, refresh it once.
import axios from "axios";
import settings from "@/settings";

const apiBase = () => `${settings.apiServerUrl}/api/${settings.apiServerVersion}`;

export async function fetchSessionUser() {
  const me = () => axios.get(`${apiBase()}/users/me/`, { withCredentials: true });
  try {
    return (await me()).data || null;
  } catch (error) {
    if (error?.response?.status !== 401) return null;
  }
  try {
    const refreshed = await axios.get(`${settings.apiServerUrl}/auth/refresh`, { withCredentials: true });
    if (refreshed?.data?.new_csrf_token) sessionStorage.setItem("csrfToken", refreshed.data.new_csrf_token);
    return (await me()).data || null;
  } catch {
    return null;
  }
}

export function openApiUrl() {
  return `${apiBase()}/openapi.json`;
}

export function apiBaseUrl() {
  return apiBase();
}

// The "exp" claim of a JWT (an API key), as a Date, or null.
export function tokenExpiry(token) {
  try {
    const part = String(token).split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = part + "=".repeat((4 - (part.length % 4)) % 4);
    const exp = JSON.parse(atob(padded)).exp;
    return typeof exp === "number" ? new Date(exp * 1000) : null;
  } catch {
    return null;
  }
}
