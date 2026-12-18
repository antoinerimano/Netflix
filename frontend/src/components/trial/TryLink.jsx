// "Try without an account" under the sign-in and sign-up forms (back to the picks if there are some).
import React from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../design';
import { readTrial } from '../../utils/trial';

export default function TryLink() {
  const { t } = useTranslation('trial');
  const started = !!readTrial();
  return (
    <Button variant="glass" size="lg" block to={started ? '/try/home' : '/try'} className="auth__try">
      {started ? t('resume') : t('cta')}
    </Button>
  );
}
