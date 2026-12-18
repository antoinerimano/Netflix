// "Try without an account" (ROADMAP 9.13) with the TV remote only: from the sign-in page, pick
// titles or a mood, a home page made from them, playing asks for an account, and the new profile
// starts with those picks, on the title that was asked for. Then the phone's one-title-per-screen feed.
const { test, expect, focused, remote, focusOverlaps, USER } = require('../fixtures');

const API = 'http://localhost:8101/api';
const trialOf = (page) => page.evaluate(() => JSON.parse(localStorage.getItem('trial') || 'null'));

/** Presses a direction until the focus is on what's wanted ("BUTTON Continue"), never lost on the way. */
async function go(page, direction, wanted, max = 12) {
  for (let i = 0; i < max; i += 1) {
    await remote(page, direction);
    const now = await focused(page);
    expect(now).not.toBe('BODY');
    if (wanted.test(now)) return;
  }
  throw new Error(`${wanted} not reached with ${direction}: on ${await focused(page)}`);
}

/** Nothing makes the page wider than the phone (the layout grows with it: window.innerWidth). */
async function noWider(page) {
  expect(await page.evaluate(() => window.innerWidth)).toBe(page.viewportSize().width);
}

test.describe('on a TV', () => {
  test.use({ viewport: { width: 1280, height: 720 } });

  test('pick titles, a personal home page, then an account to watch', async ({ page }) => {
    test.setTimeout(90_000);
    await page.goto('/login');
    await expect(page.locator('#login-email')).toBeVisible();
    await page.locator('#login-email').focus();
    await go(page, 'Down', /^A Try without an account/);
    await remote(page, 'OK');
    await expect(page).toHaveURL(/\/try$/);

    // starts on the first mood; down to the posters: three of them
    await expect(page.locator('.trial-mood').first()).toBeFocused();
    await expect(page.getByRole('button', { name: 'Continue' })).toBeDisabled();
    for (let i = 0; i < 4 && !(await page.locator('.taste-card:focus').count()); i += 1) await remote(page, 'Down');
    await expect(page.locator('.taste-card:focus')).toHaveCount(1);
    await remote(page, 'OK Right OK Right OK');
    await expect(page.locator('.taste-card[aria-pressed="true"]')).toHaveCount(3);
    await go(page, 'Down', /^BUTTON Continue/);
    await remote(page, 'OK');

    await expect(page).toHaveURL(/\/try\/home$/);
    await expect(page.locator('.row').first()).toContainText('For you');
    const picks = (await trialOf(page)).ids;
    expect(picks).toHaveLength(3);

    // the home address leads here too, and Back goes to the picks, still there
    await page.goto('/');
    await expect(page).toHaveURL(/\/try\/home$/);
    await expect(page.locator('.hero__title')).toBeVisible();
    await remote(page, 'Back');
    await expect(page).toHaveURL(/\/try$/);
    await expect(page.locator('.taste-card[aria-pressed="true"]')).toHaveCount(3);
    await page.goto('/try/home');
    await expect(page.locator('.hero__title')).toBeVisible();

    // Play: an account first; Back goes to the title's page
    await go(page, 'Down', /^BUTTON Play/);
    await remote(page, 'OK');
    await expect(page).toHaveURL(/\/watch\/\d+$/);
    const wanted = new URL(page.url()).pathname;
    await expect(page.getByRole('heading', { name: 'Create your account to watch' })).toBeVisible();
    await expect(page.locator('iframe')).toHaveCount(0);
    await expect(page.locator('.watch-gate__name')).toBeVisible();
    await remote(page, 'Right Right');
    expect(await focused(page)).toMatch(/^BUTTON Go back/);
    await remote(page, 'Left Left');
    expect(await focused(page)).toMatch(/^BUTTON Create my account/);
    await remote(page, 'Back');
    await expect(page).toHaveURL(/\/(movies|tv)\/\d+$/);
    await page.goto(wanted);
    await expect(page.locator('.watch-gate__name')).toBeVisible();
    expect(await focused(page)).toMatch(/^BUTTON Create my account/); // no key needed
    await remote(page, 'OK');
    await expect(page).toHaveURL(/\/register$/);

    // sign up, first profile: its likes are the picks, and the player opens on the title
    for (const [id, text] of [
      ['#register-name', 'Trial'],
      ['#register-email', `trial-${Date.now()}@example.test`],
    ]) {
      await page.locator(id).focus();
      await page.keyboard.type(text);
    }
    for (const field of await page.locator('input[type="password"]').all()) {
      await field.focus();
      await page.keyboard.type(USER.password);
    }
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(/\/create-profile$/);
    await page.locator('#profile-name').focus();
    await page.keyboard.type('Trial');
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(new RegExp(`${wanted}$`), { timeout: 30_000 });
    await expect(page.locator('iframe').first()).toBeAttached();
    expect(await trialOf(page)).toBeNull();

    const session = await page.evaluate(() => ({ access: localStorage.access, pid: localStorage.activeProfileId }));
    for (const id of picks) {
      const res = await page.request.get(`${API}/ratings/${id}/?profileId=${session.pid}`, {
        headers: { Authorization: `Bearer ${session.access}` },
      });
      expect((await res.json()).rating).toBe('like');
    }
  });

  test('a mood in one press, and a link straight to it', async ({ page }) => {
    await page.goto('/try');
    await expect(page.locator('.trial-mood').first()).toBeFocused();
    await remote(page, 'OK');
    await expect(page).toHaveURL(/\/try\/home$/);
    await expect(page.locator('.row').first()).toBeVisible();
    await expect.poll(async () => (await trialOf(page)).ids.length).toBeGreaterThan(0);

    await page.goto('/try?preset=scifi');
    await expect(page).toHaveURL(/\/try\/home$/);
    await expect(page.locator('.row').first()).toBeVisible();
    expect((await trialOf(page)).preset).toBe('scifi');
  });

  test('signing in to an existing account forgets the trial and opens the title', async ({ page }) => {
    await page.goto('/try?preset=scifi');
    await expect(page.locator('.row').first()).toBeVisible();
    await page.goto('/watch/1');
    await expect(page.locator('.watch-gate__title')).toBeVisible();
    await go(page, 'Right', /^BUTTON Sign in/);
    await remote(page, 'OK');
    await page.locator('#login-email').focus();
    await page.keyboard.type(USER.email);
    await page.locator('input[type="password"]').focus();
    await page.keyboard.type(USER.password);
    await page.keyboard.press('Enter');
    await expect(page.getByRole('heading', { name: "Who's watching?" })).toBeVisible();
    expect(await trialOf(page)).toBeNull();
    // Mika: the specs after this one expect Alex with nothing to resume
    await page.getByRole('button', { name: 'Watch as Mika' }).focus();
    await remote(page, 'OK');
    await expect(page).toHaveURL(/\/watch\/1$/);
    await expect(page.locator('iframe').first()).toBeAttached();
  });

  for (const lng of ['en', 'ar']) {
    test(`nothing covers a neighbour (${lng})`, async ({ page }) => {
      const found = {};
      await page.goto(`/login?lng=${lng}`);
      await expect(page.locator('#login-email')).toBeVisible();
      found['/login'] = await focusOverlaps(page);
      await page.goto('/register');
      await expect(page.locator('#register-name')).toBeVisible();
      found['/register'] = await focusOverlaps(page);
      await page.goto('/try');
      await expect(page.locator('.trial-mood').first()).toBeVisible();
      found['/try'] = await focusOverlaps(page);
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
      found['/try end'] = await focusOverlaps(page);
      await page.goto('/try?preset=scifi');
      await expect(page.locator('.row').first()).toBeVisible();
      found['/try/home'] = await focusOverlaps(page);
      await page.goto('/watch/1');
      await expect(page.locator('.watch-gate__name')).toBeVisible();
      found['/watch'] = await focusOverlaps(page);
      expect(found).toEqual(Object.fromEntries(Object.keys(found).map((k) => [k, []])));
      await expect(page.locator('html')).toHaveAttribute('dir', lng === 'ar' ? 'rtl' : 'ltr');
    });
  }
});

test.describe('on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test('one title per screen, swiped, and the same one after Back', async ({ page }) => {
    await page.goto('/try');
    await expect(page.locator('.trial-mood').first()).toBeVisible();
    await noWider(page);
    await page.locator('.trial-mood').first().tap();
    const cards = page.locator('article.feed-card');
    await expect(cards.first()).toBeInViewport({ ratio: 0.99 });
    await expect(page.locator('.row')).toHaveCount(0);
    expect((await cards.first().boundingBox()).height).toBe(844);
    await expect(cards.first().getByRole('button', { name: 'Play' })).toBeInViewport({ ratio: 1 });

    // a short swipe snaps to the next title
    await page.locator('.trial-feed__cards').evaluate((el) => el.scrollBy({ top: el.clientHeight * 0.7 }));
    await expect(cards.nth(1)).toBeInViewport({ ratio: 0.99 });
    const name = await cards.nth(1).getAttribute('aria-label');

    await cards.nth(1).getByRole('button', { name: 'More info' }).tap();
    await expect(page.locator('#detail-title')).toHaveText(name);
    await page.goBack();
    await expect(page.locator(`article.feed-card[aria-label="${name}"]`)).toBeInViewport({ ratio: 0.99 });

    await page.locator(`article.feed-card[aria-label="${name}"]`).getByRole('button', { name: 'Play' }).tap();
    await expect(page.locator('.watch-gate__name')).toHaveText(name);
    await noWider(page);
  });

  // French: long titles ("Le Fabuleux Destin..."); German and Bengali: long buttons
  test('fits a small phone in every language', async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 640 });
    for (const lng of ['fr', 'de', 'bn', 'ar']) {
      for (const [path, ready] of [['/try', '.taste__bar'], ['/try?preset=scifi', '.feed-card'], ['/watch/2', '.watch-gate__name']]) {
        await page.goto(`${path}${path.includes('?') ? '&' : '?'}lng=${lng}`);
        await expect(page.locator(ready).first()).toBeVisible();
        await noWider(page);
        for (const button of await page.locator('button.ui-btn, a.ui-btn').all()) {
          const box = await button.boundingBox();
          if (box) expect(box.x >= 0 && box.x + box.width <= 360, `${lng} ${path} ${await button.textContent()}`).toBe(true);
        }
      }
    }
  });
});
