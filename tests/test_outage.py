"""Geely Connect without readings: charges, trips and the real range (the tracker runs on a minimal fake of HA)."""
import asyncio
import importlib
import pathlib
import sys
import types
import unittest
from unittest.mock import MagicMock

_ROOT = pathlib.Path(__file__).parents[1] / "custom_components"
_MODULES = ("homeassistant", "homeassistant.config_entries", "homeassistant.const", "homeassistant.core",
            "homeassistant.exceptions", "homeassistant.helpers", "homeassistant.helpers.entity_registry",
            "homeassistant.helpers.dispatcher", "homeassistant.helpers.event", "homeassistant.helpers.storage",
            "homeassistant.util", "homeassistant.util.dt")


def _load_tracker():
    saved = {m: sys.modules.get(m) for m in _MODULES}
    for m in _MODULES:
        sys.modules[m] = MagicMock()
    sys.modules["homeassistant.const"].STATE_UNAVAILABLE = "unavailable"
    sys.modules["homeassistant.const"].STATE_UNKNOWN = "unknown"
    sys.modules["homeassistant.core"].callback = lambda f: f
    sys.modules["homeassistant.exceptions"].HomeAssistantError = RuntimeError
    pkg = types.ModuleType("ex5_fake")
    pkg.__path__ = [str(_ROOT / "ex5_insights")]
    sys.modules["ex5_fake"] = pkg
    try:
        return importlib.import_module("ex5_fake.tracker")
    finally:
        for m, old in saved.items():
            if old is None:
                sys.modules.pop(m, None)
            else:
                sys.modules[m] = old


tracker = _load_tracker()
trips, core = tracker.trips, tracker.core


class State:
    def __init__(self, state, **attributes):
        self.state, self.attributes = str(state), attributes


class Car:
    """A tracker with states set by hand and a clock set by hand."""

    def __init__(self, battery, odometer, meter, power=0.0, charger="Disconnected", now=1_000_000.0):
        t = self.t = tracker.Ex5Tracker.__new__(tracker.Ex5Tracker)
        t.hass, t.entry = MagicMock(), MagicMock(data={}, options={})
        t.entry.entry_id = "entry"
        t.hass.config.language = "en"
        t.hass.config.currency = "BRL"
        t.hass.async_create_task = self._task
        self.created = []
        t.session = t.meter = t._idle_since = t._readable_since = t._stats_timer = t._range_cache = None
        t._closing = False
        t._store = MagicMock()
        t.data = {"charges": [], "last_report": {}, "odometer_marks": {}, "distance_overrides": {},
                  "totals": {"AC": 0.0, "DC": 0.0, "cost": 0.0}, "next_id": 1, "selected_month": None, "trips": [],
                  "next_trip_id": 1, "stop": {"odometer": odometer, "trip_meter": meter, "latitude": 10.0,
                                                "longitude": 20.0}, "trip": None,
                  "capacity_measurements": [], "outage": None}
        t.entities = {k: f"x.{k}" for k in tracker.SOURCE_KEYS}
        t._state = lambda key: self.states.get(key)
        t._schedule_statistics = lambda: None
        self.now = now
        self.states = {}
        self.set(battery, odometer, meter, power, charger)

    def _task(self, coro):
        self.created.append(getattr(coro, "__name__", ""))
        if asyncio.iscoroutine(coro):
            coro.close()

    def set(self, battery, odometer, meter, power=0.0, charger="Disconnected"):
        self.states = {
            tracker.KEY_BATTERY: State(battery), tracker.KEY_ODOMETER: State(odometer),
            tracker.KEY_TRIP: State(meter), tracker.KEY_POWER: State(power, supply="AC"),
            tracker.KEY_CHARGER: State(charger), tracker.KEY_PACK: State(-power),
            tracker.KEY_TRACKER: State("not_home", latitude=10.0, longitude=20.0),
            tracker.KEY_PARK: State("on"), tracker.KEY_ENGINE: State("Off")}

    def lose(self):
        self.states = {k: State("unavailable") for k in self.states}

    def event(self, key):
        tracker.threading.get_ident = lambda: 1
        self.t.hass.loop_thread_id = 1
        tracker.dt_util.utcnow.return_value.timestamp.return_value = self.now
        e = MagicMock()
        e.data = {"entity_id": self.t.entities[key], "old_state": None, "new_state": self.states[key]}
        self.t._on_change(e)

    def tick(self, seconds=60):
        self.now += seconds
        tracker.dt_util.utcnow.return_value.timestamp.return_value = self.now
        self.t._on_tick(None)

    def all_events(self):
        for k in (tracker.KEY_POWER, tracker.KEY_CHARGER, tracker.KEY_BATTERY, tracker.KEY_ODOMETER, tracker.KEY_TRIP):
            self.event(k)


def charging_car():
    car = Car(73, 1000.0, 50.0, power=6.0, charger="Charging")
    car.all_events()
    for i in range(60):  # 1 h at 6 kW
        car.tick()
    car.set(84, 1000.0, 50.0, power=6.0, charger="Charging")
    car.event(tracker.KEY_BATTERY)
    return car


class Charges(unittest.TestCase):
    def test_outage_does_not_end_the_charge(self):
        car = charging_car()
        car.lose()
        car.all_events()
        for _ in range(60):
            car.tick()
        self.assertIsNotNone(car.t.session)
        self.assertEqual(car.t.data["charges"], [])
        self.assertIsNone(car.t._idle_since)

    def test_same_charge_goes_on_and_the_gap_is_filled(self):
        car = charging_car()
        energy = car.t.session.energy
        car.lose()
        car.all_events()
        for _ in range(30):
            car.tick()
        car.set(89, 1000.0, 50.0, power=6.0, charger="Charging")
        car.all_events()
        for _ in range(3):
            car.tick()
        s = car.t.session
        self.assertIsNotNone(s)
        self.assertIsNone(car.t.data["outage"])
        self.assertAlmostEqual(s.energy + s.gaps - energy, 6.0 * 33 / 60, delta=0.2)
        self.assertEqual(s.battery, 89)

    def test_driven_away_and_charging_elsewhere(self):
        car = charging_car()
        lost = car.now
        car.lose()
        car.all_events()
        for _ in range(600):
            car.tick()
        car.set(45, 1243.0, 293.0, power=2.5, charger="Charging")
        car.all_events()
        car.lose()  # comes back, drops and comes back again
        car.all_events()
        car.tick(9)
        car.set(45, 1243.0, 293.0, power=2.5, charger="Charging")
        car.all_events()
        for _ in range(3):
            car.tick()
        self.assertEqual(len(car.t.data["charges"]), 1)
        c = car.t.data["charges"][0]
        self.assertEqual((c["battery_start"], c["battery_end"], c["end"]), (73, 84, lost))
        self.assertAlmostEqual(c["kwh"], 6.0, delta=0.2)
        self.assertEqual(car.t.session.battery_start, 45)
        self.assertEqual(car.t.session.odometer, 1243.0)
        self.assertIsNone(car.t.data["trip"])

    def test_normal_end_still_works(self):
        car = charging_car()
        car.set(84, 1000.0, 50.0)
        car.all_events()
        for _ in range(5):
            car.tick()
        self.assertIsNone(car.t.session)
        self.assertEqual(car.t.data["charges"][0]["battery_end"], 84)


class Restart(unittest.TestCase):
    def start(self, car):
        """Home Assistant starts with what was stored: Geely Connect may not be up yet."""
        stored = car.t._snapshot()
        new = Car(0, 0, 0, now=car.now + 120)
        new.lose()
        tracker.dt_util.utcnow.return_value.timestamp.return_value = new.now

        async def load():
            return stored

        async def noop(*_):
            return None

        new.t._unsubs = []
        new.t._store.async_load = load
        new.t._set_stop_here = noop
        asyncio.run(new.t.async_start())
        return new

    def test_restart_during_a_charge_with_geely_not_up_yet(self):
        car = charging_car()
        energy = car.t.session.energy
        new = self.start(car)
        for _ in range(8):
            new.tick()
        self.assertIsNotNone(new.t.session)
        self.assertEqual(new.t.data["charges"], [])
        new.set(85, 1000.0, 50.0, power=6.0, charger="Charging")
        new.all_events()
        for _ in range(3):
            new.tick()
        s = new.t.session
        self.assertIsNotNone(s)
        self.assertIsNone(new.t.data["outage"])
        self.assertGreater(s.gaps, 0.8)
        self.assertLess(s.energy + s.gaps - energy, 1.5)

    def test_restart_parked_with_geely_not_up_yet(self):
        car = Car(90, 1000.0, 50.0)
        car.all_events()
        new = self.start(car)
        new.set(90, 1000.0, 50.0)
        new.all_events()
        for _ in range(3):
            new.tick()
        self.assertIsNone(new.t.session)
        self.assertIsNone(new.t.data["trip"])
        self.assertIsNone(new.t.data["outage"])


class Trips(unittest.TestCase):
    def test_driving_without_readings_is_not_a_trip(self):
        car = Car(90, 1000.0, 50.0)
        car.all_events()
        car.lose()
        car.all_events()
        for _ in range(300):
            car.tick()
        car.set(20, 1243.0, 293.0)
        car.all_events()
        for _ in range(3):
            car.tick()
        self.assertIsNone(car.t.data["trip"])
        self.assertIn("_set_stop_here", car.created)

    def test_short_outage_still_opens_the_trip(self):
        car = Car(90, 1000.0, 50.0)
        car.all_events()
        car.lose()
        car.all_events()
        car.tick(20)
        car.set(89, 1003.0, 53.0)
        car.all_events()
        for _ in range(3):
            car.tick()
        self.assertIsNotNone(car.t.data["trip"])

    def test_parked_outage_changes_nothing(self):
        car = Car(90, 1000.0, 50.0)
        car.all_events()
        car.lose()
        car.all_events()
        for _ in range(100):
            car.tick()
        car.set(90, 1000.0, 50.0)
        car.all_events()
        for _ in range(3):
            car.tick()
        self.assertIsNone(car.t.data["trip"])
        self.assertIsNone(car.t.session)
        self.assertNotIn("_set_stop_here", car.created)

    def test_normal_trip_start_still_works(self):
        car = Car(90, 1000.0, 50.0)
        car.all_events()
        car.set(90, 1000.0, 50.4)
        car.event(tracker.KEY_TRIP)
        self.assertIsNotNone(car.t.data["trip"])


class Range(unittest.TestCase):
    def test_unseen_driving_is_not_parked_use(self):
        a = {"start": 0, "end": 10, "battery_start": 90, "battery_end": 80, "km": 30, "highway": False}
        c = {"start": 100, "end": 200, "battery_start": 20, "battery_end": 60}
        seen = trips.real_range([a], [c], 60, "parked", 60, 300)
        unseen = trips.real_range([{**a, "odometer": 1000}], [{**c, "odometer": 1243}], 60, "parked", 60, 300)
        self.assertEqual(seen["all"]["parked_pct"], 60)
        self.assertEqual(unseen["all"]["parked_pct"], 0)


if __name__ == "__main__":
    unittest.main()
