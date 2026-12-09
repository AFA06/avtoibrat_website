"""The one password rule students and staff see: at least 8 characters, with letters and numbers.

No capital-letter or special-character rule, and a password may contain the person's own name
(e.g. «ibrat2025»), because students choose something they can remember on a phone keyboard.
"""
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class LettersAndDigitsValidator:
    def validate(self, password, user=None):
        if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
            raise ValidationError(_("Parolda ham harf, ham raqam bo‘lishi kerak."), code="password_letters_digits")

    def get_help_text(self):
        return _("Parolda ham harf, ham raqam bo‘lishi kerak.")
