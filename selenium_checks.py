import os
import secrets
from io import StringIO
from unittest.mock import patch
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from board.models import Category, Event, Post, PostReport


# Django imports this module during discovery, before it creates test databases.
if settings.SETTINGS_MODULE != "config.test_settings":
    raise ImproperlyConfigured("Run Selenium with --settings=config.test_settings.")


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    RECAPTCHA_SITE_KEY="",
    RECAPTCHA_SECRET_KEY="",
)
class CommunityBoardBrowserTests(StaticLiveServerTestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Browser Test Events")

        options = webdriver.ChromeOptions()
        if os.environ.get("SELENIUM_HEADLESS", "1") != "0":
            options.add_argument("--headless")
        options.add_argument("--window-size=1440,1000")
        options.add_argument("--disable-background-networking")
        self.browser = webdriver.Chrome(options=options)
        self.addCleanup(self.browser.quit)
        self.browser.set_page_load_timeout(30)
        self.wait = WebDriverWait(self.browser, 10)

    def make_post(self, title, status="approved", category=None, **fields):
        return Post.objects.create(
            title=title,
            description="A community announcement created for this test.",
            category=category if category is not None else self.category,
            contact_email="poster@example.invalid",
            status=status,
            **fields,
        )

    def open_page(self, route, *args):
        self.browser.get(self.live_server_url + reverse(route, args=args))

    def visible(self, selector):
        return self.wait.until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, selector))
        )

    def click(self, selector):
        self.wait.until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
        ).click()

    def click_route(self, route, *args, scope=""):
        path = reverse(route, args=args)
        self.click(f'{scope} a[href="{path}"]'.strip())

    def login(self, valid=True):
        # A live-server test flushes auth tables between tests.
        call_command("setup_moderators", stdout=StringIO())
        password = secrets.token_urlsafe(24)
        moderator = get_user_model().objects.create_user(
            username="browser_moderator",
            password=password,
            is_staff=True,
        )
        moderator.groups.add(Group.objects.get(name="Moderators"))

        self.open_page("admin:login")
        self.visible("#id_username").send_keys(moderator.username)
        self.visible("#id_password").send_keys(
            password if valid else "incorrect-test-password"
        )
        self.click('#login-form input[type="submit"]')
        if valid:
            self.wait.until(EC.url_to_be(self.live_server_url + reverse("admin:index")))
            self.visible("#user-tools")

    def post_action(self, post, action):
        self.open_page("admin:board_post_changelist")
        self.click(f'input[name="_selected_action"][value="{post.pk}"]')
        Select(self.visible('#changelist-form select[name="action"]')).select_by_value(
            action
        )
        self.click('#changelist-form button[name="index"]')

    def public_titles(self):
        self.visible("main h1")
        return {
            heading.text
            for heading in self.browser.find_elements(By.CSS_SELECTOR, "main h3")
        }

    def test_01_homepage_shows_community_content(self):
        post = self.make_post("Neighborhood Cleanup")
        self.open_page("board:home")

        self.assertEqual(self.browser.title, "Home | Community Vision Board")
        self.assertEqual(self.visible("main h1").text, "Welcome to Your Community Board")
        self.assertIn(post.title, self.public_titles())
        self.assertEqual(self.visible("nav .brand").text, "Community Vision Board")

    def test_02_category_shows_only_active_approved_posts_in_that_category(self):
        active = self.make_post("Open Garden Day")
        self.make_post("Pending Garden Day", status="pending")
        self.make_post("Rejected Garden Day", status="rejected")
        self.make_post("Expired Garden Day", expires_at=timezone.now())
        self.make_post("Resolved Garden Day", is_resolved=True)
        other_category = Category.objects.create(name="Browser Test Jobs")
        self.make_post("Library Help Wanted", category=other_category)

        self.open_page("board:home")
        self.click_route("board:category_posts", self.category.pk, scope="main")
        self.assertEqual(self.visible("main h1").text, self.category.name)
        self.assertEqual(self.public_titles(), {active.title})

    def test_03_invalid_moderator_login_is_rejected(self):
        self.login(valid=False)

        self.assertIn(
            "Please enter the correct username and password",
            self.visible("p.errornote").text,
        )
        self.assertEqual(urlsplit(self.browser.current_url).path, reverse("admin:login"))
        self.visible("#login-form")

    def test_04_valid_moderator_login_opens_admin(self):
        self.login()

        posts_path = reverse("admin:board_post_changelist")
        reports_path = reverse("admin:board_postreport_changelist")
        self.visible(f'#content-main a[href="{posts_path}"]')
        self.visible(f'#content-main a[href="{reports_path}"]')

    def test_05_moderator_approval_makes_a_post_public(self):
        post = self.make_post("Community Repair Workshop", status="pending")
        self.open_page("board:home")
        self.assertNotIn(post.title, self.public_titles())

        self.login()
        self.post_action(post, "approve_posts")
        self.assertIn("1 pending post(s) approved.", self.visible(".messagelist").text)
        post.refresh_from_db()
        self.assertEqual(post.status, "approved")

        self.browser.delete_all_cookies()
        self.open_page("board:home")
        self.assertIn(post.title, self.public_titles())

    def test_06_rejection_requires_a_reason_and_shows_feedback(self):
        post = self.make_post("Incomplete Event Announcement", status="pending")
        reason = "Please include a location for the event."
        self.login()
        self.post_action(post, "reject_posts")

        reason_field = self.visible("#rejection_reason")
        self.assertTrue(reason_field.get_property("required"))
        # Whitespace passes the browser's required check but fails server validation.
        reason_field.send_keys("   ")
        self.click("button.default")
        self.assertIn("A rejection reason is required.", self.visible("p.errornote").text)
        post.refresh_from_db()
        self.assertEqual(post.status, "pending")

        self.visible("#rejection_reason").send_keys(reason)
        self.click("button.default")
        self.assertIn("1 post(s) rejected.", self.visible(".messagelist").text)
        post.refresh_from_db()
        self.assertEqual((post.status, post.rejection_reason), ("rejected", reason))

        self.browser.delete_all_cookies()
        self.open_page("board:edit_post", post.edit_token)
        self.assertEqual(self.visible("h3").text, "Your post was rejected.")
        self.assertIn(reason, self.visible("body").text)

    def test_07_private_edit_returns_an_approved_post_to_review(self):
        post = self.make_post("Original Workshop Title")
        new_title = "Updated Workshop Title"
        self.open_page("board:home")
        self.assertIn(post.title, self.public_titles())

        self.open_page("board:edit_post", post.edit_token)
        title_field = self.visible("#id_title")
        self.assertEqual(title_field.get_property("value"), post.title)
        title_field.clear()
        title_field.send_keys(new_title)
        self.click('form:not([action]) button[type="submit"]')
        self.wait.until(
            EC.text_to_be_present_in_element(
                (By.TAG_NAME, "body"),
                "Your changes were saved and sent for moderator review.",
            )
        )
        post.refresh_from_db()
        self.assertEqual((post.title, post.status), (new_title, "pending"))

        self.open_page("board:home")
        self.assertFalse({"Original Workshop Title", new_title} & self.public_titles())

    def test_08_report_requires_verification_and_saves_a_pending_report(self):
        post = self.make_post("Announcement to Report")
        details = "This announcement duplicates another one."
        # The template loads this script even when the site key is empty.
        self.browser.execute_cdp_cmd("Network.enable", {})
        self.browser.execute_cdp_cmd(
            "Network.setBlockedURLs",
            {"urls": ["https://www.google.com/recaptcha/*"]},
        )

        self.open_page("board:home")
        self.click_route("board:report_post", post.pk, scope="main")
        self.assertEqual(self.visible("main h2").text, post.title)

        with patch("board.views.verify_recaptcha", side_effect=(False, True)) as verify:
            Select(self.visible("#id_reason")).select_by_value("Duplicate post")
            self.visible("#id_details").send_keys(details)
            self.click('main button[type="submit"]')
            self.assertIn(
                "Please complete the CAPTCHA.", self.visible(".errorlist").text
            )
            self.assertFalse(PostReport.objects.filter(post=post).exists())

            self.click('main button[type="submit"]')
            self.assertIn(
                "Your report was submitted for moderator review.",
                self.visible(".messages .message").text,
            )
            self.assertEqual(verify.call_count, 2)

        report = PostReport.objects.get(post=post)
        self.assertEqual(
            (report.reason, report.details, report.status),
            ("Duplicate post", details, "pending"),
        )

    def test_09_moderator_can_navigate_posts_and_filter_reports(self):
        post = self.make_post("First Reported Announcement")
        other = self.make_post("Second Reported Announcement")
        PostReport.objects.create(post=post, reason="Spam")
        PostReport.objects.create(post=other, reason="Other")
        self.login()
        self.click_route("admin:board_post_changelist", scope="#content-main")
        self.click_route("admin:board_postreport_changelist", scope="#nav-sidebar")
        reports = self.visible("#result_list").text
        self.assertIn(post.title, reports)
        self.assertIn(other.title, reports)

        self.click_route("admin:board_post_changelist", scope="#nav-sidebar")
        reports_path = reverse("admin:board_postreport_changelist")
        filter_path = f"{reports_path}?post__id__exact={post.pk}"
        self.click(f'#result_list a[href="{filter_path}"]')
        self.wait.until(EC.url_to_be(self.live_server_url + filter_path))
        reports = self.visible("#result_list").text
        self.assertIn(post.title, reports)
        self.assertNotIn(other.title, reports)
        self.click_route("admin:board_post_change", post.pk, scope="#result_list")
        self.assertEqual(self.visible("#id_title").get_property("value"), post.title)

    def test_10_resolved_event_moves_from_active_listings_to_completed(self):
        post = self.make_post("Neighborhood Tree Planting")
        Event.objects.create(post=post, start_time=timezone.now())
        self.open_page("board:home")
        self.assertIn(post.title, self.public_titles())
        self.click_route("board:category_posts", self.category.pk, scope="main")
        self.assertIn(post.title, self.public_titles())

        self.open_page("board:edit_post", post.edit_token)
        resolve_path = reverse("board:resolve_post", args=[post.edit_token])
        self.click(f'form[action="{resolve_path}"] button[type="submit"]')
        self.assertIn("Your post has been marked as resolved.", self.visible("body").text)
        post.refresh_from_db()
        self.assertTrue(post.is_resolved)
        self.assertIsNotNone(post.resolved_at)

        self.open_page("board:home")
        self.assertNotIn(post.title, self.public_titles())
        self.click_route("board:category_posts", self.category.pk, scope="main")
        self.assertNotIn(post.title, self.public_titles())
        self.click_route("board:completed_events", scope="nav")
        self.assertEqual(self.visible("main h1").text, "Completed Events")
        completed = self.visible("main section:first-of-type")
        self.assertIn("Completed Community Events", completed.text)
        self.assertIn(post.title, completed.text)