// src/components/trial/TrialFeed.jsx
// The trial's home page on a phone held upright: one title per screen, swiped up like short videos.
// The poster fills the screen; the trailer clip of the title on screen plays by itself, muted, in
// its own shape over the blurred poster (cropped to a tall screen it lost most of the picture).
// Only that one video is in the page. Coming back from a title's page lands on the same title.
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Button, Rating } from '../../design';
import { InfoIcon, PlayIcon, VolumeOffIcon, VolumeOnIcon, WandIcon } from '../../design/icons';
import { rowTitle, whyText } from '../../i18n/catalogText';
import { IMG, tmdbImage } from '../../utils/tmdbImage';
import { feedItems } from './feedItems';

const PLACE_KEY = 'trialFeedPlace';

const stillOnly = () =>
  window.matchMedia('(prefers-reduced-motion: reduce)').matches || navigator.connection?.saveData === true;

function FeedCard({ item, row, active, near, muted, onMute, index }) {
  const { t } = useTranslation('trial');
  const navigate = useNavigate();
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);
  const clip = /^https?:\/\//i.test(item.trailer_clip_url || '') && !failed && !stillOnly() ? item.trailer_clip_url : null;
  const video = active && clip;
  useEffect(() => {
    if (!video) setPlaying(false);
  }, [video]);
  const videoRef = useRef(null);
  useEffect(() => {
    if (videoRef.current) videoRef.current.muted = muted;
  }, [muted, video]);

  const art = item.poster || item.landscape_image;
  const open = (path) => () => {
    sessionStorage.setItem(PLACE_KEY, String(item.id));
    navigate(path);
  };
  return (
    <article className={`feed-card${playing ? ' is-playing' : ''}`} data-index={index} aria-label={item.title}>
      {art && near ? <img className="feed-card__art" src={tmdbImage(art, IMG.posterLarge)} alt="" decoding="async" /> : null}
      {video ? (
        <video
          ref={videoRef}
          className="feed-card__video"
          src={clip}
          autoPlay
          muted
          loop
          playsInline
          onPlaying={() => setPlaying(true)}
          onError={() => setFailed(true)}
        />
      ) : null}
      <div className="feed-card__scrim" />
      <div className="feed-card__body">
        <p className="feed-card__why">{whyText(item) || rowTitle(row)}</p>
        <h2 className="feed-card__title">{item.title}</h2>
        <p className="feed-card__meta">
          <span>{item.type === 'tv' ? t('common:kind.tv') : t('common:kind.movie')}</span>
          {item.release_year ? <span>{item.release_year}</span> : null}
          {Number(item.rating) > 0 ? <Rating value={item.rating} /> : null}
        </p>
        {item.description ? <p className="feed-card__text">{item.description}</p> : null}
        <div className="feed-card__actions" data-tv-group>
          <Button variant="primary" size="lg" icon={<PlayIcon />} onClick={open(`/watch/${item.id}`)} data-tv-current>
            {t('catalog:options.play')}
          </Button>
          <Button
            variant="glass"
            size="lg"
            icon={<InfoIcon />}
            label={t('catalog:options.moreInfo')}
            onClick={open(`/${item.type === 'tv' ? 'tv' : 'movies'}/${item.id}`)}
          />
          {clip ? (
            <Button
              variant="glass"
              size="lg"
              icon={muted ? <VolumeOffIcon /> : <VolumeOnIcon />}
              label={muted ? t('catalog:trailer.soundOn') : t('catalog:trailer.soundOff')}
              onClick={onMute}
            />
          ) : null}
        </div>
      </div>
    </article>
  );
}

export default function TrialFeed({ rows, onCreate, onChange }) {
  const { t } = useTranslation('trial');
  const items = useMemo(() => feedItems(rows), [rows]);
  const feedRef = useRef(null);
  const [current, setCurrent] = useState(0);
  const [muted, setMuted] = useState(true);

  // back from a title's page: on the same title
  useEffect(() => {
    const id = Number(sessionStorage.getItem(PLACE_KEY));
    const at = id ? items.findIndex((x) => x.item.id === id) : -1;
    if (at > 0) feedRef.current.children[at].scrollIntoView({ behavior: 'instant' });
  }, [items]);

  useEffect(() => {
    const feed = feedRef.current;
    const io = new IntersectionObserver(
      (entries) => entries.forEach((e) => e.isIntersecting && setCurrent(Number(e.target.dataset.index))),
      { root: feed, threshold: 0.6 }
    );
    [...feed.children].forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [items]);

  return (
    <div className="trial-feed">
      <div className="trial-feed__top">
        {/* icon only: the words of both didn't fit side by side in German, Russian or Bengali */}
        <Button variant="glass" icon={<WandIcon />} label={t('home.change')} onClick={onChange} />
        <Button variant="primary" size="sm" onClick={onCreate}>{t('create')}</Button>
      </div>
      <main ref={feedRef} className="trial-feed__cards">
        {items.map(({ item, row }, i) => (
          <FeedCard
            key={item.id}
            index={i}
            item={item}
            row={row}
            active={i === current}
            near={Math.abs(i - current) <= 2}
            muted={muted}
            onMute={() => setMuted((m) => !m)}
          />
        ))}
        <section className="feed-card feed-card--end" data-index={items.length} aria-labelledby="feed-end-title">
          <h2 id="feed-end-title" className="feed-card__title">{t('feedEnd')}</h2>
          <p className="feed-card__text">{t('home.body')}</p>
          <Button variant="primary" size="lg" onClick={onCreate}>{t('create')}</Button>
          <Button variant="glass" onClick={onChange}>{t('home.change')}</Button>
        </section>
      </main>
    </div>
  );
}
