from __future__ import annotations

from datetime import datetime, timezone

from src.config import get_settings

STUDENT, TEACHER, SUPER_ADMIN, PARENT = "student", "teacher", "super_admin", "parent"
ROLE_LABELS = {STUDENT: "👨‍🎓 O'quvchi", TEACHER: "👨‍🏫 Ustoz", SUPER_ADMIN: "🛡 Super-admin", PARENT: "👪 Ota-ona"}


def effective_role(uid: int, user: dict | None) -> str:
    """super_admin bazada saqlanmaydi — har safar .env dagi SUPER_ADMIN_ID bilan solishtiriladi."""
    sid = get_settings().super_admin_id
    if sid and uid == sid:
        return SUPER_ADMIN
    user = user or {}
    if user.get("role") != TEACHER:
        # farzandi biriktirilgan va o'zi hech qaysi guruhda emas — ota-ona
        return PARENT if user.get("children") and not user.get("group_ids") else STUDENT
    until = user.get("teacher_until")
    if until and until <= datetime.now(timezone.utc):
        return STUDENT  # vaqtinchalik ustozlik muddati tugagan
    return TEACHER


def is_teacher(role: str) -> bool:
    return role in (TEACHER, SUPER_ADMIN)


def can_manage(uid: int, role: str, doc: dict | None) -> bool:
    """Test yoki guruhni boshqarish: egasi yoki super-admin."""
    return bool(doc) and (role == SUPER_ADMIN or doc.get("owner_id") == uid)


TEACHER_DURATIONS = {7: "⏳ 7 kunlik ustoz", 0: "♾ Umrbod ustoz"}  # 0 → umrbod
