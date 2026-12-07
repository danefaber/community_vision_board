from django import forms
from .models import PostReport


REPORT_REASONS = [
    ("", "Select a reason"),
    ("Spam", "Spam"),
    ("Harassment", "Harassment"),
    ("Inappropriate content", "Inappropriate content"),
    ("False or misleading information", "False or misleading information"),
    ("Duplicate post", "Duplicate post"),
    ("Other", "Other"),
]


class PostReportForm(forms.ModelForm):
    reason = forms.ChoiceField(
        choices=REPORT_REASONS,
        required=True,
    )

    class Meta:
        model = PostReport
        fields = ["reason", "details"]

        widgets = {
            "details": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Additional details (optional)",
                }
            ),
        }