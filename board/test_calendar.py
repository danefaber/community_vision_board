from datetime import datetime, timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Category, Event, Post


def local_dt(year, month, day, hour, minute=0):
    """A timezone-aware datetime in the site's local time (America/Chicago)."""
    return timezone.make_aware(datetime(year, month, day, hour, minute))


class CalendarTestData(TestCase):
    def setUp(self):
        self.volunteering = Category.objects.create(name="Volunteering")
        self.gatherings = Category.objects.create(name="Gatherings")

    def make_event(self, title, start, category=None, status="approved", **post_fields):
        post = Post.objects.create(
            title=title,
            description="Test description",
            category=category or self.volunteering,
            contact_email="test@example.com",
            status=status,
            **post_fields,
        )
        return Event.objects.create(post=post, start_time=start)


class EventConflictsTests(CalendarTestData):
    url = reverse("board:event_conflicts")

    def get_conflicts(self, params=None):
        response = self.client.get(self.url, params or {})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_returns_public_events_on_that_date_in_order(self):
        late = self.make_event("Movie Night", local_dt(2027, 3, 14, 19))
        early = self.make_event("Park Cleanup", local_dt(2027, 3, 14, 9, 30))

        data = self.get_conflicts({"date": "2027-03-14"})

        self.assertEqual(
            data,
            [
                {
                    "title": "Park Cleanup",
                    "time": "9:30 AM",
                    "url": reverse("board:post_detail", args=[early.post.id]),
                },
                {
                    "title": "Movie Night",
                    "time": "7:00 PM",
                    "url": reverse("board:post_detail", args=[late.post.id]),
                },
            ],
        )

    def test_uses_local_date_not_utc(self):
        # 11:30 PM in Chicago is already the next day in UTC.
        self.make_event("Late Show", local_dt(2027, 3, 14, 23, 30))

        self.assertEqual([e["title"] for e in self.get_conflicts({"date": "2027-03-14"})], ["Late Show"])
        self.assertEqual(self.get_conflicts({"date": "2027-03-15"}), [])

    def test_ignores_other_days(self):
        self.make_event("Day Before", local_dt(2027, 3, 13, 12))
        self.make_event("Day After", local_dt(2027, 3, 15, 0, 0))

        self.assertEqual(self.get_conflicts({"date": "2027-03-14"}), [])

    def test_ignores_posts_that_are_not_public(self):
        day = local_dt(2027, 3, 14, 12)
        self.make_event("Pending", day, status="pending")
        self.make_event("Rejected", day, status="rejected")
        self.make_event("Resolved", day, is_resolved=True)
        self.make_event("Expired", day, expires_at=timezone.now() - timedelta(days=1))

        self.assertEqual(self.get_conflicts({"date": "2027-03-14"}), [])

    def test_missing_date_returns_empty_list(self):
        self.make_event("Movie Night", local_dt(2027, 3, 14, 19))

        self.assertEqual(self.get_conflicts(), [])

    def test_invalid_date_returns_empty_list(self):
        self.make_event("Movie Night", local_dt(2027, 3, 14, 19))

        for bad in ["banana", "2027-13-40", "03/14/2027", ""]:
            with self.subTest(date=bad):
                self.assertEqual(self.get_conflicts({"date": bad}), [])


class CalendarEventsCategoryFilterTests(CalendarTestData):
    url = reverse("board:calendar_events")

    def setUp(self):
        super().setUp()
        self.make_event("Food Drive", local_dt(2027, 3, 14, 10), category=self.volunteering)
        self.make_event("Block Party", local_dt(2027, 3, 20, 17), category=self.gatherings)
        self.make_event("Pending Picnic", local_dt(2027, 3, 21, 12), category=self.gatherings, status="pending")

    def titles(self, params=None):
        response = self.client.get(self.url, params or {})
        self.assertEqual(response.status_code, 200)
        return sorted(item["title"] for item in response.json())

    def test_no_filter_returns_all_public_events(self):
        self.assertEqual(self.titles(), ["Block Party", "Food Drive"])

    def test_category_filter_returns_only_that_category(self):
        self.assertEqual(self.titles({"category": self.volunteering.id}), ["Food Drive"])
        self.assertEqual(self.titles({"category": self.gatherings.id}), ["Block Party"])

    def test_category_filter_still_hides_non_public_posts(self):
        self.assertNotIn("Pending Picnic", self.titles({"category": self.gatherings.id}))

    def test_invalid_category_is_ignored(self):
        self.assertEqual(self.titles({"category": "abc"}), ["Block Party", "Food Drive"])

    def test_calendar_page_lists_categories(self):
        response = self.client.get(reverse("board:calendar"))

        self.assertContains(response, "All categories")
        self.assertContains(response, "Volunteering")
        self.assertContains(response, "Gatherings")
