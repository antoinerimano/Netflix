// src/utils/trial.js
// "Try without an account" (ROADMAP 9.13): what the visitor picked, kept in this browser only.
//   trial        { ids: [title ids], preset: "anime" | null, at }: the picks behind /try/home. They
//                become the first profile's likes after sign-up (CreateProfile), then are forgotten
//   trialTarget  { path, at }: the player page they wanted when the account was asked for
const TRIAL_KEY = 'trial';
const TARGET_KEY = 'trialTarget';
const TRIAL_MS = 7 * 24 * 3600 * 1000;
const TARGET_MS = 3600 * 1000; // an older "I wanted to watch this" is out of date

function read(key, maxAge) {
  try {
    const v = JSON.parse(localStorage.getItem(key) || 'null');
    return v && Date.now() - v.at < maxAge ? v : null;
  } catch {
    return null;
  }
}
const write = (key, value) => localStorage.setItem(key, JSON.stringify({ ...value, at: Date.now() }));

/** { ids, preset } or null */
export function readTrial() {
  const v = read(TRIAL_KEY, TRIAL_MS);
  if (!v) return null;
  const ids = Array.isArray(v.ids) ? v.ids.filter(Number.isInteger) : [];
  const preset = typeof v.preset === 'string' ? v.preset : null;
  return ids.length || preset ? { ids, preset } : null;
}
export const saveTrial = ({ ids = [], preset = null }) => write(TRIAL_KEY, { ids, preset });

export const saveTrialTarget = (path) => write(TARGET_KEY, { path });
export const clearTrialTarget = () => localStorage.removeItem(TARGET_KEY);

/** Where to go once the first profile is ready: the player page asked for, else home. Read once. */
export function takeTrialTarget() {
  const path = read(TARGET_KEY, TARGET_MS)?.path;
  clearTrialTarget();
  return typeof path === 'string' && /^\/watch\/\d+(\?|$)/.test(path) ? path : '/';
}

/** Signed in to an account that has its own profiles: the trial must not touch them. */
export function clearTrial() {
  localStorage.removeItem(TRIAL_KEY);
  clearTrialTarget();
}
