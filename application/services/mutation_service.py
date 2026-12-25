"""Atomic state and audit writes for monitoring mutations."""
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from application.models.model_user import AuditLog


def finish(db, user, action, resource, *, metadata=None):
    """Persist state and audit together; never publish unaudited mutations."""
    try:
        db.flush()
        db.add(AuditLog(actor_username=user.username, actor_role=user.role, action=action,
                        resource_type=resource.__tablename__, resource_id=resource.id,
                        metadata_json=metadata or {}))
        db.commit()
        db.refresh(resource)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Conflicting state or duplicate resource") from exc
    except Exception:
        db.rollback()
        raise
    return resource.to_dict()


