// TetraTrace — b1tw1z:3
// Whether the visitor of a public page is signed in, without redirecting to the login page.
// The access token is short-lived: on a 401 we try the refresh cookie once, so someone who
// signed in an hour ago is not shown "Sign in" on the landing page, FAQ or 404 page.
import axios from "axios";
import settings from "@/settings";

export async function checkSignedIn() {
  const url = `${settings.apiServerUrl}/api/${settings.apiServerVersion}/users/me/`;
  try {
    await axios.get(url, { withCredentials: true });
    return true;
  } catch (error) {
    if (error?.response?.status !== 401) return false;
  }
  try {
    const refreshed = await axios.get(`${settings.apiServerUrl}/auth/refresh`, { withCredentials: true });
    if (refreshed?.data?.new_csrf_token) sessionStorage.setItem("csrfToken", refreshed.data.new_csrf_token);
    await axios.get(url, { withCredentials: true });
    return true;
  } catch {
    return false;
  }
}
