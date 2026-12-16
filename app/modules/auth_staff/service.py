from app.core.deps import TxHandle


def _staff_profile(row: dict, roles: list[str], perms: list[str]) -> dict:
    return {
        "id": row["id"], "full_name": row["full_name"], "email": row["email"], "mobile_e164": row["mobile_e164"],
        "status": row["status"], "mfa_enabled": row["mfa_enabled"], "roles": roles, "permissions": perms,
        "last_active_at": row.get("last_active_at"), "activated_at": row.get("activated_at"),
        "row_version": row.get("row_version"),
    }


async def me(handle: TxHandle) -> dict:
    return _staff_profile(handle.staff, handle.staff["roles"], sorted(handle.staff["permissions"]))
