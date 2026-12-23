"""Load each main page once and report its time, queries and size. Pipe into `manage.py shell`."""
import time

from django.contrib.auth.models import User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from news.models import Article

client = Client(HTTP_HOST='localhost')
client.force_login(User.objects.get(username='load_000001'))
article = Article.objects.get(external_id='load-000001')
for path in ('/', '/?sort=new', '/?topic=python', f'/news/{article.pk}/',
             '/leaderboard/?period=week', '/leaderboard/?period=all'):
    client.get(path)
    with CaptureQueriesContext(connection) as context:
        start = time.perf_counter()
        response = client.get(path)
        total = (time.perf_counter() - start) * 1000
    database = sum(float(query['time']) for query in context.captured_queries) * 1000
    print(f'{path}: {response.status_code}, {total:.0f} ms, database {database:.0f} ms, '
          f'{len(context)} queries, {len(response.content) / 1024:.0f} KB')
