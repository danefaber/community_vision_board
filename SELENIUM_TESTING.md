# Selenium browser tests

## Prerequisites and installation

Use Python 3.12, the project's existing `.venv` with its Django dependencies installed, and current Google Chrome. Selenium Manager finds Chrome and downloads a compatible ChromeDriver when needed. Run the headless suite ahead of the presentation to give that first download time to finish.

```sh
cd "$HOME/Downloads/community_vision_board-t7"
source .venv/bin/activate
python -m pip install -r requirements-selenium.txt
```

## Run the tests

Run these commands from the project root. The inline `SECRET_KEY` is a public test-only value scoped to each command.

```sh
# Existing Django tests
SECRET_KEY=local-test-only python manage.py test board --settings=config.test_settings

# Selenium in headless Chrome
SECRET_KEY=local-test-only SE_AVOID_STATS=true SELENIUM_HEADLESS=1 python manage.py test selenium_checks --settings=config.test_settings -v 2

# Selenium in visible Chrome
SECRET_KEY=local-test-only SE_AVOID_STATS=true SELENIUM_HEADLESS=0 python manage.py test selenium_checks --settings=config.test_settings -v 2

# Both suites for the presentation
SECRET_KEY=local-test-only SE_AVOID_STATS=true SELENIUM_HEADLESS=1 python manage.py test board selenium_checks --settings=config.test_settings -v 2
```

Expect 68 existing tests, 10 browser tests, or 78 tests in the combined run. For the presentation, show the combined verbose run for the full count and use the visible command to show Chrome exercising the workflows. A fresh Chrome session opens and closes for each test.

## Browser coverage

1. Homepage content and an approved listing.
2. Category navigation and active, approved listing filters.
3. Rejected moderator login with an incorrect password.
4. Successful moderator login and access to Posts and Post Reports.
5. Moderator approval followed by public visibility.
6. Required rejection reason and feedback on the poster's private edit page.
7. Private editing followed by pending review and removal from the homepage.
8. Report validation and submission with test-only CAPTCHA responses.
9. Posts and Post Reports navigation, filtering by post, and return to the associated post.
10. Resolving an event and finding it on Completed Events after it leaves the active listings.

## Test data and CAPTCHA

Django starts a loopback live server, serves bundled admin assets, and uses an in-memory SQLite test database. Each test creates the data it needs. The suite creates test staff users with generated passwords, applies the project's moderator permissions, and uses Django's in-memory email backend. MySQL, AWS, the demo fixture, and a separate development server are unnecessary.

The report test blocks the Google reCAPTCHA script in its Chrome session and mocks the verifier used by the report view. The mock rejects the first submission and accepts the second. The test checks the real form, CSRF-protected submissions, validation message, redirect, and pending report. Google challenge behavior and token verification are outside its coverage.

## Troubleshooting

- For `ModuleNotFoundError: selenium`, activate `.venv` and reinstall `requirements-selenium.txt`.
- For `NoSuchDriverException` or `SessionNotCreatedException`, open Chrome normally, update it if needed, and check whether an old `chromedriver` on your `PATH` conflicts with Selenium Manager. The first driver download needs network access.
- For visible mode, run from a terminal in your logged-in macOS desktop session.
- For a browser assertion failure, rerun the visible command and replace `selenium_checks` with the full test name printed by the verbose runner.
- For a database or server error, check that the command uses `--settings=config.test_settings` and rerun serially. The SQLite connection is shared with Django's live-server thread. The tests wait for the browser response before making ORM assertions.