"""
Comprehensive API Integration Test Suite for PromptPulse Notifications & Preferences.
Covers Notification CRUD, single/bulk read mutations, preferences management,
and multi-tenant security boundaries.
"""
import uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import SessionLocal
from app import models

client = TestClient(app)


def _create_user_and_headers(prefix: str = "notif_user") -> tuple[str, dict]:
    uname = f"{prefix}_{uuid.uuid4().hex[:8]}"
    res = client.post("/api/auth/register", json={
        "username": uname,
        "email": f"{uname}@testpulse.io",
        "password": "Password@2026!"
    })
    token = res.json()["access_token"]
    return uname, {"Authorization": f"Bearer {token}"}


def _create_admin_headers() -> dict:
    from app.auth import ADMIN_USERNAME, create_access_token
    token = create_access_token({"sub": ADMIN_USERNAME, "role": "admin"})
    return {"Authorization": f"Bearer {token}"}


class TestNotificationCRUDAndReadFlow:
    """Verifies notification creation, listing, read status toggle, bulk read, and deletion."""

    def test_notification_creation_and_listing(self):
        _, headers = _create_user_and_headers("crud")

        # Create two notifications
        res1 = client.post("/api/notifications", json={
            "title": "Tracking Complete",
            "message": "Tracking cycle for Brand A finished successfully.",
            "category": "tracking",
            "link": "/runs"
        }, headers=headers)
        assert res1.status_code == 201
        data1 = res1.json()
        assert data1["title"] == "Tracking Complete"
        assert data1["category"] == "tracking"
        assert data1["is_read"] is False
        assert data1["read"] is False
        assert data1["type"] == "tracking"
        notif1_id = data1["id"]

        res2 = client.post("/api/notifications", json={
            "title": "New Citation Found",
            "message": "Brand A cited by techcrunch.com",
            "category": "citation"
        }, headers=headers)
        assert res2.status_code == 201
        notif2_id = res2.json()["id"]

        # List notifications via /api/notifications
        list_res = client.get("/api/notifications", headers=headers)
        assert list_res.status_code == 200
        items = list_res.json()
        ids = [item["id"] for item in items]
        assert notif1_id in ids
        assert notif2_id in ids

        # List notifications via /notifications (root route)
        root_res = client.get("/notifications", headers=headers)
        assert root_res.status_code == 200
        assert len(root_res.json()) >= 2

    def test_mark_single_notification_read_and_unread(self):
        _, headers = _create_user_and_headers("read_toggle")

        create_res = client.post("/api/notifications", json={
            "title": "Alert",
            "message": "Test alert for read status",
            "category": "system"
        }, headers=headers)
        notif_id = create_res.json()["id"]

        # Mark as read via PATCH /notifications/{id}
        patch_res = client.patch(f"/api/notifications/{notif_id}", json={"is_read": True}, headers=headers)
        assert patch_res.status_code == 200
        assert patch_res.json()["is_read"] is True
        assert patch_res.json()["read"] is True

        # Filter unread_only should now exclude this notification
        unread_res = client.get("/api/notifications?unread_only=true", headers=headers)
        assert unread_res.status_code == 200
        assert not any(n["id"] == notif_id for n in unread_res.json())

        # Toggle back to unread
        patch_unread = client.patch(f"/api/notifications/{notif_id}", json={"is_read": False}, headers=headers)
        assert patch_unread.status_code == 200
        assert patch_unread.json()["is_read"] is False

        # Mark read via /read sub-endpoint
        read_sub_res = client.patch(f"/api/notifications/{notif_id}/read", headers=headers)
        assert read_sub_res.status_code == 200
        assert read_sub_res.json()["is_read"] is True

    def test_bulk_mark_read(self):
        _, headers = _create_user_and_headers("bulk_read")

        # Create 3 notifications
        ids = []
        for i in range(3):
            r = client.post("/api/notifications", json={
                "title": f"Bulk Test {i}",
                "message": f"Message {i}",
                "category": "system"
            }, headers=headers)
            ids.append(r.json()["id"])

        # Bulk read specific 2 IDs
        bulk_res = client.patch("/api/notifications/bulk-read", json={
            "notification_ids": ids[:2]
        }, headers=headers)
        assert bulk_res.status_code == 200
        assert bulk_res.json()["updated_count"] == 2

        # 3rd is still unread
        unread_items = client.get("/api/notifications?unread_only=true", headers=headers).json()
        assert any(n["id"] == ids[2] for n in unread_items)
        assert not any(n["id"] == ids[0] for n in unread_items)

        # Bulk read all remaining
        bulk_all_res = client.patch("/api/notifications/bulk-read", json={}, headers=headers)
        assert bulk_all_res.status_code == 200
        assert bulk_all_res.json()["updated_count"] >= 1

        # Now 0 unread
        final_unread = client.get("/api/notifications?unread_only=true", headers=headers).json()
        user_unreads = [n for n in final_unread if n["id"] in ids]
        assert len(user_unreads) == 0

    def test_delete_notification(self):
        _, headers = _create_user_and_headers("delete_test")
        c_res = client.post("/api/notifications", json={
            "title": "To Delete",
            "message": "This will be deleted.",
            "category": "system"
        }, headers=headers)
        notif_id = c_res.json()["id"]

        del_res = client.delete(f"/api/notifications/{notif_id}", headers=headers)
        assert del_res.status_code == 200
        assert del_res.json()["id"] == notif_id

        # Subsequent delete -> 404
        del_again = client.delete(f"/api/notifications/{notif_id}", headers=headers)
        assert del_again.status_code == 404

        # Non-existent notification patch -> 404
        patch_missing = client.patch(f"/api/notifications/{notif_id}", json={"is_read": True}, headers=headers)
        assert patch_missing.status_code == 404


class TestNotificationPreferences:
    """Verifies notification preference retrieval and update."""

    def test_default_preferences(self):
        _, headers = _create_user_and_headers("pref_default")
        res = client.get("/api/notification-preferences", headers=headers)
        assert res.status_code == 200
        pref = res.json()
        assert pref["email_enabled"] is True
        assert pref["web_enabled"] is True
        assert pref["frequency"] == "immediate"

    def test_update_preferences(self):
        _, headers = _create_user_and_headers("pref_update")
        update_res = client.put("/api/notification-preferences", json={
            "email_enabled": False,
            "web_enabled": True,
            "frequency": "daily",
            "batch_complete": True,
            "batch_failed": False,
        }, headers=headers)
        assert update_res.status_code == 200
        updated = update_res.json()
        assert updated["email_enabled"] is False
        assert updated["frequency"] == "daily"
        assert updated["batch_failed"] is False

        # Verify persistence on subsequent GET
        get_res = client.get("/api/notification-preferences", headers=headers)
        assert get_res.status_code == 200
        persisted = get_res.json()
        assert persisted["email_enabled"] is False
        assert persisted["frequency"] == "daily"
        assert persisted["batch_failed"] is False

    def test_demo_user_preferences(self):
        # Without auth header, should still return preferences without error
        res = client.get("/api/notification-preferences")
        assert res.status_code == 200
        assert res.json()["frequency"] == "immediate"

        put_res = client.put("/api/notification-preferences", json={
            "email_enabled": False,
            "frequency": "weekly"
        })
        assert put_res.status_code == 200
        assert put_res.json()["frequency"] == "weekly"

    def test_update_preferences_invalid_frequency_max_length(self):
        """Invalid frequency string > 50 characters returns HTTP 422."""
        _, headers = _create_user_and_headers("pref_invalid_freq")
        too_long_frequency = "x" * 51
        res = client.put("/api/notification-preferences", json={
            "frequency": too_long_frequency,
        }, headers=headers)
        assert res.status_code == 422

        # Anonymous / demo call with > 50 characters also returns 422
        anon_res = client.put("/api/notification-preferences", json={
            "frequency": too_long_frequency,
        })
        assert anon_res.status_code == 422


class TestNotificationMultiTenantIsolation:
    """Verifies cross-tenant notification security and boundaries."""

    def test_cross_tenant_notification_access_forbidden(self):
        _, h_alice = _create_user_and_headers("alice_notif")
        _, h_bob = _create_user_and_headers("bob_notif")

        # Alice creates a notification
        a_res = client.post("/api/notifications", json={
            "title": "Alice Confidential Notice",
            "message": "Only Alice should see this.",
            "category": "system"
        }, headers=h_alice)
        notif_id = a_res.json()["id"]

        # Bob lists notifications -> should NOT contain Alice's notification
        bob_list = client.get("/api/notifications", headers=h_bob).json()
        assert not any(n["id"] == notif_id for n in bob_list)

        # Bob attempts to patch Alice's notification -> 404
        patch_attack = client.patch(f"/api/notifications/{notif_id}", json={"is_read": True}, headers=h_bob)
        assert patch_attack.status_code == 404

        # Bob attempts to delete Alice's notification -> 404
        del_attack = client.delete(f"/api/notifications/{notif_id}", headers=h_bob)
        assert del_attack.status_code == 404


class TestSystemNotificationAuthorizationGuards:
    """Verifies authorization guards for system/broadcast notifications and creation."""

    def test_unauthenticated_notification_creation_rejected_401(self):
        """Unauthenticated caller POST /api/notifications returns 401."""
        res = client.post("/api/notifications", json={
            "title": "Anonymous Notice",
            "message": "Attempting unauthenticated notification creation.",
            "category": "system",
        })
        assert res.status_code == 401
        assert "Authentication required to create notifications" in res.json()["detail"]

    def test_admin_can_create_broadcast_notification(self):
        """Only administrators can create broadcast notifications with user_id = None."""
        admin_headers = _create_admin_headers()
        res = client.post("/api/notifications", json={
            "title": "System Broadcast",
            "message": "Scheduled maintenance at midnight.",
            "category": "system",
            "user_id": None,
        }, headers=admin_headers)
        assert res.status_code == 201
        data = res.json()
        assert data["user_id"] is None
        assert data["title"] == "System Broadcast"

    def test_regular_user_cannot_create_broadcast_notification(self):
        """For regular users, target_user_id is forced to user.user_id even if user_id=None."""
        _, headers = _create_user_and_headers("regular_creator")
        res = client.post("/api/notifications", json={
            "title": "User Notification",
            "message": "My personal notification.",
            "category": "user",
            "user_id": None,
        }, headers=headers)
        assert res.status_code == 201
        data = res.json()
        assert data["user_id"] is not None
        assert isinstance(data["user_id"], int)

    def test_non_admin_cannot_mutate_or_delete_system_notification(self):
        """Non-admin and anonymous callers cannot mutate or delete system notifications (user_id is None)."""
        admin_headers = _create_admin_headers()
        _, user_headers = _create_user_and_headers("non_admin_user")

        # Admin creates broadcast notification
        sys_res = client.post("/api/notifications", json={
            "title": "System Protected Alert",
            "message": "Critical system announcement.",
            "category": "system",
        }, headers=admin_headers)
        assert sys_res.status_code == 201
        sys_id = sys_res.json()["id"]
        assert sys_res.json()["user_id"] is None

        # Regular user attempts PATCH -> 404
        patch_res = client.patch(f"/api/notifications/{sys_id}", json={"is_read": True}, headers=user_headers)
        assert patch_res.status_code == 404

        # Regular user attempts PATCH /read -> 404
        read_res = client.patch(f"/api/notifications/{sys_id}/read", headers=user_headers)
        assert read_res.status_code == 404

        # Regular user attempts DELETE -> 404
        del_res = client.delete(f"/api/notifications/{sys_id}", headers=user_headers)
        assert del_res.status_code == 404

        # Anonymous caller attempts PATCH -> 404
        anon_patch = client.patch(f"/api/notifications/{sys_id}", json={"is_read": True})
        assert anon_patch.status_code == 404

        # Anonymous caller attempts PATCH /read -> 404
        anon_read = client.patch(f"/api/notifications/{sys_id}/read")
        assert anon_read.status_code == 404

        # Anonymous caller attempts DELETE -> 404
        anon_del = client.delete(f"/api/notifications/{sys_id}")
        assert anon_del.status_code == 404

    def test_admin_can_mutate_and_delete_system_notification(self):
        """Admin user can update, mark read, and delete system notifications."""
        admin_headers = _create_admin_headers()

        # Admin creates broadcast notification
        sys_res = client.post("/api/notifications", json={
            "title": "Admin Notice to Delete",
            "message": "Temporary system message.",
            "category": "system",
        }, headers=admin_headers)
        assert sys_res.status_code == 201
        sys_id = sys_res.json()["id"]

        # Admin marks as read
        patch_res = client.patch(f"/api/notifications/{sys_id}", json={"is_read": True}, headers=admin_headers)
        assert patch_res.status_code == 200
        assert patch_res.json()["is_read"] is True

        # Admin deletes system notification
        del_res = client.delete(f"/api/notifications/{sys_id}", headers=admin_headers)
        assert del_res.status_code == 200
        assert del_res.json()["id"] == sys_id

        # Subsequent delete returns 404
        del_again = client.delete(f"/api/notifications/{sys_id}", headers=admin_headers)
        assert del_again.status_code == 404

    def test_regular_user_can_manage_own_notifications(self):
        """Regular user can create, update, and delete their own notifications."""
        _, headers = _create_user_and_headers("own_notif_user")

        create_res = client.post("/api/notifications", json={
            "title": "Own Task Complete",
            "message": "Task completed successfully.",
            "category": "tasks",
        }, headers=headers)
        assert create_res.status_code == 201
        notif_id = create_res.json()["id"]

        # Mark as read
        read_res = client.patch(f"/api/notifications/{notif_id}/read", headers=headers)
        assert read_res.status_code == 200
        assert read_res.json()["is_read"] is True

        # Delete own notification
        del_res = client.delete(f"/api/notifications/{notif_id}", headers=headers)
        assert del_res.status_code == 200
        assert del_res.json()["id"] == notif_id

        # Subsequent delete returns 404
        del_missing = client.delete(f"/api/notifications/{notif_id}", headers=headers)
        assert del_missing.status_code == 404

    def test_anonymous_bulk_read_does_not_mutate_broadcast_notifications(self):
        """Anonymous calling PATCH /api/notifications/bulk-read returns updated_count: 0
        and does NOT change is_read of broadcast notices (user_id is None)."""
        admin_headers = _create_admin_headers()
        res = client.post("/api/notifications", json={
            "title": "Anon Protected Broadcast",
            "message": "Broadcast notice that anonymous cannot mark read.",
            "category": "system",
            "user_id": None,
        }, headers=admin_headers)
        assert res.status_code == 201
        sys_id = res.json()["id"]

        # 1. Anonymous caller calls bulk-read targeting the broadcast ID
        anon_res1 = client.patch("/api/notifications/bulk-read", json={
            "notification_ids": [sys_id]
        })
        assert anon_res1.status_code == 200
        assert anon_res1.json()["updated_count"] == 0

        # Verify DB directly: is_read MUST be False
        db = SessionLocal()
        try:
            notif = db.get(models.Notification, sys_id)
            assert notif.is_read is False
        finally:
            db.close()

        # 2. Anonymous caller calls bulk-read with {} ("mark all read")
        anon_res2 = client.patch("/api/notifications/bulk-read", json={})
        assert anon_res2.status_code == 200
        assert anon_res2.json()["updated_count"] == 0

        # Verify DB directly: is_read MUST remain False
        db = SessionLocal()
        try:
            notif = db.get(models.Notification, sys_id)
            assert notif.is_read is False
        finally:
            db.close()

    def test_regular_user_bulk_read_does_not_mutate_broadcast_notifications(self):
        """Regular user calling PATCH /api/notifications/bulk-read (either with {} or targeting
        a broadcast ID) does NOT mutate broadcast notices (user_id is None) in the DB."""
        admin_headers = _create_admin_headers()
        _, user_headers = _create_user_and_headers("reg_bulk_tester")

        # Admin creates broadcast notification
        sys_res = client.post("/api/notifications", json={
            "title": "System Broadcast for User Test",
            "message": "Broadcast notice that regular users cannot bulk-mark read.",
            "category": "system",
            "user_id": None,
        }, headers=admin_headers)
        assert sys_res.status_code == 201
        sys_id = sys_res.json()["id"]

        # Regular user creates own notification
        user_res = client.post("/api/notifications", json={
            "title": "User Personal Notice",
            "message": "Personal notice for regular user.",
            "category": "user",
        }, headers=user_headers)
        assert user_res.status_code == 201
        user_notif_id = user_res.json()["id"]

        # 1. Regular user calls bulk-read targeting the broadcast ID
        target_res = client.patch("/api/notifications/bulk-read", json={
            "notification_ids": [sys_id]
        }, headers=user_headers)
        assert target_res.status_code == 200
        assert target_res.json()["updated_count"] == 0

        # Broadcast notice in DB must still be unread
        db = SessionLocal()
        try:
            notif = db.get(models.Notification, sys_id)
            assert notif.is_read is False
        finally:
            db.close()

        # 2. Regular user calls bulk-read with {} ("mark all read")
        all_res = client.patch("/api/notifications/bulk-read", json={}, headers=user_headers)
        assert all_res.status_code == 200
        assert all_res.json()["updated_count"] == 1  # only user's personal notice marked read

        db = SessionLocal()
        try:
            # Broadcast notification in DB MUST still be is_read == False
            sys_notif = db.get(models.Notification, sys_id)
            assert sys_notif.is_read is False

            # User personal notice in DB MUST be is_read == True
            user_notif = db.get(models.Notification, user_notif_id)
            assert user_notif.is_read is True
        finally:
            db.close()

    def test_admin_can_mark_broadcast_notices_as_read_via_bulk_read(self):
        """Admin can mark broadcast notices as read via bulk-read."""
        admin_headers = _create_admin_headers()

        # Admin creates 2 broadcast notifications
        r1 = client.post("/api/notifications", json={
            "title": "Admin Broadcast 1",
            "message": "Notice 1",
            "category": "system",
            "user_id": None,
        }, headers=admin_headers)
        assert r1.status_code == 201
        id1 = r1.json()["id"]

        r2 = client.post("/api/notifications", json={
            "title": "Admin Broadcast 2",
            "message": "Notice 2",
            "category": "system",
            "user_id": None,
        }, headers=admin_headers)
        assert r2.status_code == 201
        id2 = r2.json()["id"]

        # Admin marks id1 via specific notification_ids
        bulk_specific = client.patch("/api/notifications/bulk-read", json={
            "notification_ids": [id1]
        }, headers=admin_headers)
        assert bulk_specific.status_code == 200
        assert bulk_specific.json()["updated_count"] == 1

        db = SessionLocal()
        try:
            assert db.get(models.Notification, id1).is_read is True
            assert db.get(models.Notification, id2).is_read is False
        finally:
            db.close()

        # Admin marks remaining broadcast notices via bulk-read with {}
        bulk_all = client.patch("/api/notifications/bulk-read", json={}, headers=admin_headers)
        assert bulk_all.status_code == 200
        assert bulk_all.json()["updated_count"] >= 1

        db = SessionLocal()
        try:
            assert db.get(models.Notification, id2).is_read is True
        finally:
            db.close()

