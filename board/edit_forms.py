from django import forms

from .models import Event, Post

# Browsers only prefill <input type="datetime-local"> when the value
# looks like "2026-03-14T19:00", so the edit form needs this format.
DATETIME_LOCAL_FORMAT = "%Y-%m-%dT%H:%M"


class PostEditForm(forms.ModelForm):
    event_start = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"},
            format=DATETIME_LOCAL_FORMAT,
        ),
        input_formats=[DATETIME_LOCAL_FORMAT, "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
        label="Event start",
        help_text="Leave blank if this post doesn't have a date.",
    )

    event_end = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"},
            format=DATETIME_LOCAL_FORMAT,
        ),
        input_formats=[DATETIME_LOCAL_FORMAT, "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
        label="Event end (optional)",
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "description",
            "category",
            "location",
            "contact_name",
            "contact_email",
            "contact_method",
            "contact_phone",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Prefill the date fields from the post's existing event, if any.
        if self.instance.pk:
            try:
                event = self.instance.event
            except Event.DoesNotExist:
                event = None

            if event:
                self.initial.setdefault("event_start", event.start_time)
                self.initial.setdefault("event_end", event.end_time)

    def clean(self):
        cleaned_data = super().clean()

        event_start = cleaned_data.get("event_start")
        event_end = cleaned_data.get("event_end")

        if event_end and not event_start:
            self.add_error(
                "event_end",
                "An event end date requires a start date."
            )

        if event_start and event_end and event_end <= event_start:
            self.add_error(
                "event_end",
                "The end date must be after the start date."
            )

        return cleaned_data

    def save_event(self, post):
        """Create, update, or remove the post's Event to match the form."""
        event_start = self.cleaned_data.get("event_start")
        event_end = self.cleaned_data.get("event_end")

        if event_start:
            Event.objects.update_or_create(
                post=post,
                defaults={"start_time": event_start, "end_time": event_end},
            )
        else:
            # Blank start date means the post no longer has a date.
            Event.objects.filter(post=post).delete()