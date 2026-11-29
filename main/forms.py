from django import forms

from .models import Post, Profile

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
