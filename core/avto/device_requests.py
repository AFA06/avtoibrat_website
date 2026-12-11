"""Extra devices for a student: a teacher asks, the school admin decides.

Every student starts with DEFAULT_DEVICE_LIMIT devices. Only the admin (superuser) changes the number
directly. A teacher sends a DeviceLimitRequest with the new total and a reason. Approving it sets the
student's limit in the same transaction. A student has at most one open request at a time.
"""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone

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


class RequestClosed(Exception):
    """The request was already decided or withdrawn (e.g. two admins clicked at once)."""


def _lock_pending(pk):
    request = DeviceLimitRequest.objects.select_for_update().select_related("student").filter(pk=pk).first()
    if not request or not request.is_pending:
        raise RequestClosed
    return request


@transaction.atomic
def approve(pk, by, limit=None, note=""):
    """Grant the request (or a different number the admin chose) and apply it to the student at once."""
    request = _lock_pending(pk)
    granted = limit or request.requested_limit
    student = request.student
    student.device_limit = granted
    student.save(update_fields=["device_limit"])
    request.status, request.granted_limit = DeviceLimitRequest.APPROVED, granted
    request.decided_by, request.decided_at, request.admin_note = by, timezone.now(), note
    request.save(update_fields=["status", "granted_limit", "decided_by", "decided_at", "admin_note"])
    return request


@transaction.atomic
def reject(pk, by, note=""):
    request = _lock_pending(pk)
    request.status, request.decided_by, request.decided_at, request.admin_note = (
        DeviceLimitRequest.REJECTED, by, timezone.now(), note)
    request.save(update_fields=["status", "decided_by", "decided_at", "admin_note"])
    return request


@transaction.atomic
def cancel(pk, by):
    """The teacher who asked withdraws an open request."""
    request = _lock_pending(pk)
    request.status, request.decided_by, request.decided_at = DeviceLimitRequest.CANCELLED, by, timezone.now()
    request.save(update_fields=["status", "decided_by", "decided_at"])
    return request


def pending_count():
    return DeviceLimitRequest.objects.filter(status=DeviceLimitRequest.PENDING).count()
