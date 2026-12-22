import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

User = get_user_model()


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    id_user = models.IntegerField()
    bio = models.TextField(blank=True)
    profileimg = models.ImageField(upload_to='profile_images', default='blank-profile-picture.png', null=True)
    location = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return self.user.username


class Post(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='posts')
    image = models.ImageField(upload_to='post_images', blank=False, null=False)
    caption = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)
    num_of_likes = models.IntegerField(default=0)

    def clean(self):
        if not self.image:
            raise ValidationError("You must upload an image.")

    def __str__(self):
        return self.user.username


class LikePost(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='likes')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='likes')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['post', 'user'], name='unique_like_per_user_and_post'),
        ]

    def __str__(self):
        return f'{self.user.username} likes {self.post_id}'


class FollowersCount(models.Model):
    follower = models.ForeignKey(User, on_delete=models.CASCADE, related_name='following')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='followers')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['follower', 'user'], name='unique_follow_per_pair'),
            models.CheckConstraint(condition=~models.Q(follower=models.F('user')), name='no_self_follow'),
        ]

    def __str__(self):
        return f'{self.follower.username} follows {self.user.username}'
