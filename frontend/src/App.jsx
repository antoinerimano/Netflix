import React, { Suspense, lazy, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Routes, Route, Navigate, useLocation, useNavigationType } from 'react-router-dom';
import HomePage from './pages/HomePage';
import Movies from './components/Movies';
import MovieDetail from './components/MovieDetail';
import TVShows from './components/TVShows';
import BrowsePage from './components/browse/BrowsePage';
import TVShowDetail from './components/TVShowDetail';
import List from './components/List';
import Login from './components/Login';
import ActorDetail from './components/ActorDetails';
import { BrandLoader } from './design';

// Pages that are rarely the first stop are downloaded when opened (their own JS files): the
// first load only carries the browsing pages. Home, browse, detail, search and profiles stay in
// the main bundle so Back / the TV remote land on their place without waiting.
const AccountManagement = lazy(() => import('./components/AccountManagement'));
const Register = lazy(() => import('./components/Register'));
const CreateProfile = lazy(() => import('./components/CreateProfile'));
const TastePage = lazy(() => import('./components/profiles/TastePage'));
const ImportPage = lazy(() => import('./components/import/ImportPage'));
const CalendarPage = lazy(() => import('./components/calendar/CalendarPage'));
const HistoryPage = lazy(() => import('./components/history/HistoryPage'));
const AppearancePage = lazy(() => import('./components/appearance/AppearancePage'));
const StatsPage = lazy(() => import('./components/stats/StatsPage'));
const CollectionPage = lazy(() => import('./components/collection/CollectionPage'));
const ListPage = lazy(() => import('./components/lists/ListPage'));
const PublicListPage = lazy(() => import('./components/lists/PublicListPage'));
const PickPage = lazy(() => import('./components/pick/PickPage'));
const AskPage = lazy(() => import('./components/ask/AskPage'));
const ConfirmPasswordReset = lazy(() => import('./components/ConfirmPasswordReset'));
const ConfirmEmailChange = lazy(() => import('./components/ConfirmEmailChange'));
const UnsubscribePage = lazy(() => import('./components/UnsubscribePage'));
const WatchPage = lazy(() => import('./components/WatchPage'));
const DesignSystemPage = lazy(() => import('./design/DesignSystemPage'));
const TryPage = lazy(() => import('./components/trial/TryPage'));
const TryHomePage = lazy(() => import('./components/trial/TryHomePage'));
const WatchGate = lazy(() => import('./components/trial/WatchGate'));
const StatusPage = lazy(() => import('./components/status/StatusPage'));
import ProtectedRoute from './ProtectedRoute';
import NotFound from './pages/NotFound';
import ProfilesPage from './components/profiles/ProfilesPage';
import SearchPage from './pages/SearchPage';
import { restorePlace } from './tv/spatialNavigation';
import { useTranslation } from 'react-i18next';
import { currentPageTitle } from './utils/pageTitle';
import { useVisitTracking } from './api/visitsApi';
import { readTrial } from './utils/trial';

function App() {
  // the browser tab / installed app title in the app's language
  const { t } = useTranslation();
  useEffect(() => {
    document.title = currentPageTitle() || t('meta.title'); // a title / actor page keeps its own
  }, [t]);

  // a profile switch remounts every page for the new profile (its home, list, age limit...)
  // instead of reloading the whole app
  const [profileKey, setProfileKey] = useState(() => localStorage.getItem('activeProfileId') || '');
  useEffect(() => {
    const onChange = () => setProfileKey(localStorage.getItem('activeProfileId') || '');
    window.addEventListener('activeProfileChanged', onChange);
    return () => window.removeEventListener('activeProfileChanged', onChange);
  }, []);

  // a new page starts at the top (a title opened from far down a row opened half-scrolled);
  // Back / Forward keep their place (the browse pages restore theirs)
  const location = useLocation();
  const navigationType = useNavigationType();
  useVisitTracking(); // visitors for the admin dashboard (api/visitsApi.js)
  // a new page starts at the top (Back keeps the place). Only when the page itself changes: a
  // page updating its own URL (browse filters, "load more") must not jump back to the top.
  const lastPath = useRef(location.pathname);
  useLayoutEffect(() => {
    if (lastPath.current === location.pathname) return;
    lastPath.current = location.pathname;
    if (navigationType !== 'POP') window.scrollTo(0, 0);
    else restorePlace(); // Back: the remote lands on the item it was on
  }, [location.pathname, navigationType]);

  return (
    <>
      {/* each page fades in (design/base.css .page-enter): keyed on the path only, so filters /
          search in the URL don't replay it */}
      <div className="page-enter" key={location.pathname}>
      <Suspense fallback={<BrandLoader page />}>
      <Routes key={profileKey}>
        {/* "Who's watching?": signed in, no profile needed yet */}
        <Route
          path="/profiles"
          element={
            <ProtectedRoute requireProfile={false}>
              <ProfilesPage />
            </ProtectedRoute>
          }
        />

        {/* ✅ Home protégée: si pas connecté => /login */}
        <Route
          path="/"
          element={
            // signed out with a trial under way: its home page
            <ProtectedRoute fallback={readTrial() ? <Navigate to="/try/home" replace /> : null}>
              <HomePage />
            </ProtectedRoute>
          }
        />

        {/* "What do you like to watch?": a new profile's first likes (reco/taste.py) */}
        <Route
          path="/taste"
          element={
            <ProtectedRoute>
              <TastePage />
            </ProtectedRoute>
          }
        />

        {/* "Import your history": Letterboxd / IMDb files into the active profile (reco/imports.py) */}
        <Route
          path="/import"
          element={
            <ProtectedRoute>
              <ImportPage />
            </ProtectedRoute>
          }
        />

        {/* "Upcoming": new episodes of the profile's shows, day by day (reco/calendar.py) */}
        <Route
          path="/calendar"
          element={
            <ProtectedRoute>
              <CalendarPage />
            </ProtectedRoute>
          }
        />

        {/* "Appearance": the active profile's fonts, accent color and background (design/theme.js) */}
        <Route
          path="/appearance"
          element={
            <ProtectedRoute>
              <AppearancePage />
            </ProtectedRoute>
          }
        />

        {/* "Watch history" of the active profile: remove, clear, pause, download (reco/history.py) */}
        <Route
          path="/history"
          element={
            <ProtectedRoute>
              <HistoryPage />
            </ProtectedRoute>
          }
        />

        {/* "Your year": the active profile's watching in numbers, from its history (reco/stats.py) */}
        <Route
          path="/stats"
          element={
            <ProtectedRoute>
              <StatsPage />
            </ProtectedRoute>
          }
        />

        {/* Search: every result, recent searches, popular */}
        <Route
          path="/search"
          element={
            <ProtectedRoute>
              <SearchPage />
            </ProtectedRoute>
          }
        />

        {/* Movies */}
        <Route path="/movies" element={<Movies />} />
        <Route path="/movies/:movieId" element={<MovieDetail />} />

        {/* TV */}
        <Route path="/tv" element={<TVShows />} />
        {/* Anime / K-dramas (ROADMAP 9.5): the browse page on one section */}
        <Route path="/anime" element={<BrowsePage kind="anime" />} />
        <Route path="/kdrama" element={<BrowsePage kind="kdrama" />} />
        <Route path="/tv/:id" element={<TVShowDetail />} />

        {/* User/account */}
        <Route path="/account/:userId" element={<AccountManagement />} />
        <Route path="/list" element={<List />} />
        <Route path="/register" element={<Register />} />
        <Route path="/login" element={<Login />} />
        <Route path="/create-profile" element={<CreateProfile />} />
        {/* plans are set aside for now (ROADMAP 4.22): the page stays in the code for later */}
        <Route path="/choose-subscription" element={<Navigate to="/" replace />} />
        <Route path="/reset-password/:uid/:token" element={<ConfirmPasswordReset />} />
        <Route path="/confirm-email-change" element={<ConfirmEmailChange />} />
        <Route path="/confirm-email-change/:userId/:token" element={<ConfirmEmailChange />} />
        {/* the "Unsubscribe" link of the monthly email (ROADMAP 9.14): signed in or not */}
        <Route path="/unsubscribe/:token" element={<UnsubscribePage />} />
        {/* playing needs an account (ROADMAP 9.13); browsing and the title pages don't */}
        <Route
          path="/watch/:id"
          element={
            <ProtectedRoute requireProfile={false} fallback={<WatchGate />}>
              <WatchPage />
            </ProtectedRoute>
          }
        />
        {/* "Try without an account": pick what you like, a home page made from it */}
        <Route path="/try" element={<TryPage />} />
        <Route path="/try/home" element={<TryHomePage />} />
        <Route path="/actor/:tmdbId" element={<ActorDetail />} />
        {/* "What to watch?": the time you have + a mood, or "Surprise me" (reco/pick.py) */}
        <Route
          path="/pick"
          element={
            <ProtectedRoute>
              <PickPage />
            </ProtectedRoute>
          }
        />
        {/* "Ask Taurus": say what you feel like watching (reco/ask.py) */}
        <Route
          path="/ask"
          element={
            <ProtectedRoute>
              <AskPage />
            </ProtectedRoute>
          }
        />
        {/* one of the profile's lists; a shared list, for anyone with the link (reco/lists.py) */}
        <Route
          path="/lists/:id"
          element={
            <ProtectedRoute>
              <ListPage />
            </ProtectedRoute>
          }
        />
        <Route path="/l/:shareId" element={<PublicListPage />} />
        {/* public: is Taurus / each source up, "down for me or everyone?" (reco/problems.py, ROADMAP 9.8) */}
        <Route path="/status" element={<StatusPage />} />
        {/* a franchise in watch order (reco/collections.py) */}
        <Route
          path="/collection/:id"
          element={
            <ProtectedRoute>
              <CollectionPage />
            </ProtectedRoute>
          }
        />

        {/* the old in-app admin pages (users / movies) are gone: the Django admin + its dashboard */}
        <Route path="/admin/*" element={<Navigate to="/" replace />} />

        {/* Living style guide (src/design), development only */}
        {import.meta.env.DEV ? (
          <Route path="/design-system" element={<DesignSystemPage />} />
        ) : null}

        {/* unknown address: a real "not found" page (was a blank screen) */}
        <Route path="*" element={<NotFound />} />
      </Routes>
      </Suspense>
      </div>
    </>
  );
}

export default App;
