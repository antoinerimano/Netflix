// src/utils/session.js
// Signing out, by the button or because the session expired (api/http.js): everything this
// browser kept about the account goes, the profile's look too (the sign-in page has the app's
// own look, and the next account must not start with the previous profile's colors).
import { DEFAULT_APPEARANCE, setAppearance } from '../design/theme';

const SESSION_KEYS = ['access', 'refresh', 'userId', 'user', 'isStaff', 'activeProfileId', 'activeProfile'];

export function clearSession() {
  SESSION_KEYS.forEach((k) => {
    try {
      localStorage.removeItem(k);
    } catch {
      /* private mode */
    }
  });
  setAppearance(DEFAULT_APPEARANCE);
}

function isJwtExpired(token) {
  try {
    const parts = String(token).split(".");
    if (parts.length !== 3) return false; // pas un JWT => on ne peut pas vérifier
    const payload = JSON.parse(atob(parts[1].replace(/-/g, "+").replace(/_/g, "/")));
    const exp = Number(payload?.exp);
    if (!Number.isFinite(exp)) return false;
    const now = Math.floor(Date.now() / 1000);
    return exp <= now;
  } catch {
    return false;
  }
}

/** Signed in? The access token lives ~3 h, the refresh token ~14 days: an expired access token is
 *  renewed by api/http.js on the first refused request, so only an expired refresh token means
 *  logged out. */
export function hasSession() {
  const token =
    localStorage.getItem("access_token") || localStorage.getItem("token") || localStorage.getItem("access");
  if (!token) return false;
  return !isJwtExpired(localStorage.getItem("refresh") || token);
}
