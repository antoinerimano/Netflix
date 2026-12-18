// A title to pick: a poster that toggles ("What do you like to watch?" /taste, and the trial /try).
import React from 'react';
import { CheckIcon } from '../../design/icons';
import { IMG, tmdbImage } from '../../utils/tmdbImage';
import '../PosterCard.css';
import './profiles.css';

export default function TasteCard({ item, picked, onToggle, eager, start }) {
  return (
    <button
      type="button"
      className={`taste-card${picked ? ' is-picked' : ''}`}
      aria-pressed={picked}
      data-tv-start={start ? '' : undefined}
      onClick={() => onToggle(item.id)}
    >
      <span className="poster-card__art">
        <span className="poster-card__fallback">{item.title}</span>
        {item.poster ? (
          <img src={tmdbImage(item.poster, IMG.poster)} alt="" loading={eager ? 'eager' : 'lazy'} decoding="async" />
        ) : null}
        <span className="taste-card__check" aria-hidden="true">
          <CheckIcon />
        </span>
      </span>
      <span className="taste-card__name">{item.title}</span>
      {item.release_year ? <span className="taste-card__year">{item.release_year}</span> : null}
    </button>
  );
}
