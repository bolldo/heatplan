"""Unit tests for the pure schedule logic (run: python3 -m unittest discover tests)."""

from datetime import date, datetime, timedelta
import importlib.util
from pathlib import Path
import sys
import unittest
from zoneinfo import ZoneInfo

_PATH = Path(__file__).parent.parent / "custom_components" / "heatplan" / "logic.py"
_spec = importlib.util.spec_from_file_location("heatplan_logic", _PATH)
logic = importlib.util.module_from_spec(_spec)
sys.modules["heatplan_logic"] = logic
_spec.loader.exec_module(logic)

TZ = ZoneInfo("Europe/Berlin")
SCHEDULE = logic.parse_schedule(logic.DEFAULT_SCHEDULE_RAW)


def at(y, mo, d, h=0, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=TZ)


def inputs(now, **kw):
    base = dict(now=now, hvac_mode="auto", schedule=SCHEDULE, comfort=21.0, eco=17.0, manual_temp=20.0)
    base.update(kw)
    return logic.Inputs(**base)


class ScheduleTests(unittest.TestCase):
    def test_parse_and_merge(self):
        s = logic.parse_schedule(
            {"mon": [{"start": "08:00", "end": "10:00"}, {"start": "06:00", "end": "08:00"}, {"start": "20:00", "end": "24:00"}]}
        )
        self.assertEqual(s["mon"], [(360, 600), (1200, 1440)])
        self.assertEqual(s["tue"], [])
        self.assertEqual(logic.serialize_schedule(s)["mon"][1], {"start": "20:00", "end": "24:00"})

    def test_invalid(self):
        for bad in ({"mon": [{"start": "10:00", "end": "09:00"}]}, {"mon": [{"start": "25:00", "end": "26:00"}]},
                    {"mon": [{"start": "x", "end": "10:00"}]}, {"mon": "nope"}):
            with self.assertRaises(ValueError):
                logic.parse_schedule(bad)

    def test_is_comfort(self):
        # 2026-12-07 is a Monday
        self.assertTrue(logic.is_comfort(SCHEDULE, at(2026, 12, 7, 6, 0)))
        self.assertFalse(logic.is_comfort(SCHEDULE, at(2026, 12, 7, 8, 0)))
        self.assertFalse(logic.is_comfort(SCHEDULE, at(2026, 12, 7, 5, 59)))
        self.assertTrue(logic.is_comfort(SCHEDULE, at(2026, 12, 12, 22, 30)))  # Saturday

    def test_next_switch(self):
        self.assertEqual(logic.next_switch(SCHEDULE, at(2026, 12, 7, 7, 0)), at(2026, 12, 7, 8, 0))
        self.assertEqual(logic.next_switch(SCHEDULE, at(2026, 12, 7, 8, 0)), at(2026, 12, 7, 16, 0))
        self.assertEqual(logic.next_switch(SCHEDULE, at(2026, 12, 7, 23, 0)), at(2026, 12, 8, 6, 0))
        # Friday night → Saturday 07:00
        self.assertEqual(logic.next_switch(SCHEDULE, at(2026, 12, 11, 22, 0)), at(2026, 12, 12, 7, 0))

    def test_next_switch_across_midnight(self):
        s = logic.parse_schedule({"mon": [{"start": "22:00", "end": "24:00"}], "tue": [{"start": "00:00", "end": "02:00"}]})
        self.assertEqual(logic.next_switch(s, at(2026, 12, 7, 23, 0)), at(2026, 12, 8, 2, 0))
        s2 = logic.parse_schedule({"mon": [{"start": "22:00", "end": "24:00"}]})
        self.assertEqual(logic.next_switch(s2, at(2026, 12, 7, 23, 0)), at(2026, 12, 8, 0, 0))

    def test_next_switch_none(self):
        self.assertIsNone(logic.next_switch(logic.parse_schedule({}), at(2026, 12, 7)))
        full = logic.parse_schedule({d: [{"start": "00:00", "end": "24:00"}] for d in logic.DAYS})
        self.assertIsNone(logic.next_switch(full, at(2026, 12, 7)))

    def test_dst(self):
        # 2027-03-28: clocks go 02:00 → 03:00 in Berlin (Sunday)
        s = logic.parse_schedule({"sun": [{"start": "07:00", "end": "23:00"}]})
        nxt = logic.next_switch(s, at(2027, 3, 28, 1, 0))
        self.assertEqual((nxt.hour, nxt.minute), (7, 0))
        self.assertEqual(nxt.utcoffset(), timedelta(hours=2))


class PeriodTests(unittest.TestCase):
    def test_summer(self):
        s, e = logic.parse_day_month("15.05"), logic.parse_day_month("15.09.")
        self.assertTrue(logic.in_day_month_range(date(2026, 7, 1), s, e))
        self.assertTrue(logic.in_day_month_range(date(2026, 9, 15), s, e))
        self.assertFalse(logic.in_day_month_range(date(2026, 12, 1), s, e))
        # wrapping range
        self.assertTrue(logic.in_day_month_range(date(2026, 1, 3), (12, 20), (1, 6)))
        with self.assertRaises(ValueError):
            logic.parse_day_month("31.02")

    def test_holidays(self):
        hol, raw = logic.parse_holidays(
            [{"name": "B", "start": "2026-12-24T00:00", "end": "2026-12-27T00:00", "temperature": 16},
             {"name": "A", "start": "2026-12-01T00:00", "end": "2026-12-02T00:00", "temperature": "15.5"}], TZ)
        self.assertEqual([h.name for h in hol], ["A", "B"])
        self.assertEqual(raw[0]["temperature"], 15.5)
        self.assertEqual(logic.active_holiday(hol, at(2026, 12, 25, 12)).name, "B")
        self.assertIsNone(logic.active_holiday(hol, at(2026, 12, 27, 0)))
        with self.assertRaises(ValueError):
            logic.parse_holidays([{"start": "2026-12-02T00:00", "end": "2026-12-01T00:00", "temperature": 16}], TZ)


class DecisionTests(unittest.TestCase):
    MON_7 = at(2026, 12, 7, 7, 0)  # comfort
    MON_10 = at(2026, 12, 7, 10, 0)  # eco

    def test_schedule(self):
        d = logic.decide(inputs(self.MON_7))
        self.assertEqual((d.mode, d.temperature, d.until), ("comfort", 21.0, at(2026, 12, 7, 8, 0)))
        self.assertEqual(logic.decide(inputs(self.MON_10)).mode, "eco")

    def test_priorities(self):
        now = self.MON_7
        hol, _ = logic.parse_holidays([{"name": "X", "start": "2026-12-01T00:00", "end": "2026-12-31T00:00", "temperature": 15}], TZ)
        self.assertEqual(logic.decide(inputs(now, hvac_mode="off", window_open=True)).mode, "off")
        d = logic.decide(inputs(now, window_open=True, boost_until=now + timedelta(minutes=5)))
        self.assertEqual((d.mode, d.temperature), ("window_open", None))
        self.assertEqual(logic.decide(inputs(now, window_open=True, window_temp=12)).temperature, 12)
        self.assertEqual(logic.decide(inputs(now, boost_until=now + timedelta(minutes=5), hvac_mode="heat")).mode, "boost")
        self.assertEqual(logic.decide(inputs(now, boost_until=now - timedelta(minutes=5))).mode, "comfort")
        self.assertEqual(logic.decide(inputs(now, hvac_mode="heat", summer_active=True)).temperature, 20.0)
        self.assertEqual(logic.decide(inputs(now, override_temp=23, override_until=now + timedelta(hours=1), holidays=hol)).mode, "override")
        self.assertEqual(logic.decide(inputs(now, override_temp=23, override_until=now)).mode, "comfort")
        self.assertEqual(logic.decide(inputs(now, summer_active=True, holidays=hol)).mode, "summer")
        self.assertEqual(logic.decide(inputs(now, holidays=hol, vacation=True)).temperature, 15)
        self.assertEqual(logic.decide(inputs(now, vacation=True, away=True)).mode, "vacation")
        d = logic.decide(inputs(now, away=True))
        self.assertEqual((d.mode, d.temperature), ("away", 17.0))


class DropDetectorTests(unittest.TestCase):
    def test_drop(self):
        det = logic.TemperatureDropDetector(1.0)
        t0 = at(2026, 12, 7, 12)
        self.assertFalse(det.add(t0, 21.0))
        self.assertFalse(det.add(t0 + timedelta(minutes=3), 20.5))
        self.assertTrue(det.add(t0 + timedelta(minutes=6), 19.9))
        # slow drop is ignored
        det2 = logic.TemperatureDropDetector(1.0)
        for i, temp in enumerate((21.0, 20.6, 20.2, 19.8)):
            self.assertFalse(det2.add(t0 + timedelta(minutes=11 * i), temp))


if __name__ == "__main__":
    unittest.main()
