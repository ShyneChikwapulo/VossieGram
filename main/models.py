from django.db import models
from django.contrib.auth import get_user_model
import uuid
from django.core.exceptions import ValidationError
from django.utils import timezone

User = get_user_model()

# Create your models here.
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
    user = models.CharField(max_length=100)
    user_fk = models.ForeignKey(User, on_delete=models.CASCADE, null=True, related_name='+')
    image = models.ImageField(upload_to='post_images', blank=False, null=False)  # Prevents NULL/empty
    caption = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)
    num_of_likes = models.IntegerField(default=0)

    def clean(self):
        if not self.image:  # Extra validation
            raise ValidationError("You must upload an image.")

    def __str__(self):
        return self.user
    
class LikePost(models.Model):
    post_id = models.CharField(max_length=500)
    username = models.CharField(max_length=100)
    post_fk = models.ForeignKey(Post, on_delete=models.CASCADE, null=True, related_name='+')
    user_fk = models.ForeignKey(User, on_delete=models.CASCADE, null=True, related_name='+')

    def __str__(self):
        return self.username

class FollowersCount(models.Model):
    follower = models.CharField(max_length=100)
    user = models.CharField(max_length=100)
    follower_fk = models.ForeignKey(User, on_delete=models.CASCADE, null=True, related_name='+')
    user_fk = models.ForeignKey(User, on_delete=models.CASCADE, null=True, related_name='+')

    def __str__(self):
        return self.user
    

# class Status(models.Model):
#     user = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='status')
#     file = models.ImageField(upload_to='status')