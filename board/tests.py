from unittest import mock

from django.core import mail
from django.test import TestCase

from .models import Category, Post, Subscriber


def subscriber_alerts():
    """Emails sent to subscribers (they go out as BCC)."""
    return [m for m in mail.outbox if m.bcc]


def poster_emails():
    """Emails sent straight to the poster."""
    return [m for m in mail.outbox if m.to == ["organizer@example.com"]]


class ApprovalNotificationTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Volunteering")
        Subscriber.objects.create(email="active@example.com")
        Subscriber.objects.create(email="inactive@example.com", active=False)

    def make_post(self, **kwargs):
        return Post.objects.create(
            title="Park cleanup",
            description="Help clean up the city park.",
            category=self.category,
            contact_email="organizer@example.com",
            **kwargs,
        )

    def test_new_post_is_pending_and_sends_no_email(self):
        post = self.make_post()
        self.assertEqual(post.status, "pending")
        self.assertEqual(len(mail.outbox), 0)

    def test_approving_a_post_emails_active_subscribers(self):
        post = self.make_post()
        post.status = "approved"
        post.save()
        alerts = subscriber_alerts()
        self.assertEqual(len(alerts), 1)
        self.assertIn("Park cleanup", alerts[0].subject)
        self.assertEqual(alerts[0].bcc, ["active@example.com"])

    def test_inactive_subscribers_are_not_emailed(self):
        post = self.make_post()
        post.status = "approved"
        post.save()
        self.assertNotIn("inactive@example.com", subscriber_alerts()[0].bcc)

    def test_saving_an_approved_post_again_does_not_resend(self):
        post = self.make_post()
        post.status = "approved"
        post.save()
        sent = len(mail.outbox)
        post.title = "Park cleanup (updated)"
        post.save()
        self.assertEqual(len(mail.outbox), sent)

    def test_rejecting_a_post_does_not_email_subscribers(self):
        post = self.make_post()
        post.status = "rejected"
        post.save()
        self.assertEqual(subscriber_alerts(), [])

    def test_no_subscriber_alert_when_there_are_no_subscribers(self):
        Subscriber.objects.all().delete()
        post = self.make_post()
        post.status = "approved"
        post.save()
        self.assertEqual(subscriber_alerts(), [])


class PosterEmailTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Volunteering")

    def make_post(self, **kwargs):
        return Post.objects.create(
            title="Park cleanup",
            description="Help clean up the city park.",
            category=self.category,
            contact_email="organizer@example.com",
            **kwargs,
        )

    def test_poster_is_emailed_when_post_is_approved(self):
        post = self.make_post()
        post.status = "approved"
        post.save()
        emails = poster_emails()
        self.assertEqual(len(emails), 1)
        self.assertIn("live", emails[0].subject)
        self.assertIn("Park cleanup", emails[0].body)

    def test_poster_is_emailed_with_reason_when_post_is_rejected(self):
        post = self.make_post()
        post.status = "rejected"
        post.rejection_reason = "Please add a date and location."
        post.save()
        emails = poster_emails()
        self.assertEqual(len(emails), 1)
        self.assertIn("not approved", emails[0].subject)
        self.assertIn("Please add a date and location.", emails[0].body)

    def test_rejection_email_works_without_a_reason(self):
        post = self.make_post()
        post.status = "rejected"
        post.save()
        emails = poster_emails()
        self.assertEqual(len(emails), 1)
        self.assertNotIn("Reason:", emails[0].body)

    def test_reject_with_update_fields_like_the_admin_does(self):
        post = self.make_post()
        post.status = "rejected"
        post.rejection_reason = "Duplicate post."
        post.save(update_fields=["status", "rejection_reason"])
        self.assertIn("Duplicate post.", poster_emails()[0].body)

    def test_new_post_sends_no_status_email(self):
        self.make_post()
        self.assertEqual(poster_emails(), [])

    def test_saving_a_rejected_post_again_does_not_resend(self):
        post = self.make_post()
        post.status = "rejected"
        post.save()
        post.title = "Park cleanup!"
        post.save()
        self.assertEqual(len(poster_emails()), 1)

    def test_reapproving_after_an_edit_emails_again(self):
        post = self.make_post()
        post.status = "approved"
        post.save()
        post.status = "pending"  # edits go back to review
        post.save()
        post.status = "approved"
        post.save()
        self.assertEqual(len(poster_emails()), 2)

    def test_failed_email_is_logged_and_post_still_saves(self):
        post = self.make_post()
        post.status = "approved"
        with mock.patch(
            "django.core.mail.EmailMessage.send", side_effect=OSError("SMTP down")
        ), self.assertLogs("board.signals", level="ERROR") as logs:
            post.save()
        post.refresh_from_db()
        self.assertEqual(post.status, "approved")
        self.assertIn("Failed to send", logs.output[0])


class CategorySubscriptionTests(TestCase):
    def setUp(self):
        self.pets = Category.objects.create(name="Lost Pets")
        self.volunteering = Category.objects.create(name="Volunteering")

    def approve_post_in(self, category):
        post = Post.objects.create(
            title="New post",
            description="Details.",
            category=category,
            contact_email="organizer@example.com",
        )
        post.status = "approved"
        post.save()
        alerts = subscriber_alerts()
        return alerts[0].bcc if alerts else []

    def test_subscriber_gets_posts_in_their_category(self):
        sub = Subscriber.objects.create(email="pets@example.com")
        sub.categories.set([self.pets])
        self.assertEqual(self.approve_post_in(self.pets), ["pets@example.com"])

    def test_subscriber_does_not_get_other_categories(self):
        sub = Subscriber.objects.create(email="pets@example.com")
        sub.categories.set([self.pets])
        self.assertEqual(self.approve_post_in(self.volunteering), [])

    def test_subscriber_with_no_categories_gets_everything(self):
        Subscriber.objects.create(email="all@example.com")
        self.assertEqual(self.approve_post_in(self.volunteering), ["all@example.com"])

    def test_subscriber_with_several_categories_is_emailed_once(self):
        sub = Subscriber.objects.create(email="both@example.com")
        sub.categories.set([self.pets, self.volunteering])
        self.assertEqual(self.approve_post_in(self.pets), ["both@example.com"])

    def test_mixed_subscribers(self):
        Subscriber.objects.create(email="all@example.com")
        pets = Subscriber.objects.create(email="pets@example.com")
        pets.categories.set([self.pets])
        vol = Subscriber.objects.create(email="vol@example.com")
        vol.categories.set([self.volunteering])
        self.assertEqual(
            sorted(self.approve_post_in(self.pets)),
            ["all@example.com", "pets@example.com"],
        )