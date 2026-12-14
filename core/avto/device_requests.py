"""How many devices a student may use, and the retired «Qurilma so‘rovlari».

The admin chooses one number per teacher (TeacherAccess.device_limit); it counts for each student in that
teacher's groups. A number on the student itself (User.device_limit) is an exception and wins. See
User.allowed_devices. DeviceLimitRequest only keeps the old requests: no page writes or shows them any more.
"""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

DEFAULT_DEVICE_LIMIT = 2
MAX_DEVICE_LIMIT = 30


class DeviceLimitRequest(models.Model):
    PENDING, APPROVED, REJECTED, CANCELLED = "pending", "approved", "rejected", "cancelled"
    STATUS_CHOICES = (
        (PENDING, "Kutilmoqda"),
        (APPROVED, "Tasdiqlangan"),
        (REJECTED, "Rad etilgan"),
        (CANCELLED, "Bekor qilingan"),
    )

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="device_requests")
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="sent_device_requests")
    current_limit = models.PositiveSmallIntegerField("Avvalgi limit")
    requested_limit = models.PositiveSmallIntegerField(
        "So‘ralgan limit", validators=[MinValueValidator(1), MaxValueValidator(MAX_DEVICE_LIMIT)])
    reason = models.TextField("Sabab", max_length=500)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    granted_limit = models.PositiveSmallIntegerField("Berilgan limit", null=True, blank=True)
    admin_note = models.CharField("Administrator izohi", max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Qurilma so‘rovi"
        verbose_name_plural = "Qurilma so‘rovlari"
        constraints = [models.UniqueConstraint(
            fields=["student"], condition=Q(status="pending"), name="one_pending_device_request_per_student")]

    def __str__(self):
        return f"{self.student} · {self.current_limit} → {self.requested_limit} ({self.status})"

    @property
    def is_pending(self):
        return self.status == self.PENDING
