// src/components/trial/TryPage.jsx
// "Try without an account" (/try, ROADMAP 9.13): one mood, or 3+ titles, then /try/home.
// /try?preset=anime goes straight to that mood's page (a link for a video or a bio).
// TV remote: starts on the first mood, OK opens it, Down goes to the posters, then to Continue in
// the pinned bar; Back returns to the sign-in page.
import React, { useCallback, useEffect, useState } from 'react';
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { fetchTrialChoices } from '../../api/trialApi';
import { Button, EmptyState, Skeleton, friendlyError } from '../../design';
import { IMG, tmdbImage } from '../../utils/tmdbImage';
import { hasSession } from '../../utils/session';
import { readTrial, saveTrial } from '../../utils/trial';
import { setBackHandler } from '../../tv/spatialNavigation';
import LanguagePicker from '../LanguagePicker';
import TasteCard from '../profiles/TasteCard';
import TrialHeader from './TrialHeader';
import './trial.css';

const FIRST_SCREEN = 30; // the rest behind "Show more"
const MAX_PICKS = 20; // backend reco/trial.py
const PRESET_KEYS = ['thrills', 'anime', 'kdrama', 'scifi', 'comedy', 'action', 'romance', 'family'];

export default function TryPage() {
  const { t, i18n } = useTranslation('trial');
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const asked = params.get('preset');
  const linked = PRESET_KEYS.includes(asked) ? asked : null;
  const [data, setData] = useState(null); // null: loading
  const [error, setError] = useState(null);
  const [showAll, setShowAll] = useState(false);
  // "Change my tastes": the titles picked before (a mood's own titles weren't picked one by one)
  const [picked, setPicked] = useState(() => {
    const trial = readTrial();
    return new Set(trial && !trial.preset ? trial.ids : []);
  });
  const signedIn = hasSession();

  const load = useCallback(async () => {
    setError(null);
    setData(null);
    try {
      const d = await fetchTrialChoices();
      // picked before but not offered any more: it couldn't be unpicked, let it go
      const offered = new Set(d.titles.map((x) => x.id));
      setPicked((prev) => new Set([...prev].filter((id) => offered.has(id))));
      setData(d);
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    if (!signedIn && !linked) load();
  }, [load, signedIn, linked, i18n.resolvedLanguage]);

  // the remote starts on the first mood once they're here
  const loaded = !!data;
  useEffect(() => {
    if (loaded) document.querySelector('.trial-mood, .taste-card')?.focus({ preventScroll: true });
  }, [loaded]);

  const leave = useCallback(() => navigate('/login', { replace: true }), [navigate]);
  useEffect(() => setBackHandler(leave), [leave]);

  useEffect(() => {
    if (!linked || signedIn) return;
    saveTrial({ preset: linked }); // before the navigation: /try/home reads it
    navigate('/try/home', { replace: true });
  }, [linked, signedIn, navigate]);

  if (signedIn) return <Navigate to="/" replace />;
  if (linked) return null;

  const start = (trial) => {
    saveTrial(trial);
    navigate('/try/home');
  };
  const toggle = (id) =>
    setPicked((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else if (next.size < MAX_PICKS) next.add(id);
      return next;
    });

  const minPicks = data?.min_picks ?? 3;
  const missing = Math.max(0, minPicks - picked.size);
  const titles = data?.titles || [];
  const presets = (data?.presets || []).filter((p) => PRESET_KEYS.includes(p.key));
  const shown = showAll ? titles : titles.slice(0, FIRST_SCREEN);

  let body;
  if (error || (data && !titles.length && !presets.length)) {
    body = (
      <EmptyState
        tone={error ? 'error' : 'empty'}
        title={error ? t('profiles:taste.loadError') : t('profiles:taste.none')}
        actions={<Button variant="primary" onClick={load} data-tv-start="">{t('common:actions.tryAgain')}</Button>}
      >
        {error ? friendlyError(error) : null}
      </EmptyState>
    );
  } else if (!data) {
    body = (
      <div className="trial-moods" aria-busy="true" aria-label={t('common:loading')}>
        {PRESET_KEYS.map((k) => <Skeleton key={k} className="trial-mood__skeleton" />)}
      </div>
    );
  } else {
    body = (
      <>
        {presets.length ? (
          <section aria-labelledby="trial-moods-title">
            <h2 id="trial-moods-title" className="trial__heading">{t('moods')}</h2>
            <div className="trial-moods" data-tv-group>
              {presets.map((p, i) => (
                <button
                  key={p.key}
                  type="button"
                  className="trial-mood"
                  data-tv-start={i === 0 ? '' : undefined}
                  onClick={() => start({ preset: p.key })}
                >
                  {p.image ? <img src={tmdbImage(p.image, IMG.backdropCard)} alt="" decoding="async" /> : null}
                  <span className="trial-mood__name">{t(`presets.${p.key}`)}</span>
                </button>
              ))}
            </div>
          </section>
        ) : null}
        {titles.length ? (
          <section aria-labelledby="trial-titles-title">
            <h2 id="trial-titles-title" className="trial__heading">{t('orTitles')}</h2>
            <ul className="poster-grid taste__grid" data-tv-group>
              {shown.map((item, idx) => (
                <li key={item.id}>
                  <TasteCard item={item} picked={picked.has(item.id)} onToggle={toggle} eager={idx < 6} />
                </li>
              ))}
            </ul>
            {!showAll && titles.length > FIRST_SCREEN ? (
              <div className="taste__more trial__more">
                <Button variant="glass" onClick={() => setShowAll(true)}>{t('profiles:taste.showMore')}</Button>
              </div>
            ) : null}
          </section>
        ) : null}
      </>
    );
  }

  return (
    <div className="profile-gate trial">
      <TrialHeader>
        <LanguagePicker compact />
        <Button variant="glass" size="sm" to="/login">{t('auth:signIn.submit')}</Button>
      </TrialHeader>
      <main className="taste__main">
        <div className="profiles__intro taste__intro">
          <h1 className="profiles__title">{t('title')}</h1>
          <p className="taste__subtitle">{t('subtitle')}</p>
        </div>
        {body}
      </main>
      {titles.length ? (
        <div className="taste__bar" role="region" aria-label={t('profiles:taste.barLabel')}>
          <p className="taste__count" aria-live="polite">
            {missing ? t('profiles:taste.pickMore', { count: missing }) : t('profiles:taste.picked', { count: picked.size })}
          </p>
          <div className="taste__actions" data-tv-group>
            <Button variant="primary" onClick={() => start({ ids: [...picked] })} disabled={missing > 0} data-tv-current>
              {t('common:actions.continue')}
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
