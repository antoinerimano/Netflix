// src/components/trial/WatchGate.jsx
// The player page without an account (ROADMAP 9.13): the title's picture and "Create your account
// to watch". After signing up or in, the visitor comes back to this very page.
// TV remote: starts on Create my account; Back goes to the title's page.
import React, { useCallback, useEffect, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { fetchTitleById } from '../../api/titlesApi';
import { Button } from '../../design';
import { IMG, tmdbImage } from '../../utils/tmdbImage';
import { readTrial, saveTrialTarget } from '../../utils/trial';
import { setBackHandler } from '../../tv/spatialNavigation';
import './trial.css';

export default function WatchGate() {
  const { t, i18n } = useTranslation('trial');
  const { id } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const [title, setTitle] = useState(null); // the page works without it

  useEffect(() => {
    let alive = true;
    fetchTitleById(id).then((d) => alive && setTitle(d)).catch(() => {});
    return () => {
      alive = false;
    };
  }, [id, i18n.resolvedLanguage]);

  const back = useCallback(() => {
    if (title) navigate(`/${title.type === 'tv' ? 'tv' : 'movies'}/${title.id}`, { replace: true });
    else navigate(readTrial() ? '/try/home' : '/login', { replace: true });
  }, [navigate, title]);
  useEffect(() => setBackHandler(back), [back]);

  // the remote starts on Create my account, no key needed
  useEffect(() => document.querySelector('.watch-gate [data-tv-start]')?.focus({ preventScroll: true }), []);

  // both ways: the sign-in page also links to "Create an account"
  const go = (path) => () => {
    saveTrialTarget(`${location.pathname}${location.search}`);
    navigate(path, { state: { from: location } });
  };

  const art = title?.landscape_image || title?.poster;
  return (
    <main className="watch-gate">
      {art ? <img className="watch-gate__art" src={tmdbImage(art, IMG.backdropHero)} alt="" /> : null}
      <div className="watch-gate__scrim" />
      <div className="watch-gate__body">
        {title ? <p className="watch-gate__name">{title.title}</p> : null}
        <h1 className="watch-gate__title">{t('gate.title')}</h1>
        <p className="watch-gate__text">{readTrial() ? t('gate.bodyTrial') : t('gate.body')}</p>
        <div className="watch-gate__actions" data-tv-group>
          <Button variant="primary" size="lg" onClick={go('/register')} data-tv-start="" data-tv-current>{t('create')}</Button>
          <Button variant="glass" size="lg" onClick={go('/login')}>{t('auth:signIn.submit')}</Button>
          <Button variant="glass" size="lg" onClick={back}>{t('common:actions.goBack')}</Button>
        </div>
      </div>
    </main>
  );
}
