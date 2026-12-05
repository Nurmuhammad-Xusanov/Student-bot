from __future__ import annotations

from src.config import get_settings

STUDENT, TEACHER, SUPER_ADMIN = "student", "teacher", "super_admin"
ROLE_LABELS = {STUDENT: "👨‍🎓 O'quvchi", TEACHER: "👨‍🏫 Ustoz", SUPER_ADMIN: "🛡 Super-admin"}


def effective_role(uid: int, user: dict | None) -> str:
    """super_admin bazada saqlanmaydi — har safar .env dagi SUPER_ADMIN_ID bilan solishtiriladi."""
    sid = get_settings().super_admin_id
    if sid and uid == sid:
        return SUPER_ADMIN
    role = (user or {}).get("role")
    return TEACHER if role == TEACHER else STUDENT


def is_teacher(role: str) -> bool:
    return role in (TEACHER, SUPER_ADMIN)


def can_manage(uid: int, role: str, doc: dict | None) -> bool:
    """Test yoki guruhni boshqarish: egasi yoki super-admin."""
    return bool(doc) and (role == SUPER_ADMIN or doc.get("owner_id") == uid)
