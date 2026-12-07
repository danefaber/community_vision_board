from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse
from datetime import timedelta
from django.utils import timezone

from .models import (
    Category,
    Post,
    PostReport,
    ReportSubmissionRecord,
)


class PostReportingTests(TestCase):

    def setUp(self):
        self.category = Category.objects.create(
            name="T11 Test Category"
        )

        self.post = Post.objects.create(
            title="T11 Automated Test Post",
            description="Testing the reporting system.",
            category=self.category,
            contact_email="test@example.com",
            status="approved",
        )

    @patch("board.views.verify_recaptcha", return_value=True)
    def test_report_approved_post(self, mock_captcha):
        url = reverse("board:report_post", args=[self.post.pk])

        response = self.client.post(
            url,
            {
                "reason": "Spam",
                "details": "Automated test report",
                "g-recaptcha-response": "test-token",
            },
            HTTP_HOST="127.0.0.1",
        )

        self.assertEqual(response.status_code, 302)

        report = PostReport.objects.get(post=self.post)

        self.assertEqual(report.reason, "Spam")
        self.assertEqual(report.status, "pending")

        self.post.refresh_from_db()
        self.assertEqual(self.post.status, "approved")

    def test_cannot_report_unapproved_posts(self):
        url = reverse("board:report_post", args=[self.post.pk])

        for status in ("pending", "rejected"):
            self.post.status = status
            self.post.save(update_fields=["status"])

            response = self.client.post(
                url,
                {"reason": "Spam"},
                HTTP_HOST="127.0.0.1",
            )

            self.assertEqual(response.status_code, 404)

        self.assertEqual(PostReport.objects.count(), 0)
    @patch("board.views.verify_recaptcha", return_value=False)
    def test_report_requires_captcha(self, mock_captcha):
        url = reverse("board:report_post", args=[self.post.pk])

        response = self.client.post(
            url,
            {
                "reason": "Spam",
                "details": "Report without valid CAPTCHA",
            },
            HTTP_HOST="127.0.0.1",
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please complete the CAPTCHA.")
        self.assertEqual(PostReport.objects.count(), 0)
    @patch("board.views.verify_recaptcha", return_value=True)
    def test_report_rate_limit(self, mock_captcha):
        url = reverse("board:report_post", args=[self.post.pk])

        for i in range(5):
            response = self.client.post(
                url,
                {
                    "reason": "Spam",
                    "details": f"Test report {i + 1}",
                    "g-recaptcha-response": "test-token",
                },
                HTTP_HOST="127.0.0.1",
                REMOTE_ADDR="192.0.2.1",
            )

            self.assertEqual(response.status_code, 302)

        response = self.client.post(
            url,
            {
                "reason": "Spam",
                "details": "Sixth report",
                "g-recaptcha-response": "test-token",
            },
            HTTP_HOST="127.0.0.1",
            REMOTE_ADDR="192.0.2.1",
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "limit of 5 reports per hour")
        self.assertEqual(PostReport.objects.count(), 5)
        self.assertEqual(ReportSubmissionRecord.objects.count(), 5)

    @patch("board.views.verify_recaptcha", return_value=True)
    def test_report_rate_limit_separate_ips(self, mock_captcha):
        url = reverse("board:report_post", args=[self.post.pk])

        for i in range(5):
            response = self.client.post(
                url,
                {
                    "reason": "Spam",
                    "g-recaptcha-response": "test-token",
                },
                HTTP_HOST="127.0.0.1",
                REMOTE_ADDR="192.0.2.1",
            )

            self.assertEqual(response.status_code, 302)

        response = self.client.post(
            url,
            {
                "reason": "Spam",
                "g-recaptcha-response": "test-token",
            },
            HTTP_HOST="127.0.0.1",
            REMOTE_ADDR="192.0.2.2",
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(PostReport.objects.count(), 6)
        self.assertEqual(ReportSubmissionRecord.objects.count(), 6)

    @patch("board.views.verify_recaptcha", return_value=False)
    def test_failed_captcha_does_not_count(self, mock_captcha):
        url = reverse("board:report_post", args=[self.post.pk])

        response = self.client.post(
            url,
            {"reason": "Spam"},
            HTTP_HOST="127.0.0.1",
            REMOTE_ADDR="192.0.2.1",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(PostReport.objects.count(), 0)
        self.assertEqual(ReportSubmissionRecord.objects.count(), 0)

    @patch("board.views.verify_recaptcha", return_value=True)
    def test_report_rate_limit_expires(self, mock_captcha):
        url = reverse("board:report_post", args=[self.post.pk])

        for i in range(5):
            response = self.client.post(
                url,
                {
                    "reason": "Spam",
                    "g-recaptcha-response": "test-token",
                },
                HTTP_HOST="127.0.0.1",
                REMOTE_ADDR="192.0.2.1",
            )

            self.assertEqual(response.status_code, 302)

        ReportSubmissionRecord.objects.all().update(
            created_at=timezone.now() - timedelta(hours=2)
        )

        response = self.client.post(
            url,
            {
                "reason": "Spam",
                "g-recaptcha-response": "test-token",
            },
            HTTP_HOST="127.0.0.1",
            REMOTE_ADDR="192.0.2.1",
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(PostReport.objects.count(), 6)
        self.assertEqual(ReportSubmissionRecord.objects.count(), 6)