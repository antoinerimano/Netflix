// Top of the trial pages: the logo, then the actions given.
import React from 'react';

export default function TrialHeader({ children }) {
  return (
    <header className="trial-top">
      <img src="/logo/navbar-logo.svg" alt="Taurus" className="trial-top__logo" width="927" height="108" />
      <div className="trial-top__actions" data-tv-group>{children}</div>
    </header>
  );
}
