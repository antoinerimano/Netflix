// src/components/trial/TryHomePage.jsx
// The visitor's own home page (/try/home, ROADMAP 9.13), built from the picks of /try (backend
// reco/trial.py): the same banner and rows as the real one, "Create my account" between them. On a
// phone held upright: one title per screen, swiped like short videos (TrialFeed).
import React, { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { fetchTrialHome } from '../../api/trialApi';
import { BrandLoader, Button, EmptyState, friendlyError } from '../../design';
import { WandIcon } from '../../design/icons';
import { rowTitle } from '../../i18n/catalogText';
import { hasSession } from '../../utils/session';
import { clearTrialTarget, readTrial, saveTrial } from '../../utils/trial';
import { setBackHandler } from '../../tv/spatialNavigation';
import Hero, { heroArtwork } from '../Hero';
import Row from '../Row';
import TrialFeed from './TrialFeed';
import TrialHeader from './TrialHeader';
import '../../pages/HomePage.css';
import '../profiles/profiles.css';
import './trial.css';

const PHONE = '(max-width: 600px) and (orientation: portrait)';
const subscribePhone = (cb) => {
  const mq = window.matchMedia(PHONE);
  mq.addEventListener('change', cb);
  return () => mq.removeEventListener('change', cb);
};
const usePhone = () => useSyncExternalStore(subscribePhone, () => window.matchMedia(PHONE).matches);

export default function TryHomePage() {
  const { t, i18n } = useTranslation('trial');
  const navigate = useNavigate();
  const phone = usePhone();
  const [trial] = useState(readTrial);
  const [rows, setRows] = useState(null); // null: loading
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const signedIn = hasSession();

  useEffect(() => {
    if (!trial || signedIn) return undefined;
    let alive = true;
    setError(null);
    setRows(null);
    fetchTrialHome(trial)
      .then((data) => {
        if (!alive) return;
        // a mood's titles are what the new profile will like (CreateProfile)
        if (trial.preset) saveTrial({ preset: trial.preset, ids: data.picks });
        setRows((data.rows || []).filter((r) => r.items?.length));
      })
      .catch((e) => alive && setError(e));
    return () => {
      alive = false;
    };
  }, [trial, signedIn, i18n.resolvedLanguage, attempt]);

  const change = useCallback(() => navigate('/try'), [navigate]);
  useEffect(() => setBackHandler(change), [change]);

  const create = () => {
    clearTrialTarget(); // no title was asked for: the home page after sign-up
    navigate('/register');
  };

  const hero = useMemo(() => {
    const items = (rows || []).flatMap((r) => r.items);
    return items.find((it) => it.trailer_clip_url && it.landscape_image)
      || items.find((it) => it.landscape_image) || items.find(heroArtwork) || null;
  }, [rows]);

  if (signedIn) return <Navigate to="/" replace />;
  if (!trial) return <Navigate to="/try" replace />;

  if (error || (rows && !rows.length)) {
    return (
      <div className="profile-gate trial">
        <EmptyState
          page
          tone={error ? 'error' : 'empty'}
          title={error ? t('catalog:home.loadError') : t('profiles:taste.none')}
          actions={
            <>
              {error ? (
                <Button variant="primary" onClick={() => setAttempt((n) => n + 1)} data-tv-start="">
                  {t('common:actions.tryAgain')}
                </Button>
              ) : null}
              <Button variant="secondary" onClick={change}>{t('home.change')}</Button>
            </>
          }
        >
          {error ? friendlyError(error) : null}
        </EmptyState>
      </div>
    );
  }
  if (!rows) return <BrandLoader page />;
  if (phone) return <TrialFeed rows={rows} onCreate={create} onChange={change} />;

  return (
    <div className="homepage trial-home">
      <TrialHeader>
        <Button variant="glass" size="sm" onClick={change}>{t('home.change')}</Button>
        <Button variant="glass" size="sm" to="/login">{t('auth:signIn.submit')}</Button>
      </TrialHeader>
      <Hero hero={hero} guest />
      <aside className="taste-banner" aria-labelledby="trial-banner-title">
        <span className="taste-banner__icon" aria-hidden="true"><WandIcon /></span>
        <div className="taste-banner__text">
          <h2 id="trial-banner-title" className="taste-banner__title">{t('home.title')}</h2>
          <p className="taste-banner__body">{t('home.body')}</p>
          <div className="taste-banner__actions" data-tv-group>
            <Button variant="primary" size="sm" onClick={create} data-tv-current>{t('create')}</Button>
          </div>
        </div>
      </aside>
      {rows.map((row) => (
        <Row
          key={row.row_type}
          title={rowTitle(row)}
          analyticsTitle={row.analytics_title || row.title}
          movies={row.items}
        />
      ))}
    </div>
  );
}
