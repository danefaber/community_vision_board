from django.contrib import admin
from django import forms
from .models import (
    Category,
    Post,
    Event,
    VolunteerSignup,
    PostReport,
    Subscriber,
)
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.html import format_html
from django.db.models import Count
from datetime import timedelta
from django.utils import timezone

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)
class PostAdminForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()

        status = cleaned_data.get("status")
        reason = (cleaned_data.get("rejection_reason") or "").strip()

        if status == "rejected" and not reason:
            self.add_error(
                "rejection_reason",
                "A rejection reason is required."
            )

        return cleaned_data
@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    form = PostAdminForm
    list_display = (
        "title",
        "category",
        "status",
        "is_resolved",
        "report_count",
        "created_at",
    )
    list_filter = ("status", "is_resolved", "category")
    search_fields = ("title", "description", "location")
    ordering = ("created_at",)
    readonly_fields = ("created_at", "resolved_at", "report_count")
    actions = ("approve_posts", "reject_posts", "resolve_posts")

    def get_queryset(self, request):
        queryset = super().get_queryset(request)

        return queryset.annotate(
            total_reports=Count("reports")
        )

    @admin.display(description="Reports", ordering="total_reports")
    def report_count(self, obj):
        if not obj or not obj.pk:
            return "-"

        count = getattr(obj, "total_reports", None)

        if count is None:
            count = obj.reports.count()

        if count == 0:
            return "0"

        url = reverse("admin:board_postreport_changelist")
        url = f"{url}?post__id__exact={obj.pk}"

        return format_html(
            '<a href="{}">View Reports ({})</a>',
            url,
            count,
        )

    @admin.action(description="Mark selected posts as resolved", permissions=["change"])
    def resolve_posts(self, request, queryset):
        posts = queryset.filter(
            status="approved",
            is_resolved=False,
        )
        count = 0

        for post in posts:
            post.is_resolved = True
            post.save(update_fields=["is_resolved"])
            self.log_change(request, post, "Marked post as resolved.")
            count += 1

        if count:
            self.message_user(
                request,
                f"{count} post(s) marked as resolved.",
                level="success",
            )
        else:
            self.message_user(
                request,
                "No approved, unresolved posts were selected.",
                level="warning",
            )
    @admin.action(
        description="Approve selected pending posts",
        permissions=["change"],
    )
    
    def approve_posts(self, request, queryset):
        posts = queryset.filter(status="pending")
        count = 0

        for post in posts:
            post.status = "approved"

            try:
                event = post.event
                post.expires_at = event.end_time or event.start_time
            except Event.DoesNotExist:
                post.expires_at = timezone.now() + timedelta(days=30)

            post.save(update_fields=["status", "expires_at"])
            self.log_change(request, post, "Approved pending post.")
            count += 1

        if count:
            self.message_user(
                request,
                f"{count} pending post(s) approved.",
                level="success",
            )
        else:
            self.message_user(
                request,
                "No posts changed. Only posts marked Pending Review can be approved.",
                level="warning",
            )

    @admin.action(
        description="Reject selected pending posts",
        permissions=["change"],
    )
    def reject_posts(self, request, queryset):
        posts = queryset.filter(status="pending")

        if not posts.exists():
            self.message_user(
                request,
                "No pending posts were selected.",
                level="warning",
            )
            return

        if request.POST.get("confirm_reject") == "yes":
            reason = request.POST.get("rejection_reason", "").strip()

            if reason:
                count = 0

                for post in posts:
                    post.status = "rejected"
                    post.rejection_reason = reason
                    post.save(update_fields=["status", "rejection_reason"])

                    self.log_change(
                        request,
                        post,
                        f"Rejected post. Reason: {reason}"
                    )
                    count += 1

                self.message_user(
                    request,
                    f"{count} post(s) rejected.",
                    level="success",
                )
                return

        return TemplateResponse(
            request,
            "admin/board/post/confirm_reject.html",
            {
                **self.admin_site.each_context(request),
                "title": "Reject Selected Posts",
                "opts": self.model._meta,
                "posts": posts,
                "error": (
                    "A rejection reason is required."
                    if request.POST.get("confirm_reject") == "yes"
                    else ""
                ),
            },
        )



@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("post", "start_time", "end_time")


@admin.register(VolunteerSignup)
class VolunteerSignupAdmin(admin.ModelAdmin):
    list_display = ("name", "post", "email", "created_at")



@admin.register(PostReport)
class PostReportAdmin(admin.ModelAdmin):
    list_display = ("id", "post_link", "reason", "status", "created_at")
    list_display_links = ("id",)
    list_filter = ("status",)
    list_select_related = ("post",)
    readonly_fields = ("post", "post_link", "reason", "details", "status", "created_at")
    actions = ("dismiss_reports", "hide_reported_posts")

    @admin.display(description="Reported Post")
    def post_link(self, obj):
        if not obj or not obj.post_id:
            return "-"

        url = reverse(
            "admin:board_post_change",
            args=[obj.post_id],
        )

        return format_html(
            '<a href="{}">{}</a>',
            url,
            obj.post.title,
        )

    @admin.action(
        description="Dismiss reports (keep posts visible)",
        permissions=["change"],
    )
    def dismiss_reports(self, request, queryset):
        reports = queryset.filter(status="pending")
        count = 0

        for report in reports:
            report.status = "dismissed"
            report.save(update_fields=["status"])
            self.log_change(request, report, "Dismissed report.")
            count += 1

        if count:
            self.message_user(
                request,
                f"{count} report(s) dismissed.",
                level="success",
            )
        else:
            self.message_user(
                request,
                "No pending reports were selected.",
                level="warning",
            )
    def has_hide_reported_posts_permission(self, request):
        return (
            request.user.has_perm("board.change_post")
            and request.user.has_perm("board.change_postreport")
        )
    @admin.action(
        description="Hide reported posts (remove from public view)",
        permissions=["hide_reported_posts"]
    )
    def hide_reported_posts(self, request, queryset):
        reports = queryset.filter(status="pending")

        if not reports.exists():
            self.message_user(
                request,
                "No pending reports were selected.",
                level="warning",
            )
            return

        reason = request.POST.get("rejection_reason", "").strip()

        if request.POST.get("confirm_hide") != "yes" or not reason:
            return TemplateResponse(
                request,
                "admin/board/postreport/confirm_hide.html",
                {
                    **self.admin_site.each_context(request),
                    "title": "Confirm hiding reported posts",
                    "opts": self.model._meta,
                    "reports": reports.select_related("post"),
                    "error": (
                        "A rejection reason is required."
                        if request.POST.get("confirm_hide") == "yes"
                        else ""
                    ),
                },
            )

        count = 0

        for report in reports:
            post = report.post

            if post.status == "approved":
                post.status = "rejected"
                post.rejection_reason = reason
                post.save(update_fields=["status", "rejection_reason"])
                self.log_change(
                    request,
                    report,
                    "Moderator hid the reported post.",
                )

            report.status = "reviewed"
            report.save(update_fields=["status"])
            count += 1

        if count:
            self.message_user(
                request,
                f"{count} report(s) reviewed.",
                level="success",
            )
        else:
            self.message_user(
                request,
                "No pending reports were selected.",
                level="warning",
            )



@admin.register(Subscriber)
class SubscriberAdmin(admin.ModelAdmin):
    list_display = ("email", "active", "created_at")
    list_filter = ("active",)
