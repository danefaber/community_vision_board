
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from .models import Category, Post, PostReport


class ModeratorReportingTests(TestCase):

    def setUp(self):
        self.category = Category.objects.create(
            name="T11 Moderator Test"
        )

        self.post = Post.objects.create(
            title="Moderator Test Post",
            description="Testing report moderation.",
            category=self.category,
            contact_email="test@example.com",
            status="approved",
        )

        self.report = PostReport.objects.create(
            post=self.post,
            reason="Spam",
            status="pending",
        )

        self.moderator = get_user_model().objects.create_user(
            username="test_moderator",
            password="temporary-test-password",
            is_staff=True,
        )

        self.moderator.groups.add(
            Group.objects.get(name="Moderators")
        )

        self.client.force_login(self.moderator)

        self.queue_url = reverse(
            "admin:board_postreport_changelist"
        )

    def action_data(self, action):
        return {
            "action": action,
            "_selected_action": [str(self.report.pk)],
            "select_across": "0",
        }

    def test_moderator_permissions(self):
        response = self.client.get(self.queue_url)
        self.assertEqual(response.status_code, 200)

        other_user = get_user_model().objects.create_user(
            username="unprivileged_staff",
            is_staff=True,
        )

        self.client.force_login(other_user)

        response = self.client.get(self.queue_url)
        self.assertEqual(response.status_code, 403)

    def test_dismiss_report(self):
        response = self.client.post(
            self.queue_url,
            self.action_data("dismiss_reports"),
        )

        self.assertEqual(response.status_code, 302)

        self.report.refresh_from_db()
        self.post.refresh_from_db()

        self.assertEqual(self.report.status, "dismissed")
        self.assertEqual(self.post.status, "approved")

    def test_hide_requires_confirmation(self):
        data = self.action_data("hide_reported_posts")

        response = self.client.post(self.queue_url, data)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "admin/board/postreport/confirm_hide.html",
        )

        self.report.refresh_from_db()
        self.post.refresh_from_db()

        self.assertEqual(self.report.status, "pending")
        self.assertEqual(self.post.status, "approved")

        data["confirm_hide"] = "yes"

        # Confirmation without a reason must fail.
        response = self.client.post(self.queue_url, data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A rejection reason is required.")

        self.report.refresh_from_db()
        self.post.refresh_from_db()

        self.assertEqual(self.report.status, "pending")
        self.assertEqual(self.post.status, "approved")

        # Confirmation with a valid reason must succeed.
        data["rejection_reason"] = "Post violates community guidelines."

        response = self.client.post(self.queue_url, data)

        self.assertEqual(response.status_code, 302)

        self.report.refresh_from_db()
        self.post.refresh_from_db()

        self.assertEqual(self.report.status, "reviewed")
        self.assertEqual(self.post.status, "rejected")
        self.assertEqual(
            self.post.rejection_reason,
            "Post violates community guidelines."
        )

    def test_completed_reports_cannot_be_reprocessed(self):
        for status in ("dismissed", "reviewed"):
            self.report.status = status
            self.report.save(update_fields=["status"])

            action = (
                "dismiss_reports"
                if status == "dismissed"
                else "hide_reported_posts"
            )

            response = self.client.post(
                self.queue_url,
                self.action_data(action),
            )

            self.assertEqual(response.status_code, 302)

            self.report.refresh_from_db()
            self.post.refresh_from_db()

            self.assertEqual(self.report.status, status)
            self.assertEqual(self.post.status, "approved")
    def test_report_links_to_associated_post(self):
        post_url = reverse(
            "admin:board_post_change",
            args=[self.post.pk],
        )

        response = self.client.get(self.queue_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{post_url}"')

    def test_post_links_to_associated_reports(self):
        posts_url = reverse("admin:board_post_changelist")

        reports_url = (
            f"{self.queue_url}?post__id__exact={self.post.pk}"
        )

        response = self.client.get(posts_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{reports_url}"')
        self.assertContains(response, "View Reports (1)")

    def test_reports_filtered_by_post(self):
        other_post = Post.objects.create(
            title="Unrelated Test Post",
            description="Testing report filtering.",
            category=self.category,
            contact_email="test@example.com",
            status="approved",
        )

        PostReport.objects.create(
            post=other_post,
            reason="Spam",
            status="pending",
        )

        response = self.client.get(
            self.queue_url,
            {"post__id__exact": self.post.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.post.title)
        self.assertNotContains(response, other_post.title)

        self.assertEqual(
            response.context["cl"].result_count,
            1,
        )