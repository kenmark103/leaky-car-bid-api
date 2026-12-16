from dataclasses import dataclass, field

from app.core.ids import new_uuid


@dataclass
class RequestContext:
    request_id: str = field(default_factory=new_uuid)
    actor_id: str | None = None
    actor_type: str = "system"
    actor_role: str | None = None
    ip: str | None = None
    user_agent: str | None = None
    reason: str | None = None
    approval_id: str | None = None
    session_id: str | None = None
    device_id: str | None = None

    def gucs(self) -> list[tuple[str, str]]:
        return [
            ("app.actor_id", self.actor_id or ""),
            ("app.actor_type", self.actor_type or "system"),
            ("app.actor_role", self.actor_role or ""),
            ("app.request_id", self.request_id or ""),
            ("app.ip", self.ip or ""),
            ("app.reason", self.reason or ""),
            ("app.approval_id", self.approval_id or ""),
        ]
