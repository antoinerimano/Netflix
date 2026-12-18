// src/components/UnsubscribePage.jsx
// Where the monthly email's "Unsubscribe" link lands (backend reco/mail_views.py). One press, no
// sign-in. A press and not the page's opening: mail scanners open the links of every email.
import React, { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { changeMailSubscription } from '../api/userApi';
import { Button } from '../design';
import { AuthAlert, AuthLayout } from './auth/AuthLayout';

export default function UnsubscribePage() {
  const { t } = useTranslation('auth');
  const { token } = useParams();
  const navigate = useNavigate();
  const [state, setState] = useState('ask'); // 'ask' | 'done' | 'back' | 'bad'
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const change = async (subscribe) => {
    if (busy) return;
    setBusy(true);
    setFailed(false);
    try {
      await changeMailSubscription(token, subscribe);
      setState(subscribe ? 'back' : 'done');
    } catch (e) {
      if (e?.response?.status === 404) setState('bad');
      else setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  const texts = {
    ask: [t('unsubscribe.title'), t('unsubscribe.text')],
    done: [t('unsubscribe.doneTitle'), t('unsubscribe.doneText')],
    back: [t('unsubscribe.backTitle'), t('unsubscribe.backText')],
    bad: [t('unsubscribe.badTitle'), t('unsubscribe.badText')],
  };
  const [title, subtitle] = texts[state];

  return (
    <AuthLayout title={title} subtitle={subtitle}>
      <div className="auth__form">
        {failed ? <AuthAlert>{t('unsubscribe.failed')}</AuthAlert> : null}
        {/* the same button through the states: a remote keeps its focus */}
        <Button
          variant="primary"
          size="lg"
          block
          loading={busy && state === 'ask'}
          onClick={() => (state === 'ask' ? change(false) : navigate('/'))}
          data-tv-start=""
        >
          {state === 'ask' ? t('unsubscribe.action') : t('unsubscribe.home')}
        </Button>
        {state === 'done' ? (
          <Button variant="ghost" block loading={busy} onClick={() => change(true)}>
            {t('unsubscribe.undo')}
          </Button>
        ) : null}
      </div>
    </AuthLayout>
  );
}
