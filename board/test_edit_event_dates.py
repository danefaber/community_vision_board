from datetime import datetime

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Category, Event, Post


def aware(*args):
    return timezone.make_aware(datetime(*args))


class EditEventDateTests(TestCase):

    def setUp(self):
        self.client = Client(HTTP_HOST="127.0.0.1")
        self.category = Category.objects.create(name="Events")
        self.post = Post.objects.create(
            title="Fall Festival",
            description="Food and games",
            category=self.category,
            contact_email="poster@example.com",
            status="approved",
        )
        self.url = reverse("board:edit_post", kwargs={"token": self.post.edit_token})

    def form_data(self, **changes):
        data = {
            "title": self.post.title,
            "description": self.post.description,
            "category": self.category.pk,
            "location": self.post.location,
            "contact_name": self.post.contact_name,
            "contact_email": self.post.contact_email,
            "contact_method": self.post.contact_method,
            "contact_phone": self.post.contact_phone,
            "event_start": "",
            "event_end": "",
        }
        data.update(changes)
        return data

    def test_edit_page_shows_date_fields_prefilled(self):
        Event.objects.create(post=self.post, start_time=aware(2026, 12, 20, 18, 0))

        response = self.client.get(self.url)

        self.assertContains(response, 'name="event_start"')
        self.assertContains(response, 'value="2026-12-20T18:00"')

    def test_change_existing_event_date(self):
        Event.objects.create(post=self.post, start_time=aware(2026, 12, 20, 18, 0))

        response = self.client.post(self.url, self.form_data(
            event_start="2026-12-27T19:30",
        ))

        self.assertEqual(response.status_code, 302)
        self.post.refresh_from_db()
        self.assertEqual(self.post.event.start_time, aware(2026, 12, 27, 19, 30))
        self.assertEqual(self.post.status, "pending")

    def test_add_date_to_undated_post(self):
        self.client.post(self.url, self.form_data(
            event_start="2026-12-20T18:00",
            event_end="2026-12-20T21:00",
        ))

        event = Event.objects.get(post=self.post)
        self.assertEqual(event.start_time, aware(2026, 12, 20, 18, 0))
        self.assertEqual(event.end_time, aware(2026, 12, 20, 21, 0))

    def test_clearing_date_removes_event(self):
        Event.objects.create(post=self.post, start_time=aware(2026, 12, 20, 18, 0))

        self.client.post(self.url, self.form_data(title="Fall Festival (no date)"))

        self.assertFalse(Event.objects.filter(post=self.post).exists())

    def test_end_before_start_rejected(self):
        response = self.client.post(self.url, self.form_data(
            event_start="2026-12-20T18:00",
            event_end="2026-12-20T17:00",
        ))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The end date must be after the start date.")
        self.assertFalse(Event.objects.filter(post=self.post).exists())

    def test_unchanged_date_keeps_status(self):
        Event.objects.create(post=self.post, start_time=aware(2026, 12, 20, 18, 0))

        self.client.post(self.url, self.form_data(event_start="2026-12-20T18:00"))

        self.post.refresh_from_db()
        self.assertEqual(self.post.status, "approved")


class SubmitFormConflictWarningTests(TestCase):

    def test_submit_page_includes_conflict_warning(self):
        client = Client(HTTP_HOST="127.0.0.1")
        response = client.get(reverse("board:submit_post"))

        self.assertContains(response, 'id="conflict-warning"')
        self.assertContains(response, reverse("board:event_conflicts"))