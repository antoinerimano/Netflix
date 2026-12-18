# reco/mail_views.py
"""
The links of the monthly email (reco/campaigns.py). Public: the token in the link is the key, and
it only opens a page of the site or changes the "monthly email" setting of its own account.

  GET  /api/mail/go/<token>/<n>/       -> counts the click, on to the title (n from 1) or the button's page (0)
  GET  /api/mail/unsubscribe/<token>/  -> {"subscribed": bool}
  POST /api/mail/unsubscribe/<token>/  -> stops the emails (also what Gmail's own button calls)
  POST ... with {"subscribe": true}    -> "Changed your mind?"
"""
from django.conf import settings
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_safe
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from users.models import Title

from .campaigns import button_path, title_path
from .models import MailSend


@require_safe
def mail_go(request, token, n):
    """Never an error page: a link from an old email still opens the site."""
    path = "/"
    send = MailSend.objects.filter(token=token).first()
    if send:
        if request.method == "GET" and send.clicked_at is None:
            MailSend.objects.filter(id=send.id, clicked_at__isnull=True).update(clicked_at=timezone.now())
        path = button_path(send.segment)
        if 1 <= n <= len(send.titles):
            title = Title.objects.filter(id=send.titles[n - 1]).only("id", "type").first()
            path = title_path(title) if title else "/"
    response = HttpResponseRedirect(f"{settings.FRONTEND_URL.rstrip('/')}{path}")
    response["Cache-Control"] = "no-store"
    response["X-Robots-Tag"] = "noindex"
    return response


class UnsubscribeView(APIView):
    authentication_classes = []  # the link works signed out, or signed in to another account
    permission_classes = [AllowAny]
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def get(self, request, token):
        send = get_object_or_404(MailSend.objects.select_related("user"), token=token)
        return Response({"subscribed": send.user.monthly_email})

    def post(self, request, token):
        send = get_object_or_404(MailSend.objects.select_related("user"), token=token)
        subscribe = request.data.get("subscribe") is True
        send.user.set_monthly_email(subscribe)
        send.unsubscribed_at = None if subscribe else (send.unsubscribed_at or timezone.now())
        send.save(update_fields=["unsubscribed_at"])
        return Response({"subscribed": subscribe})
