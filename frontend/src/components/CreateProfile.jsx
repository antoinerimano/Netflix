// src/components/CreateProfile.js
// Sign-up step 2 of 2: the first profile, then "What do you like to watch?" (/taste), then home (the plan step is set aside for now). Same form as "Who's watching?" -> Add.
// The profile is saved before moving on (the old page left before the request finished, so a
// failed save went unnoticed) and becomes the active profile.
import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { createProfile } from '../api/userApi';
import { saveTaste } from '../api/recoApi';
import ProfileForm, { EMPTY_PROFILE } from './profiles/ProfileForm';
import { setActiveProfile } from '../utils/activeProfile';
import { clearTrial, readTrial, takeTrialTarget } from '../utils/trial';
import './profiles/profiles.css';

const CreateProfile = () => {
  const navigate = useNavigate();
  const { t } = useTranslation('profiles');
  const userId = localStorage.getItem('userId');

  const save = async (values) => {
    const created = await createProfile(userId, { ...values, user: userId });
    // tried without an account (/try): its picks are this profile's first likes, no need to ask
    // again. Not for a Kids profile: they weren't picked for a child.
    const picks = created?.id && !created.is_kids ? readTrial()?.ids || [] : [];
    let liked = false;
    if (picks.length) {
      try {
        liked = (await saveTaste(created.id, picks)).liked > 0;
      } catch {
        /* asked on /taste instead */
      }
    }
    if (created?.id) setActiveProfile(created);
    if (!created?.id) navigate('/', { replace: true });
    else if (!liked) navigate('/taste', { replace: true }); // it goes on to the title asked for
    else {
      const target = takeTrialTarget();
      clearTrial();
      navigate(target, { replace: true });
    }
  };

  return (
    <div className="profile-gate">
      <header className="profiles__top">
        <img src="/logo/navbar-logo.svg" alt="Taurus" className="profiles__logo" width="927" height="108" />
      </header>
      <main className="profiles__main profiles__main--form">
        <div className="profiles__intro">
          <p className="profiles__step">{t('auth:step', { current: 2, total: 2 })}</p>
          <h1 className="profiles__title">{t('create.title')}</h1>
          <p className="profiles__subtitle">{t('create.subtitle', { count: 4 })}</p>
        </div>
        <div className="profiles__card">
          <ProfileForm initial={{ ...EMPTY_PROFILE, user: userId }} submitLabel={t('actions.continue')} onSubmit={save} />
        </div>
      </main>
    </div>
  );
};

export default CreateProfile;
