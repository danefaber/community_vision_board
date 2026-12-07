
from datetime import datetime
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Category, Post, Event


class EventSubmissionTests(TestCase):

    def setUp(self):
        self.category = Category.objects.create(name="Sports")

        self.data = {
            "title": "Basketball Event",
            "description": "Community basketball game",
            "category": self.category.id,
            "location": "Elmwood Park",
            "contact_name": "Neil",
            "contact_email": "test@example.com",
            "contact_method": "email",
            "g-recaptcha-response": "test-token",
        }

        self.url = reverse("board:submit_post")

    @patch("board.post_submission.verify_recaptcha", return_value=True)
    def test_post_with_event_date(self, mock_verify):
        self.data["event_start"] = "2027-01-15T14:00"
        self.data["event_end"] = "2027-01-15T16:00"

        response = self.client.post(self.url, self.data)

        self.assertRedirects(response, reverse("board:post_submitted"))

        post = Post.objects.get(title="Basketball Event")

        self.assertTrue(Event.objects.filter(post=post).exists())
        self.assertEqual(post.status, "pending")

    @patch("board.post_submission.verify_recaptcha", return_value=True)
    def test_post_without_event_date(self, mock_verify):
        self.data["no_date"] = "on"

        response = self.client.post(self.url, self.data)

        self.assertRedirects(response, reverse("board:post_submitted"))

        post = Post.objects.get(title="Basketball Event")

        self.assertFalse(Event.objects.filter(post=post).exists())

    def test_missing_date_selection(self):
        response = self.client.post(self.url, self.data)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(Post.objects.count(), 0)

    def test_both_date_options_selected(self):
        self.data["event_start"] = "2027-01-15T14:00"
        self.data["no_date"] = "on"

        response = self.client.post(self.url, self.data)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(Post.objects.count(), 0)

    def test_end_before_start(self):
        self.data["event_start"] = "2027-01-15T14:00"
        self.data["event_end"] = "2027-01-15T12:00"

        response = self.client.post(self.url, self.data)

        self.assertEqual(response.status_code, 200)
        self.assertIn("event_end", response.context["form"].errors)
        self.assertEqual(Post.objects.count(), 0)


class PostDetailTests(TestCase):

    def setUp(self):
        self.category = Category.objects.create(name="Sports")

        self.post = Post.objects.create(
            title="Basketball Event",
            description="Community basketball game",
            category=self.category,
            contact_email="test@example.com",
            status="approved",
        )

        self.url = reverse("board:post_detail", args=[self.post.id])

    def test_approved_post_detail(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.post.title)

    def test_pending_post_detail(self):
        self.post.status = "pending"
        self.post.save()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_rejected_post_detail(self):
        self.post.status = "rejected"
        self.post.save()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 404)

    def test_resolved_post_detail(self):
        self.post.is_resolved = True
        self.post.save()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)


class SearchTests(TestCase):

    def setUp(self):
        self.sports = Category.objects.create(name="Sports")
        self.community = Category.objects.create(name="Community")

        self.basketball = Post.objects.create(
            title="Basketball Event",
            description="Community basketball game",
            category=self.sports,
            location="Elmwood Park",
            contact_email="test@example.com",
            status="approved",
        )

        self.cleanup = Post.objects.create(
            title="Community Cleanup",
            description="Volunteer opportunity",
            category=self.community,
            location="Downtown Omaha",
            contact_email="test@example.com",
            status="approved",
        )

        Event.objects.create(
            post=self.basketball,
            start_time=timezone.make_aware(
                datetime(2027, 1, 15, 14, 0)
            ),
        )

        self.url = reverse("board:home")

    def test_keyword_search(self):
        response = self.client.get(self.url, {"q": "basketball"})

        self.assertEqual(
            list(response.context["posts"]),
            [self.basketball],
        )

    def test_category_filter(self):
        response = self.client.get(
            self.url,
            {"category": self.sports.id},
        )

        self.assertEqual(
            list(response.context["posts"]),
            [self.basketball],
        )

    def test_date_filter(self):
        response = self.client.get(
            self.url,
            {"date": "2027-01-15"},
        )

        self.assertEqual(
            list(response.context["posts"]),
            [self.basketball],
        )

    def test_location_filter(self):
        response = self.client.get(
            self.url,
            {"location": "Elmwood"},
        )

        self.assertEqual(
            list(response.context["posts"]),
            [self.basketball],
        )

    def test_combined_filters(self):
        response = self.client.get(
            self.url,
            {
                "q": "basketball",
                "category": self.sports.id,
                "date": "2027-01-15",
                "location": "Elmwood",
            },
        )

        self.assertEqual(
            list(response.context["posts"]),
            [self.basketball],
        )

    def test_no_results(self):
        response = self.client.get(
            self.url,
            {"q": "xyz123"},
        )

        self.assertEqual(len(response.context["posts"]), 0)
        self.assertContains(response, "No posts found.")
