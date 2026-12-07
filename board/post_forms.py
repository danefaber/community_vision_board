
from django import forms

from .models import Post


class PostForm(forms.ModelForm):
    event_start = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
        label="Event start"
    )

    event_end = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
        label="Event end (optional)"
    )

    no_date = forms.BooleanField(
        required=False,
        label="This post doesn't have a date"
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
            "event_start",
            "event_end",
            "no_date",
        ]

    def clean_contact_email(self):
        email = self.cleaned_data.get("contact_email")
        if not email:
            raise forms.ValidationError("Email is required.")
        return email

    def clean(self):
        cleaned_data = super().clean()

        event_start = cleaned_data.get("event_start")
        event_end = cleaned_data.get("event_end")
        no_date = cleaned_data.get("no_date")

        if not event_start and not no_date:
            raise forms.ValidationError(
                "Enter an event start date or check the no date box."
            )

        if event_start and no_date:
            raise forms.ValidationError(
                "Choose an event start date or no date, not both."
            )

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
