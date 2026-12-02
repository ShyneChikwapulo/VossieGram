from django.test import SimpleTestCase

from points import levels


class XPForLevelTests(SimpleTestCase):
    def test_the_xp_a_level_starts_at(self):
        expected = {1: 0, 2: 100, 3: 400, 4: 900, 5: 1600, 10: 8100}
        for level, xp in expected.items():
            with self.subTest(level=level):
                self.assertEqual(levels.xp_for_level(level), xp)

    def test_levels_below_one_do_not_exist(self):
        for level in (0, -1):
            with self.subTest(level=level):
                with self.assertRaises(ValueError):
                    levels.xp_for_level(level)


class LevelForTests(SimpleTestCase):
    def test_level_for_known_amounts(self):
        expected = {0: 1, 1: 1, 99: 1, 100: 2, 399: 2, 400: 3, 899: 3, 900: 4, 8100: 10}
        for xp, level in expected.items():
            with self.subTest(xp=xp):
                self.assertEqual(levels.level_for(xp), level)

    def test_negative_xp_is_refused(self):
        with self.assertRaises(ValueError):
            levels.level_for(-1)

    def test_level_for_and_xp_for_level_agree_at_every_boundary(self):
        for level in range(1, 60):
            with self.subTest(level=level):
                start = levels.xp_for_level(level)
                self.assertEqual(levels.level_for(start), level)
                if level > 1:
                    self.assertEqual(levels.level_for(start - 1), level - 1)


class ProgressTests(SimpleTestCase):
    def test_progress_part_way_through_a_level(self):
        progress = levels.progress(250)
        self.assertEqual(progress.level, 2)
        self.assertEqual(progress.xp, 250)
        self.assertEqual((progress.level_start, progress.next_level_at), (100, 400))
        self.assertEqual((progress.into_level, progress.span, progress.to_next), (150, 300, 150))
        self.assertEqual(progress.percent, 50)

    def test_a_new_user_is_at_the_start_of_level_one(self):
        progress = levels.progress(0)
        self.assertEqual((progress.level, progress.into_level, progress.percent), (1, 0, 0))
        self.assertEqual(progress.next_level_at, 100)

    def test_percent_rounds_down_so_a_level_is_never_shown_as_complete_early(self):
        self.assertEqual(levels.progress(399).percent, 99)

    def test_reaching_a_boundary_starts_the_next_level_at_zero_percent(self):
        progress = levels.progress(400)
        self.assertEqual((progress.level, progress.into_level, progress.percent), (3, 0, 0))

    def test_negative_xp_is_refused(self):
        with self.assertRaises(ValueError):
            levels.progress(-5)
