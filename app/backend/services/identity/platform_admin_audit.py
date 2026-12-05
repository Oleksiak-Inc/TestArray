from typing import Any

from sqlalchemy.orm import Session

from app.database.model.identity.platform_admin_audits import PlatformAdminAudits


def record_platform_admin_audit(
    db: Session,
    *,
    action: str,
    actor_user_id: int | None,
    target_user_id: int | None,
    before_state: dict[str, Any] | None,
    after_state: dict[str, Any] | None,
) -> None:
    db.add(
        PlatformAdminAudits(
            action=action,
            actor_user_id=actor_user_id,
            target_user_id=target_user_id,
            before_state=before_state,
            after_state=after_state,
        )
    )
