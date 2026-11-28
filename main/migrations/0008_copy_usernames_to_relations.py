from django.conf import settings
from django.db import migrations


def copy_usernames_to_relations(apps, schema_editor):
    """Fill the new foreign keys from the old username strings.

    Rows that cannot be represented as a valid relation are dropped: posts by
    unknown users, likes on missing posts or by unknown users, follows
    involving unknown users, self-follows and duplicates. Like counters are
    recomputed from the surviving likes.
    """
    User = apps.get_model(*settings.AUTH_USER_MODEL.split('.'))
    Post = apps.get_model('main', 'Post')
    LikePost = apps.get_model('main', 'LikePost')
    FollowersCount = apps.get_model('main', 'FollowersCount')

    users = {user.username: user for user in User.objects.all()}

    for post in list(Post.objects.all()):
        author = users.get(post.user)
        if author is None:
            post.delete()
        else:
            Post.objects.filter(pk=post.pk).update(user_fk=author)

    posts = {str(post.pk): post for post in Post.objects.all()}
    seen_likes = set()
    for like in list(LikePost.objects.all()):
        post = posts.get(like.post_id)
        liker = users.get(like.username)
        if post is None or liker is None or (post.pk, liker.pk) in seen_likes:
            like.delete()
            continue
        seen_likes.add((post.pk, liker.pk))
        LikePost.objects.filter(pk=like.pk).update(post_fk=post, user_fk=liker)

    for post in Post.objects.all():
        likes = LikePost.objects.filter(post_fk=post).count()
        Post.objects.filter(pk=post.pk).update(num_of_likes=likes)

    seen_follows = set()
    for link in list(FollowersCount.objects.all()):
        follower = users.get(link.follower)
        followed = users.get(link.user)
        if (
            follower is None
            or followed is None
            or follower.pk == followed.pk
            or (follower.pk, followed.pk) in seen_follows
        ):
            link.delete()
            continue
        seen_follows.add((follower.pk, followed.pk))
        FollowersCount.objects.filter(pk=link.pk).update(follower_fk=follower, user_fk=followed)


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('main', '0007_add_relation_columns'),
    ]

    operations = [
        migrations.RunPython(copy_usernames_to_relations, migrations.RunPython.noop),
    ]
