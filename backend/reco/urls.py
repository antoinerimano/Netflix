from django.urls import path
from .views import (
    LogImpressionView, LogActionView, RecoHomeView, WatchProgressView,
    MyListView, MyListItemView, MyListImportView, TitleRatingView, PlaybackView,
    ShowFollowView, NotificationListView,
)
from .taste import TasteView
from .trial import TrialHomeView, TrialView
from .imports import ImportAniListView, ImportFilesView
from .calendar import CalendarView
from .history import HistoryView, HistoryItemView, HistoryPauseView, HistoryExportView
from .stats import StatsView
from .collections import CollectionView
from .lists import ListsView, ListView, ListItemView, PublicListView, PublicListCopyView
from .pick import PickView
from .recap import RecapView
from .ask import AskView
from .visits import VisitView
from .problems import PlaybackReportView, StatusView
from .mail_views import UnsubscribeView, mail_go

urlpatterns = [
    path("events/impressions/", LogImpressionView.as_view()),
    path("events/action/", LogActionView.as_view()),
    path("events/visit/", VisitView.as_view()),  # site visitors (admin dashboard)
    path("reco/home/", RecoHomeView.as_view()),
    path("watch-progress/", WatchProgressView.as_view()),
    path("my-list/", MyListView.as_view()),
    path("my-list/import/", MyListImportView.as_view()),
    path("my-list/<int:title_id>/", MyListItemView.as_view()),
    path("ratings/<int:title_id>/", TitleRatingView.as_view()),
    path("playback/", PlaybackView.as_view()),
    path("playback/report/", PlaybackReportView.as_view()),  # "Playback problem?" (ROADMAP 9.8)
    path("status/", StatusView.as_view()),  # the public status page (9.8)
    path("follows/<int:title_id>/", ShowFollowView.as_view()),
    path("notifications/", NotificationListView.as_view()),
    path("notifications/read/", NotificationListView.as_view()),
    path("taste/", TasteView.as_view()),
    path("trial/", TrialView.as_view()),  # "Try without an account" (ROADMAP 9.13)
    path("trial/home/", TrialHomeView.as_view()),
    path("mail/go/<str:token>/<int:n>/", mail_go),  # the monthly email's links (ROADMAP 9.14)
    path("mail/unsubscribe/<str:token>/", UnsubscribeView.as_view()),
    path("import/files/", ImportFilesView.as_view()),
    path("import/anilist/", ImportAniListView.as_view()),
    path("calendar/", CalendarView.as_view()),
    path("history/", HistoryView.as_view()),
    path("history/pause/", HistoryPauseView.as_view()),
    path("history/export/", HistoryExportView.as_view()),
    path("history/<int:event_id>/", HistoryItemView.as_view()),
    path("stats/", StatsView.as_view()),
    path("collections/<int:collection_id>/", CollectionView.as_view()),
    path("pick/", PickView.as_view()),
    path("recap/", RecapView.as_view()),
    path("ask/", AskView.as_view()),
    path("lists/", ListsView.as_view()),
    path("lists/<int:list_id>/", ListView.as_view()),
    path("lists/<int:list_id>/items/<int:title_id>/", ListItemView.as_view()),
    path("public-lists/<slug:share_id>/", PublicListView.as_view()),
    path("public-lists/<slug:share_id>/copy/", PublicListCopyView.as_view()),
]
