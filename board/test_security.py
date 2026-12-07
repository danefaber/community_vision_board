from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import Category, Post, PostReport


class ModerationSecurityTests(TestCase):

    def setUp(self):
        self.category = Category.objects.create(
            name="Security Test Category"
        )

        self.post = Post.objects.create(
            title="Security Test Post",
            description="Testing moderation permissions.",
            category=self.category,
            contact_email="test@example.com",
            status="pending",
        )

        self.report = PostReport.objects.create(
            post=self.post,
            reason="Spam",
            status="pending",
        )

        self.staff = get_user_model().objects.create_user(
            username="readonly_staff",
            is_staff=True,
        )

        permissions = Permission.objects.filter(
            content_type__app_label="board",
            codename__in=[
                "view_post",
                "view_postreport",
            ],
        )

        self.staff.user_permissions.add(*permissions)
        self.client.force_login(self.staff)

    def test_readonly_staff_cannot_approve_posts(self):
        url = reverse("admin:board_post_changelist")

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(
            response,
            'value="approve_posts"',
        )

        self.client.post(
            url,
            {
                "action": "approve_posts",
                "_selected_action": [str(self.post.pk)],
                "select_across": "0",
                "index": "0",
            },
        )

        self.post.refresh_from_db()
        self.assertEqual(self.post.status, "pending")

    def test_readonly_staff_cannot_dismiss_reports(self):
        url = reverse("admin:board_postreport_changelist")

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(
            response,
            'value="dismiss_reports"',
        )

        self.client.post(
            url,
            {
                "action": "dismiss_reports",
                "_selected_action": [str(self.report.pk)],
                "select_across": "0",
                "index": "0",
            },
        )

        self.report.refresh_from_db()
        self.assertEqual(self.report.status, "pending")

    def test_moderator_setup_permissions(self):
        call_command("setup_moderators")
        call_command("setup_moderators")

        group = Group.objects.get(name="Moderators")

        actual_permissions = set(
            group.permissions.values_list(
                "content_type__app_label",
                "codename",
            )
        )

        expected_permissions = {
            ("board", "view_post"),
            ("board", "change_post"),
            ("board", "view_postreport"),
            ("board", "change_postreport"),
        }

        self.assertEqual(
            actual_permissions,
            expected_permissions,
        )