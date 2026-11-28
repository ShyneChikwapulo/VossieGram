import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('main', '0008_copy_usernames_to_relations'),
    ]

    operations = [
        migrations.RemoveField(model_name='post', name='user'),
        migrations.RenameField(model_name='post', old_name='user_fk', new_name='user'),
        migrations.AlterField(
            model_name='post',
            name='user',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='posts',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RemoveField(model_name='likepost', name='post_id'),
        migrations.RemoveField(model_name='likepost', name='username'),
        migrations.RenameField(model_name='likepost', old_name='post_fk', new_name='post'),
        migrations.RenameField(model_name='likepost', old_name='user_fk', new_name='user'),
        migrations.AlterField(
            model_name='likepost',
            name='post',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='likes',
                to='main.post',
            ),
        ),
        migrations.AlterField(
            model_name='likepost',
            name='user',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='likes',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RemoveField(model_name='followerscount', name='follower'),
        migrations.RemoveField(model_name='followerscount', name='user'),
        migrations.RenameField(model_name='followerscount', old_name='follower_fk', new_name='follower'),
        migrations.RenameField(model_name='followerscount', old_name='user_fk', new_name='user'),
        migrations.AlterField(
            model_name='followerscount',
            name='follower',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='following',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name='followerscount',
            name='user',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name='followers',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
