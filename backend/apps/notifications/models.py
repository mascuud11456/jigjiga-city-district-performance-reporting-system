from django.conf import settings
from django.db import models


class Notification(models.Model):
    CHANNELS = [("email", "Email"), ("sms", "SMS"), ("telegram", "Telegram"), ("inapp", "In-app")]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    channel = models.CharField(max_length=10, choices=CHANNELS)
    category = models.CharField(max_length=32)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    status = models.CharField(max_length=10, default="PENDING")  # PENDING|SENT|FAILED|READ
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "status"])]
