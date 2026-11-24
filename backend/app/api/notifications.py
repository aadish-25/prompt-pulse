from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.db import get_db
from app import models, schemas
from app.auth import get_current_user_optional, UserContext
from app.logger import logger

router = APIRouter()


@router.get("/notifications", response_model=list[schemas.NotificationOut])
def list_notifications(
    unread_only: bool = Query(False, description="Filter for unread notifications only"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Returns a list of notifications for the current authenticated or demo user."""
    query = db.query(models.Notification)
    if user.user_id:
        query = query.filter(
            or_(
                models.Notification.user_id == user.user_id,
                models.Notification.user_id.is_(None),
            )
        )
    else:
        query = query.filter(models.Notification.user_id.is_(None))

    if unread_only:
        query = query.filter(models.Notification.is_read.is_(False))

    notifications = (
        query.order_by(models.Notification.created_at.desc(), models.Notification.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return notifications


@router.post("/notifications", response_model=schemas.NotificationOut, status_code=status.HTTP_201_CREATED)
def create_notification(
    body: schemas.NotificationCreate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Creates a notification for the current user or system-wide (admin)."""
    if not user.is_admin and not user.user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to create notifications",
        )

    target_user_id = body.user_id if user.is_admin else user.user_id
    notification = models.Notification(
        user_id=target_user_id,
        title=body.title,
        message=body.message,
        category=body.category,
        link=body.link,
    )
    db.add(notification)
    db.commit()
    db.refresh(notification)
    return notification


@router.patch("/notifications/bulk-read")
def bulk_mark_read(
    body: schemas.NotificationBulkReadRequest | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Marks all (or specific) notifications for the current user as read."""
    if not user.is_admin and not user.user_id:
        return {
            "message": "Notifications marked as read",
            "updated_count": 0,
        }

    query = db.query(models.Notification)
    if not user.is_admin:
        query = query.filter(models.Notification.user_id == user.user_id)
    else:
        if not (body and body.notification_ids):
            if user.user_id:
                query = query.filter(
                    or_(
                        models.Notification.user_id == user.user_id,
                        models.Notification.user_id.is_(None),
                    )
                )
            else:
                query = query.filter(models.Notification.user_id.is_(None))

    if body and body.notification_ids:
        query = query.filter(models.Notification.id.in_(body.notification_ids))

    unread_notifications = query.filter(models.Notification.is_read.is_(False)).all()
    for notif in unread_notifications:
        notif.is_read = True

    db.commit()
    return {
        "message": "Notifications marked as read",
        "updated_count": len(unread_notifications),
    }


@router.patch("/notifications/{notification_id}", response_model=schemas.NotificationOut)
def update_notification(
    notification_id: int,
    body: schemas.NotificationUpdate | None = None,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Marks a single notification as read or unread."""
    notification = db.get(models.Notification, notification_id)
    if not notification:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

    if not user.is_admin:
        if notification.user_id is None or notification.user_id != user.user_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

    is_read = body.is_read if body is not None else True
    notification.is_read = is_read
    db.commit()
    db.refresh(notification)
    return notification


@router.patch("/notifications/{notification_id}/read", response_model=schemas.NotificationOut)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Marks a single notification as read."""
    return update_notification(
        notification_id=notification_id,
        body=schemas.NotificationUpdate(is_read=True),
        db=db,
        user=user,
    )


@router.delete("/notifications/{notification_id}")
def delete_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Deletes a notification."""
    notification = db.get(models.Notification, notification_id)
    if not notification:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

    if not user.is_admin:
        if notification.user_id is None or notification.user_id != user.user_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

    db.delete(notification)
    db.commit()
    return {"message": "Notification deleted", "id": notification_id}


@router.get("/notification-preferences", response_model=schemas.NotificationPreferenceOut)
def get_notification_preferences(
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Retrieves user notification preferences."""
    if user.user_id:
        pref = (
            db.query(models.NotificationPreference)
            .filter_by(user_id=user.user_id)
            .first()
        )
        if pref:
            return pref
        return schemas.NotificationPreferenceOut(user_id=user.user_id)
    return schemas.NotificationPreferenceOut(user_id=None)


@router.put("/notification-preferences", response_model=schemas.NotificationPreferenceOut)
def update_notification_preferences(
    body: schemas.NotificationPreferenceUpdate,
    db: Session = Depends(get_db),
    user: UserContext = Depends(get_current_user_optional),
):
    """Updates user notification preferences."""
    if user.user_id:
        pref = (
            db.query(models.NotificationPreference)
            .filter_by(user_id=user.user_id)
            .first()
        )
        if not pref:
            pref = models.NotificationPreference(user_id=user.user_id)
            db.add(pref)

        for field, value in body.model_dump(exclude_unset=True).items():
            if hasattr(pref, field) and value is not None:
                setattr(pref, field, value)

        db.commit()
        db.refresh(pref)
        return pref

    # Unauthenticated / Demo user fallback
    return schemas.NotificationPreferenceOut(
        user_id=None,
        email_enabled=body.email_enabled if body.email_enabled is not None else True,
        web_enabled=body.web_enabled if body.web_enabled is not None else True,
        frequency=body.frequency if body.frequency is not None else "immediate",
        batch_complete=body.batch_complete if body.batch_complete is not None else True,
        batch_failed=body.batch_failed if body.batch_failed is not None else True,
        visibility_change=body.visibility_change if body.visibility_change is not None else True,
    )
