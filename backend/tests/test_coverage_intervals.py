"""深度区间纯函数测试：解析、合并、缺口与站位归属。"""
import unittest

from app.services.coverage_intervals import (
    format_interval,
    merge_intervals,
    parse_interval,
    station_matches,
    subtract_intervals,
)


class ParseIntervalTest(unittest.TestCase):
    def test_parse_common_formats(self):
        self.assertEqual(parse_interval("10-14米"), (10.0, 14.0))
        self.assertEqual(parse_interval("13–16m"), (13.0, 16.0))
        self.assertEqual(parse_interval("16～18M"), (16.0, 18.0))
        self.assertEqual(parse_interval("10至14米"), (10.0, 14.0))

    def test_parse_single_depth(self):
        self.assertEqual(parse_interval("14米"), (14.0, 14.0))

    def test_parse_rejects_garbage_and_reversed_interval(self):
        with self.assertRaises(ValueError):
            parse_interval("浅海")
        with self.assertRaises(ValueError):
            parse_interval("")
        with self.assertRaises(ValueError):
            parse_interval("18-10米")

    def test_format_roundtrip(self):
        self.assertEqual(format_interval((10.0, 14.0)), "10-14米")
        self.assertEqual(format_interval((10.5, 18.0)), "10.5-18米")


class MergeIntervalsTest(unittest.TestCase):
    def test_overlap_counted_once(self):
        # 10-14 与 13-16 重叠，合并后 13-14 米只算一次。
        self.assertEqual(
            merge_intervals([(10.0, 14.0), (13.0, 16.0)]),
            [(10.0, 16.0)],
        )

    def test_touching_intervals_become_continuous(self):
        self.assertEqual(
            merge_intervals([(10.0, 14.0), (14.0, 18.0)]),
            [(10.0, 18.0)],
        )

    def test_separate_intervals_keep_gap(self):
        self.assertEqual(
            merge_intervals([(10.0, 14.0), (16.0, 18.0)]),
            [(10.0, 14.0), (16.0, 18.0)],
        )


class SubtractIntervalsTest(unittest.TestCase):
    def test_gap_between_two_covered_segments(self):
        gaps = subtract_intervals((10.0, 18.0), [(10.0, 14.0), (13.0, 16.0)])
        # 重叠合并后覆盖 10-16，真实缺口只有 16-18。
        self.assertEqual(gaps, [(16.0, 18.0)])

    def test_full_coverage_has_no_gap(self):
        self.assertEqual(
            subtract_intervals((10.0, 18.0), [(10.0, 14.0), (13.0, 18.0)]),
            [],
        )

    def test_partial_overlap_clipped_to_boundary(self):
        self.assertEqual(
            subtract_intervals((10.0, 18.0), [(12.0, 20.0)]),
            [(10.0, 12.0)],
        )


class StationMatchTest(unittest.TestCase):
    def test_station_must_belong_to_layer_exactly(self):
        self.assertTrue(station_matches("C17站位", "C17站位"))
        # 邻站恰好同一深度也不能作为覆盖：不做包含/模糊匹配。
        self.assertFalse(station_matches("D08站位", "C17站位"))
        self.assertFalse(station_matches("C17站位-备用", "C17站位"))
        self.assertFalse(station_matches("", "C17站位"))


if __name__ == "__main__":
    unittest.main()
