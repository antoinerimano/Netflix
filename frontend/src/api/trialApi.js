// src/api/trialApi.js - "Try without an account" (backend reco/trial.py). Nothing is saved there.
import api from './http';

// { min_picks, titles: [{id, type, title, poster, release_year}], presets: [{key, image}] }
export async function fetchTrialChoices() {
  const res = await api.get('/trial/');
  return res.data;
}

// { rows: [...] like the home page, picks: [title ids] } for a preset or the picked titles
export async function fetchTrialHome({ ids = [], preset = null }) {
  const res = await api.get('/trial/home/', { params: preset ? { preset } : { titles: ids.join(',') } });
  return res.data;
}
