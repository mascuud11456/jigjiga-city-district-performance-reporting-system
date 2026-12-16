"""
Database security context used by PostgreSQL Row-Level Security policies.

Every request sets `app.role`, `app.district_id` and `app.user_id` on its
connection; policies read them through app_role()/app_district(). Background
jobs run under the 'system' role through `system_context()`.
"""
from contextlib import contextmanager

from django.db import connections

ROLE_SYSTEM = "system"
ROLE_NONE = ""


def set_db_context(role, district_id=None, user_id=None, using="default"):
    with connections[using].cursor() as cur:
        cur.execute(
            "SELECT set_config('app.role', %s, false), set_config('app.district_id', %s, false), "
            "set_config('app.user_id', %s, false)",
            [role or "", str(district_id or ""), str(user_id or "")],
        )


def get_db_context(using="default"):
    with connections[using].cursor() as cur:
        cur.execute(
            "SELECT current_setting('app.role', true), current_setting('app.district_id', true), "
            "current_setting('app.user_id', true)"
        )
        return cur.fetchone()


def clear_db_context(using="default"):
    set_db_context(ROLE_NONE, using=using)


def context_for_user(user):
    if not user or not user.is_authenticated:
        return ROLE_NONE, None, None
    return user.role, getattr(user, "district_id", None), user.pk


@contextmanager
def system_context(using="default"):
    """Run trusted server-side code (jobs, workflow steps) under the system role."""
    previous = get_db_context(using)
    set_db_context(ROLE_SYSTEM, using=using)
    try:
        yield
    finally:
        role, district, user = previous
        set_db_context(role or "", district or None, user or None, using=using)


@contextmanager
def user_context(user, using="default"):
    previous = get_db_context(using)
    set_db_context(*context_for_user(user), using=using)
    try:
        yield
    finally:
        role, district, uid = previous
        set_db_context(role or "", district or None, uid or None, using=using)
