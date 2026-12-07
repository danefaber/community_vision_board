from django import forms

from .models import Category


class SubscribeForm(forms.Form):
    email = forms.EmailField(label="Your email")
    categories = forms.ModelMultipleChoiceField(
        queryset=Category.objects.order_by("name"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Categories",
        help_text="Pick the categories you want updates for. Leave them all unchecked to get every post.",
    )

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()