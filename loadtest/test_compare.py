import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from loadtest.compare import compare_directory, read_run, summarise, table

FIXTURE = Path(__file__).parent / 'fixtures' / 'summary.json'


def run(median, p95=None, count=10, failed=0):
    return {'pages': {'discussion': {'med': median, 'p95': p95 or median, 'count': count}}, 'failed': failed}


class CompareTests(SimpleTestCase):
    def test_a_recorded_k6_export_is_read(self):
        result = read_run(FIXTURE)
        self.assertEqual(
            sorted(result['pages']),
            ['discussion', 'home_hot', 'home_new', 'home_topic', 'leaderboard_all', 'leaderboard_week'],
        )
        discussion = result['pages']['discussion']
        self.assertEqual((round(discussion['med']), round(discussion['p95']), discussion['count']), (4965, 5375, 10))
        self.assertEqual(result['failed'], 0)

    def test_the_middle_run_is_reported_with_the_spread_around_it(self):
        result = summarise([run(900, 950, 30), run(400, 500, 50, failed=2), run(600, 700, 40, failed=1)])
        self.assertEqual(
            result['pages']['discussion'], {'med': 600, 'low': 400, 'high': 900, 'p95': 700, 'count': 40},
        )
        self.assertEqual(result['failed'], 3)

    def test_the_table_sets_before_against_after(self):
        text = table(summarise([run(60000, count=10, failed=10)]), summarise([run(71, 90, count=200)]))
        self.assertIn(
            '| discussion | 60.00 s (60.00 s to 60.00 s) | 71 ms (71 ms to 71 ms) | 60.00 s | 90 ms | 10 | 200 |',
            text,
        )
        self.assertIn('Failed requests: 10 before, 0 after.', text)

    def test_a_folder_of_runs_is_compared(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ('before-1', 'after-1'):
                Path(folder, f'{name}.json').write_text(FIXTURE.read_text())
            self.assertIn('| home_hot |', compare_directory(folder))

    def test_a_folder_missing_one_side_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'before-1.json').write_text(FIXTURE.read_text())
            with self.assertRaisesRegex(ValueError, 'after'):
                compare_directory(folder)
