import uuid

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class UsernamesToRelationsMigrationTests(TransactionTestCase):
    migrate_from = [('main', '0007_add_relation_columns')]
    migrate_to = [('main', '0008_copy_usernames_to_relations')]

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def setUp(self):
        old_apps = self.migrate(self.migrate_from)
        User = old_apps.get_model('auth', 'User')
        Post = old_apps.get_model('main', 'Post')
        LikePost = old_apps.get_model('main', 'LikePost')
        FollowersCount = old_apps.get_model('main', 'FollowersCount')

        User.objects.create(username='alice')
        User.objects.create(username='bob')

        post = Post.objects.create(user='bob', image='post_images/a.jpg', caption='kept')
        Post.objects.create(user='ghost', image='post_images/b.jpg', caption='unknown author')

        LikePost.objects.create(post_id=str(post.id), username='alice')
        LikePost.objects.create(post_id=str(post.id), username='ghost')
        LikePost.objects.create(post_id=str(uuid.uuid4()), username='alice')

        FollowersCount.objects.create(follower='alice', user='bob')
        FollowersCount.objects.create(follower='alice', user='bob')
        FollowersCount.objects.create(follower='bob', user='bob')
        FollowersCount.objects.create(follower='ghost', user='bob')

        self.post_id = post.id
        self.new_apps = self.migrate(self.migrate_to)

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_posts_get_their_author_and_unknown_authors_are_dropped(self):
        Post = self.new_apps.get_model('main', 'Post')
        self.assertEqual(Post.objects.count(), 1)
        self.assertEqual(Post.objects.get().user_fk.username, 'bob')

    def test_likes_keep_only_valid_pairs_and_counts_are_recomputed(self):
        Post = self.new_apps.get_model('main', 'Post')
        LikePost = self.new_apps.get_model('main', 'LikePost')
        like = LikePost.objects.get()
        self.assertEqual(like.user_fk.username, 'alice')
        self.assertEqual(like.post_fk_id, self.post_id)
        self.assertEqual(Post.objects.get().num_of_likes, 1)

    def test_follows_drop_duplicates_self_follows_and_unknown_users(self):
        FollowersCount = self.new_apps.get_model('main', 'FollowersCount')
        link = FollowersCount.objects.get()
        self.assertEqual(link.follower_fk.username, 'alice')
        self.assertEqual(link.user_fk.username, 'bob')
