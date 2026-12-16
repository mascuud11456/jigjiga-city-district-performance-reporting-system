import shutil

from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsSystemAdmin
from apps.catalog.models import District
from apps.submissions.attachments import district_usage_bytes

from .models import StorageAlertState


class StorageStatusView(APIView):
    permission_classes = [IsSystemAdmin]

    def get(self, request):
        disks = []
        for p in settings.DISK_MONITOR_PATHS:
            u = shutil.disk_usage(p)
            disks.append({"path": p, "total": u.total, "used": u.used, "percent": round(u.used / u.total * 100, 2)})
        quotas = []
        for d in District.objects.all():
            used = district_usage_bytes(d.id)
            quota = d.attachment_quota_mb * 1024 * 1024
            quotas.append({"district": d.code, "used_bytes": used, "quota_bytes": quota,
                           "percent": round(used / quota * 100, 2) if quota else 0})
        alerts = list(StorageAlertState.objects.values("target", "level", "percent", "updated_at"))
        return Response({"disks": disks, "attachment_quotas": quotas, "alert_state": alerts,
                         "thresholds": settings.DISK_ALERT_THRESHOLDS})
