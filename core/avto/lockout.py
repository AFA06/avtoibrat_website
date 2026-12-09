"""Locks an account after repeated wrong passwords and tells the admin.

3 wrong passwords within an hour lock the account for 15 minutes; failing again after a lock makes the
next lock longer (1 hour, then 24 hours at most). A correct password clears the count, and a quiet
day after the last lock ended forgets earlier locks. Every lock is written to `LoginBlockAlert`, which the admin sees
in the panel («Xavfsizlik», red badge) with the address it came from, and can lift early.

Locks never last forever on purpose: anyone who knows a student's phone number could otherwise
shut that student out for good by typing wrong passwords.

Locks are per account, never per IP: students share school computers behind one address, and an IP
lock would shut out a whole classroom. While an account is locked even the right password is refused,
so guessing cannot continue. The shared authentication backend applies the lock to student and staff sign-ins.
"""
from datetime import timedelta
import math

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_login_failed
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.dispatch import receiver
from django.utils import timezone

MAX_FAILURES = 3
FAILURE_WINDOW = timedelta(hours=1)  # failures older than this no longer count
LOCK_STEPS = (timedelta(minutes=15), timedelta(hours=1), timedelta(hours=24))
FORGET_AFTER = timedelta(days=1)  # a quiet day resets the lock level


def _key(username):
    return (username or "").strip().lower()


def locked_for(username):
    """Seconds left on this account's lock, or 0 when it may sign in."""
    from .models import LoginLock

    lock = LoginLock.objects.filter(username=_key(username)).first()
    if not lock or not lock.locked_until:
        return 0
    return max(0, math.ceil((lock.locked_until - timezone.now()).total_seconds()))


def minutes_left(username):
    return math.ceil(locked_for(username) / 60)


def client_ip(request):
    """The visitor's address. nginx puts it in X-Real-IP (always overwriting what the browser sent);
    without nginx in front (tests, local runs) it is REMOTE_ADDR."""
    if request is None:
        return None
    ip = (request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR") or "").strip()
    return ip or None


def record_failure(username, ip=None):
    """Count one wrong password; lock the account (and alert the admin) when the limit is reached."""
    from .models import LoginBlockAlert, LoginLock

    from django.contrib.auth import get_user_model

    key = _key(username)
    # Only real accounts get a row: guessing random usernames must not fill the table.
    if not key or not get_user_model().objects.filter(username__iexact=key).exists():
        return
    now = timezone.now()
    with transaction.atomic():
        lock, _ = LoginLock.objects.select_for_update().get_or_create(username=key)
        if lock.locked_until and lock.locked_until > now:
            return  # attempts during a lock are refused anyway; they don't stretch it
        # The quiet day counts from the end of the last lock, not from the last guess: otherwise a
        # 24-hour lock would itself be the «quiet day» and the next round would start at 15 minutes again.
        quiet_since = max(filter(None, [lock.last_failure, lock.locked_until]), default=None)
        if quiet_since and now - quiet_since > FORGET_AFTER:
            lock.level = 0
        if not lock.last_failure or now - lock.last_failure > FAILURE_WINDOW:
            lock.failures = 0
        lock.failures += 1
        lock.last_failure = now
        locked_now = lock.failures >= MAX_FAILURES
        if locked_now:
            lock.locked_until = now + LOCK_STEPS[min(lock.level, len(LOCK_STEPS) - 1)]
            lock.level += 1
            lock.failures = 0
        lock.save()
        if locked_now:
            account = get_user_model().objects.filter(username__iexact=key).first()
            LoginBlockAlert.objects.create(
                username=key, user=account, ip_address=ip, attempts=MAX_FAILURES,
                level=lock.level, locked_until=lock.locked_until,
            )


def clear(username):
    from .models import LoginLock

    LoginLock.objects.filter(username=_key(username)).delete()


def unlock(username, by=None):
    """The admin lifts a lock early: the account may sign in again right away."""
    from .models import LoginBlockAlert

    clear(username)
    LoginBlockAlert.objects.filter(
        username=_key(username), unlocked_at__isnull=True, locked_until__gt=timezone.now(),
    ).update(unlocked_at=timezone.now(), unlocked_by=by, seen=True)


def unseen_alerts():
    from .models import LoginBlockAlert

    return LoginBlockAlert.objects.filter(seen=False).count()


class LockoutBackend(ModelBackend):
    """The normal username/password check, refused while the account is locked."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get("phone") or kwargs.get(self._username_field())
        if username and locked_for(username):
            raise PermissionDenied  # stops authenticate() without trying the password
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is not None:
            clear(username)
        elif request is not None and username and password is not None and self._right_password_but_inactive(username, password):
            # Expired or blocked account with the correct password: not a guess, so it is not counted,
            # and the login page tells the student their access ended instead of "wrong password".
            request.inactive_account = True
        return user

    def _right_password_but_inactive(self, username, password):
        from django.contrib.auth import get_user_model

        account = get_user_model()._default_manager.filter(**{self._username_field(): username}).first()
        return bool(account and not self.user_can_authenticate(account) and account.check_password(password))

    @staticmethod
    def _username_field():
        from django.contrib.auth import get_user_model

        return get_user_model().USERNAME_FIELD


@receiver(user_login_failed)
def _count_failure(sender, credentials, request=None, **kwargs):
    if getattr(request, "inactive_account", False):
        return
    record_failure(credentials.get("username"), ip=client_ip(request))
