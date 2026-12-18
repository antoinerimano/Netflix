// The monthly email (ROADMAP 9.14): saying yes at sign-up, changing one's mind, unsubscribing.
// Remote only: arrows, OK, Back.
const { test, expect, signInAs, focused, remote, focusOverlaps } = require('../fixtures');

const API = 'http://localhost:8101/api';

/** Goes down (or up) until the control has the focus */
async function reach(page, name, key = 'Down') {
  for (let i = 0; i < 14; i++) {
    if ((await focused(page)).includes(name)) return;
    await remote(page, key);
  }
  expect(await focused(page)).toContain(name);
}

test('sign-up: off until ticked, and the answer is kept', async ({ page }) => {
  await page.goto('/register');
  const box = page.getByRole('switch', { name: /Email me once a month/ });
  await expect(box).toHaveAttribute('aria-checked', 'false');
  const email = `mail-${Date.now()}@example.test`;
  await page.locator('#register-name').focus();
  for (const text of ['Ana', email, 'a-Long-pass-42']) {
    await page.keyboard.type(text);
    await remote(page, 'Down');
  }
  await reach(page, 'Email me once a month');
  await page.getByLabel('Confirm password', { exact: true }).fill('a-Long-pass-42');
  await box.focus();
  await remote(page, 'OK');
  await expect(box).toHaveAttribute('aria-checked', 'true');
  await remote(page, 'Down');
  expect(await focused(page)).toContain('Continue');
  await remote(page, 'OK');
  await expect(page).toHaveURL(/\/create-profile$/);
  const session = await (await page.request.post(`${API}/users/login/`, { data: { email, password: 'a-Long-pass-42' } })).json();
  expect(session.user.monthly_email).toBe(true);
});

test('account page: on and off, kept after a reload', async ({ page }) => {
  const { session } = await signInAs(page);
  await page.goto(`/account/${session.user.id}`);
  const box = page.getByRole('switch', { name: /Monthly email/ });
  await expect(box).toHaveAttribute('aria-checked', 'false');
  await reach(page, 'Monthly email');
  const saved = page.waitForResponse((r) => r.request().method() === 'PATCH' && r.ok());
  await remote(page, 'OK');
  await saved;
  await expect(box).toHaveAttribute('aria-checked', 'true');
  expect(await focused(page)).toContain('Monthly email');
  await page.reload();
  await expect(box).toHaveAttribute('aria-checked', 'true');
  expect(await focusOverlaps(page)).toEqual([]);
  // back off for the other tests
  await box.focus();
  await remote(page, 'OK');
  await expect(box).toHaveAttribute('aria-checked', 'false');
});

test('account page: says so when it could not be saved', async ({ page }) => {
  const { session } = await signInAs(page);
  await page.goto(`/account/${session.user.id}`);
  const box = page.getByRole('switch', { name: /Monthly email/ });
  await expect(box).toBeVisible();
  await page.route(`**/api/users/${session.user.id}/`, (route) =>
    route.request().method() === 'PATCH' ? route.fulfill({ status: 500, body: '{}' }) : route.fallback()
  );
  await box.focus();
  await remote(page, 'OK');
  await expect(page.getByText("We couldn't save that. Please try again.")).toBeVisible();
  await expect(box).toHaveAttribute('aria-checked', 'false');
});

test('the Unsubscribe link: one press, signed out, and a way back', async ({ page }) => {
  const subscribed = async () => (await (await page.request.get(`${API}/mail/unsubscribe/e2e-mail-token/`)).json()).subscribed;
  await page.goto('/unsubscribe/e2e-mail-token');
  await expect(page.getByRole('heading', { name: 'Stop the monthly email?' })).toBeVisible();
  expect(await subscribed()).toBe(true); // opening the page (a mail scanner does) changes nothing
  await remote(page, 'Down');
  expect(await focused(page)).toContain('Unsubscribe');
  await remote(page, 'OK');
  await expect(page.getByRole('heading', { name: "You're unsubscribed" })).toBeVisible();
  expect(await subscribed()).toBe(false);
  expect(await focused(page)).toContain('Go to Taurus'); // the focus stays on the main button
  expect(await focusOverlaps(page)).toEqual([]);
  await page.locator('[data-tv-start]').focus();
  await remote(page, 'Down');
  expect(await focused(page)).toContain('Changed your mind?');
  await remote(page, 'OK');
  await expect(page.getByRole('heading', { name: "You're back on the list" })).toBeVisible();
  expect(await subscribed()).toBe(true);
  expect(await focused(page)).not.toBe('BODY');
});

test('a link that means nothing says where to turn it off', async ({ page }) => {
  await page.goto('/unsubscribe/nope');
  await expect(page.getByRole('heading', { name: 'Stop the monthly email?' })).toBeVisible();
  await remote(page, 'Down OK');
  await expect(page.getByRole('heading', { name: "This link doesn't work" })).toBeVisible();
  expect(await focused(page)).toContain('Go to Taurus');
});

test('a small phone, in every kind of script', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 640 });
  for (const lng of ['fr', 'de', 'ru', 'bn', 'ar']) {
    for (const path of ['/unsubscribe/e2e-mail-token', '/register']) {
      await page.goto(`${path}?lng=${lng}`);
      await expect(page.locator('.auth__form')).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
    }
  }
});
