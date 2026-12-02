from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import transaction

from access.models import InviteCode

from .models import Post, Profile

User = get_user_model()

MAX_IMAGE_BYTES = 5 * 1024 * 1024


class SizeLimitedImageField(forms.ImageField):
    """An image field that rejects oversized uploads before decoding them."""

    def to_python(self, data):
        if data is not None and getattr(data, 'size', 0) > MAX_IMAGE_BYTES:
            raise forms.ValidationError('Images must be 5 MB or smaller.', code='too_large')
        return super().to_python(data)


class PostForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = ['image', 'caption']
        field_classes = {'image': SizeLimitedImageField}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['caption'].required = False
        self.fields['image'].error_messages['required'] = 'You must select an image to upload!'


class ProfileForm(forms.ModelForm):
    bio = forms.CharField(max_length=500, required=False)

    class Meta:
        model = Profile
        fields = ['bio', 'location', 'profileimg']
        field_classes = {'profileimg': SizeLimitedImageField}
        widgets = {'profileimg': forms.FileInput}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['profileimg'].required = False


INVITE_ERROR = 'That invite code is not valid, has expired or has already been used.'


class InviteUnavailable(Exception):
    """The invite code was taken by someone else between validation and saving."""


class SignUpForm(forms.Form):
    invite_code = forms.CharField(max_length=40)
    username = forms.CharField(max_length=150, validators=[UnicodeUsernameValidator()])
    email = forms.EmailField(max_length=254)
    password = forms.CharField(strip=False)
    password2 = forms.CharField(strip=False)

    def clean_invite_code(self):
        # One message for unknown, used and expired codes, so a guess reveals nothing.
        code = InviteCode.normalise(self.cleaned_data['invite_code'])
        if not code or not InviteCode.objects.available().filter(code=code).exists():
            raise forms.ValidationError(INVITE_ERROR)
        return code

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('That username is already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with that email already exists.')
        return email

    def clean(self):
        cleaned = super().clean()
        password, password2 = cleaned.get('password'), cleaned.get('password2')
        if password and password2:
            if password != password2:
                self.add_error('password2', 'The two passwords do not match.')
            else:
                candidate = User(username=cleaned.get('username', ''), email=cleaned.get('email', ''))
                try:
                    password_validation.validate_password(password, candidate)
                except forms.ValidationError as error:
                    self.add_error('password', error)
        return cleaned

    def save(self):
        """Create the user and use up the invite in one transaction.

        Returns None, with an error on the invite field, if someone else used the
        code after the form was validated; no account is created then.
        """
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=self.cleaned_data['username'],
                    email=self.cleaned_data['email'],
                    password=self.cleaned_data['password'],
                )
                if not InviteCode.redeem(self.cleaned_data['invite_code'], user):
                    raise InviteUnavailable
        except InviteUnavailable:
            self.add_error('invite_code', INVITE_ERROR)
            return None
        return user
