from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from allauth.socialaccount.forms import SignupForm as AllauthSocialSignupForm


class SocialSignupForm(AllauthSocialSignupForm):
    """
    Custom social signup form that collects the user's name and phone number,
    and requires the phone number to be entered twice for confirmation.
    """

    field_order = [
        "email",
        "first_name",
        "last_name",
        "phone_number",
        "phone_number_confirm",
        "terms_accepted",
    ]

    first_name = forms.CharField(
        label=_("First name"),
        max_length=150,
        required=True,
        widget=forms.TextInput(
            attrs={
                "placeholder": _("First name"),
                "autocomplete": "given-name",
            }
        ),
    )
    last_name = forms.CharField(
        label=_("Last name"),
        max_length=150,
        required=True,
        widget=forms.TextInput(
            attrs={
                "placeholder": _("Last name"),
                "autocomplete": "family-name",
            }
        ),
    )
    phone_number = forms.CharField(
        label=_("Phone number"),
        max_length=50,
        required=True,
        widget=forms.TextInput(
            attrs={
                "type": "tel",
                "placeholder": _("e.g. +254 712 345 678"),
                "autocomplete": "tel",
            }
        ),
    )
    phone_number_confirm = forms.CharField(
        label=_("Confirm phone number"),
        max_length=50,
        required=True,
        widget=forms.TextInput(
            attrs={
                "type": "tel",
                "placeholder": _("Re-enter phone number"),
                "autocomplete": "tel",
            }
        ),
    )

    terms_accepted = forms.BooleanField(
        label=_("I agree to the Terms and Conditions"),
        required=True,
        error_messages={
            "required": _("You must accept the Terms and Conditions to create an account."),
        },
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        base_classes = (
            "appearance-none relative block w-full px-3 py-2 border "
            "border-gray-300 placeholder-gray-500 text-gray-900 "
            "focus:outline-none focus:ring-primary focus:border-primary sm:text-sm"
        )

        for name, field in self.fields.items():
            if name == "email":
                # Email comes from the social provider and should not be edited.
                field.widget.attrs["readonly"] = "readonly"
                field.widget.attrs["class"] = base_classes + " bg-gray-100 cursor-not-allowed"
            elif name == "terms_accepted":
                # Checkbox must not use appearance-none, otherwise it is invisible.
                field.widget.attrs["class"] = (
                    "h-4 w-4 text-primary focus:ring-primary border-gray-300 rounded"
                )
            else:
                field.widget.attrs.setdefault("class", base_classes)

    def clean(self):
        cleaned_data = super().clean()
        phone = cleaned_data.get("phone_number")
        phone_confirm = cleaned_data.get("phone_number_confirm")

        if phone and phone_confirm and phone != phone_confirm:
            self.add_error(
                "phone_number_confirm",
                _("The phone numbers do not match. Please enter the same phone number twice."),
            )
        return cleaned_data

    def save(self, request):
        """
        Save the user with the additional collected fields.
        The allauth adapter already handles first_name/last_name/email,
        but we re-apply them here and persist the phone number.
        """
        user = super().save(request)
        user.first_name = self.cleaned_data.get("first_name", "")
        user.last_name = self.cleaned_data.get("last_name", "")
        user.phone_number = self.cleaned_data.get("phone_number", "")
        user.terms_accepted = True
        user.terms_accepted_at = timezone.now()
        user.save()
        return user
