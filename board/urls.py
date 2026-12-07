from django.urls import path
from . import views

app_name = 'board'

urlpatterns = [
    path(
        "",
        views.home,
        name="home",
    ),
    path(
        "posts/<int:post_id>/report/",
        views.report_post,
        name="report_post",
    ),
    path(
        "posts/edit/<uuid:token>/",
        views.edit_post,
        name="edit_post",
    ),
    path(
        "posts/edit/<uuid:token>/resolve/",
        views.resolve_post,
        name="resolve_post",
    ),
    path("posts/<int:post_id>/", views.post_detail, name="post_detail",),
    path("completed-events/", views.completed_events, name="completed_events"),
    path("calendar/", views.calendar_page, name="calendar"),
    path("calendar/events/", views.calendar_events, name="calendar_events"),
    path("calendar/conflicts/", views.event_conflicts, name="event_conflicts"),
    path(
        "categories/<int:category_id>/",
        views.category_posts,
        name="category_posts",
    ),
    path(
        "posts/new/",
        views.submit_post_view,
        name="submit_post",
    ),
    path(
        "posts/submitted/",
        views.post_submitted,
        name="post_submitted",
    ),
    path(
        "subscribe/",
        views.subscribe,
        name="subscribe",
    ),
    path(
        "subscribe/done/",
        views.subscribed,
        name="subscribed",
    ),
]
