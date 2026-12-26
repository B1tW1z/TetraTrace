// TetraTrace — b1tw1z:3
// Whether the visitor of a public page is signed in, without redirecting to the login page.
import axios from "axios";
import settings from "@/settings";

export async function checkSignedIn() {
  try {
    const url = `${settings.apiServerUrl}/api/${settings.apiServerVersion}/users/me/`;
    await axios.get(url, { withCredentials: true });
    return true;
  } catch {
    return false;
  }
}
