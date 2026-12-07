from django.contrib import messages
from django.http import JsonResponse
from django.conf import settings
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import NoReverseMatch, reverse
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from datetime import datetime, time, timedelta

from .edit_forms import PostEditForm
from .edit_links import send_edit_link
from .models import Post, Category, Subscriber, Event
from .post_forms import PostForm
from .post_limits import PostRateLimitExceeded
from .post_submission import CaptchaVerificationFailed, submit_post
from .report_forms import PostReportForm
from .report_limits import (
    ReportRateLimitExceeded,
    create_report_with_rate_limit,
)
from .spam_protection import verify_recaptcha
from .subscribe_forms import SubscribeForm

@require_http_methods(["GET", "POST"])
def report_post(request, post_id):
    post = get_object_or_404(
        Post.objects.public(),
        pk=post_id,
    )

    if request.method == "POST":
        form = PostReportForm(request.POST)

        if form.is_valid():
            captcha_response = request.POST.get(
                "g-recaptcha-response", ""
            )

            if not verify_recaptcha(captcha_response):
                form.add_error(
                    None,
                    "Please complete the CAPTCHA."
                )
            else:
                def save_report():
                    report = form.save(commit=False)
                    report.post = post
                    report.status = "pending"
                    report.save()
                    return report

                try:
                    create_report_with_rate_limit(
                        request,
                        save_report,
                    )
                except ReportRateLimitExceeded:
                    form.add_error(
                        None,
                        "You've reached the limit of 5 reports per hour. Try again later."
                    )
                else:
                    messages.success(
                        request,
                        "Your report was submitted for moderator review."
                    )

                    return redirect("board:home")

    else:
        form = PostReportForm()

    return render(
        request,
        "board/report_post.html",
        {
            "post": post,
            "form": form,
            "recaptcha_site_key": settings.RECAPTCHA_SITE_KEY,
        }
    )

@require_http_methods(["GET", "POST"])
def edit_post(request, token):
    post = get_object_or_404(
        Post,
        edit_token=token,
    )

    if request.method == "POST":
        form = PostEditForm(request.POST, instance=post)

        if form.is_valid():
            if form.has_changed():
                edited_post = form.save(commit=False)

                # Edits must be reviewed by a moderator.
                edited_post.status = "pending"
                edited_post.rejection_reason = ""
                edited_post.save()
                form.save_event(edited_post)

                messages.success(
                    request,
                    "Your changes were saved and sent for moderator review."
                )
            else:
                messages.info(
                    request,
                    "No changes were made."
                )

            return redirect("board:edit_post", token=post.edit_token)

    else:
        form = PostEditForm(instance=post)

    return render(
        request,
        "board/edit_post.html",
        {
            "post": post,
            "form": form,
        }
    )

@require_http_methods(["POST"])
def resolve_post(request, token):
    post = get_object_or_404(Post, edit_token=token)

    if post.status != "approved":
        messages.warning(
            request,
            "Only approved posts can be marked as resolved."
        )
    elif post.is_resolved:
        messages.info(request, "This post is already resolved.")
    else:
        post.is_resolved = True
        post.save(update_fields=["is_resolved"])

        messages.success(
            request,
            "Your post has been marked as resolved."
        )

    return redirect("board:edit_post", token=post.edit_token)

def calendar_page(request):
    return render(
        request,
        "board/calendar.html",
        {"categories": Category.objects.order_by("name")},
    )

def completed_events(request):
    events = Event.objects.filter(
        post__status="approved",
        post__is_resolved=True
    ).select_related("post").order_by("-post__resolved_at")

    other_posts = Post.objects.filter(
        status="approved",
        is_resolved=True,
        event__isnull=True
    ).order_by("-resolved_at")

    return render(
        request,
        "board/completed_events.html",
        {
            "events": events,
            "other_posts": other_posts,
        }
    )

def calendar_events(request):
    # Only events whose post is approved
    events = Event.objects.filter(post__in=Post.objects.public()).select_related("post")

    # Optional ?category=<id> filter from the dropdown on the calendar page
    category = request.GET.get("category", "")
    if category.isdigit():
        events = events.filter(post__category_id=int(category))

    data = []
    for event in events:
        item = {
            "id": event.pk,
            "title": event.post.title,
            "start": event.start_time.isoformat(),
        }
        if event.end_time:
            item["end"] = event.end_time.isoformat()
        # Link to Neil's post detail page (skipped until his page is merged)
        try:
            item["url"] = reverse("board:post_detail", args=[event.post.id])
        except NoReverseMatch:
            pass
        data.append(item)

    return JsonResponse(data, safe=False)


def event_conflicts(request):
    # Public events that start on ?date=YYYY-MM-DD (local time).
    # Used by the "Create a Post" form to warn about busy days. Never errors.
    try:
        day = datetime.strptime(request.GET.get("date", ""), "%Y-%m-%d").date()
    except ValueError:
        return JsonResponse([], safe=False)

    day_start = timezone.make_aware(datetime.combine(day, time.min))
    day_end = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min))

    events = (
        Event.objects.filter(
            post__in=Post.objects.public(),
            start_time__gte=day_start,
            start_time__lt=day_end,
        )
        .select_related("post")
        .order_by("start_time")
    )

    data = []
    for event in events:
        try:
            url = reverse("board:post_detail", args=[event.post.id])
        except NoReverseMatch:
            url = None
        data.append({
            "title": event.post.title,
            # "07:00 PM" -> "7:00 PM" (%-I doesn't work on Windows)
            "time": timezone.localtime(event.start_time).strftime("%I:%M %p").lstrip("0"),
            "url": url,
        })

    return JsonResponse(data, safe=False)


def home(request):
    posts = Post.objects.public()
    categories = Category.objects.all()

    q = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    date = request.GET.get("date", "")
    location = request.GET.get("location", "").strip()

    # Search by keyword
    if q:
        posts = posts.filter(
            Q(title__icontains=q) |
            Q(description__icontains=q) |
            Q(location__icontains=q)
        )

    # Filter by category
    if category:
        posts = posts.filter(category_id=category)

    # Filter by event date
    if date:
        try:
            start = timezone.make_aware(datetime.strptime(date, "%Y-%m-%d"))
            end = start + timedelta(days=1)

            posts = posts.filter(
                event__start_time__gte=start,
                event__start_time__lt=end
            )
        except ValueError:
            posts = posts.none()

    # Filter by location
    if location:
        posts = posts.filter(location__icontains=location)

    posts = posts.order_by("-created_at")

    return render(
        request,
        "board/home.html",
        {
            "posts": posts,
            "categories": categories,
            "q": q,
            "selected_category": category,
            "date": date,
            "location": location,
        }
    )
  
  
def category_posts(request, category_id):
    # Find the selected category
    category = get_object_or_404(Category, pk=category_id)

    # Get approved posts in this category
    posts = Post.objects.public().filter(category=category).order_by("-created_at")

    return render(
        request,
        "board/category_posts.html",
        {
            "category": category,
            "posts": posts,
        }
    )

def post_detail(request, post_id):
    post = get_object_or_404(
        Post,
        pk=post_id,
        status="approved"
    )

    return render(
        request,
        "board/post_detail.html",
        {"post": post}
    )
  
  
def submit_post_view(request):
    if request.method == "POST":
        form = PostForm(request.POST)

        if form.is_valid():

            def save_post():
                post = form.save()

                # Create an event if a start date was provided
                if form.cleaned_data["event_start"]:
                    Event.objects.create(
                        post=post,
                        start_time=form.cleaned_data["event_start"],
                        end_time=form.cleaned_data["event_end"]
                    )

                return post

            try:
                post = submit_post(request, save_post)
            except CaptchaVerificationFailed:
                form.add_error(None, "Please complete the CAPTCHA.")
            except PostRateLimitExceeded:
                form.add_error(
                    None,
                    "You've reached the limit of 5 posts per hour. Try again later."
                )
            else:
                send_edit_link(request, post)
                return redirect("board:post_submitted")
    else:
        form = PostForm()

    return render(request, "board/submit_post.html", {
        "form": form,
        "recaptcha_site_key": settings.RECAPTCHA_SITE_KEY,
    })


def post_submitted(request):
    return render(request, "board/post_submitted.html")

def subscribe(request):
    if request.method == "POST":
        form = SubscribeForm(request.POST)

        if form.is_valid():
            email = form.cleaned_data["email"]
            subscriber, created = Subscriber.objects.get_or_create(email=email)

            # Someone who unsubscribed before can sign up again.
            if not subscriber.active:
                subscriber.active = True
                subscriber.save(update_fields=["active"])
            # Subscribing again replaces their category choices.
            subscriber.categories.set(form.cleaned_data["categories"])

            return redirect("board:subscribed")
    else:
        form = SubscribeForm()

    return render(request, "board/subscribe.html", {"form": form})


def subscribed(request):
    return render(request, "board/subscribed.html")
