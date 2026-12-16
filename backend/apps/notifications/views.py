from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Notification


class MyNotificationsView(APIView):
    def get(self, request):
        qs = Notification.objects.filter(user=request.user, channel="inapp")[:100]
        return Response([{"id": n.id, "category": n.category, "subject": n.subject, "body": n.body,
                          "status": n.status, "created_at": n.created_at} for n in qs])

    def post(self, request):
        Notification.objects.filter(user=request.user, channel="inapp", id__in=request.data.get("ids", [])) \
            .update(status="READ")
        return Response({"ok": True})
