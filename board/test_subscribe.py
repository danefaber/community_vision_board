from django.core import mail
from django.test import TestCase
from django.urls import reverse

from .models import Category, Post, Subscriber


class SubscribeTests(TestCase):
    def test_page_loads(self):
        response = self.client.get(reverse("board:subscribe"))
        self.assertEqual(response.status_code, 200)

    def test_new_email_is_subscribed(self):
        response = self.client.post(
            reverse("board:subscribe"), {"email": "Resident@Example.com"}
        )
        self.assertRedirects(response, reverse("board:subscribed"))
        subscriber = Subscriber.objects.get()
        self.assertEqual(subscriber.email, "resident@example.com")
        self.assertTrue(subscriber.active)

    def test_subscribing_twice_does_not_duplicate(self):
        self.client.post(reverse("board:subscribe"), {"email": "a@example.com"})
        response = self.client.post(
            reverse("board:subscribe"), {"email": "a@example.com"}
        )
        self.assertRedirects(response, reverse("board:subscribed"))
        self.assertEqual(Subscriber.objects.count(), 1)

    def test_inactive_subscriber_is_reactivated(self):
        Subscriber.objects.create(email="b@example.com", active=False)
        self.client.post(reverse("board:subscribe"), {"email": "b@example.com"})
        self.assertTrue(Subscriber.objects.get(email="b@example.com").active)

    def test_invalid_email_shows_error(self):
        response = self.client.post(
            reverse("board:subscribe"), {"email": "not-an-email"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Subscriber.objects.count(), 0)

    def test_new_subscriber_gets_approval_emails(self):
        self.client.post(reverse("board:subscribe"), {"email": "c@example.com"})
        post = Post.objects.create(
            title="Lost Cat",
            description="Gray tabby.",
            category=Category.objects.create(name="Lost Pets"),
            contact_email="owner@example.com",
        )
        post.status = "approved"
        post.save()
        alerts = [m for m in mail.outbox if m.bcc]
        self.assertEqual(len(alerts), 1)
        self.assertIn("c@example.com", alerts[0].bcc)
        
    def test_page_shows_category_checkboxes(self):
        Category.objects.create(name="Lost Pets")
        response = self.client.get(reverse("board:subscribe"))
        self.assertContains(response, "Lost Pets")
        self.assertContains(response, 'type="checkbox"')

    def test_subscribing_with_categories_saves_them(self):
        pets = Category.objects.create(name="Lost Pets")
        Category.objects.create(name="Volunteering")
        self.client.post(
            reverse("board:subscribe"),
            {"email": "d@example.com", "categories": [pets.pk]},
        )
        subscriber = Subscriber.objects.get(email="d@example.com")
        self.assertEqual(list(subscriber.categories.all()), [pets])

    def test_subscribing_again_updates_categories(self):
        pets = Category.objects.create(name="Lost Pets")
        volunteering = Category.objects.create(name="Volunteering")
        self.client.post(
            reverse("board:subscribe"),
            {"email": "e@example.com", "categories": [pets.pk]},
        )
        self.client.post(
            reverse("board:subscribe"),
            {"email": "e@example.com", "categories": [volunteering.pk]},
        )
        subscriber = Subscriber.objects.get(email="e@example.com")
        self.assertEqual(list(subscriber.categories.all()), [volunteering])
        self.assertEqual(Subscriber.objects.count(), 1)

    def test_subscribing_with_no_categories_means_all(self):
        Category.objects.create(name="Lost Pets")
        self.client.post(reverse("board:subscribe"), {"email": "f@example.com"})
        subscriber = Subscriber.objects.get(email="f@example.com")
        self.assertEqual(subscriber.categories.count(), 0)