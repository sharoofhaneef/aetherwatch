"""The plot layer: what may be drawn as a position, and what a position opens.

Two rules are enforced here, and both are about invented precision.

The first is that a point is a *reported* position. Only sources that publish
coordinates may be plotted; a publisher headline names a region and never a
site, so drawing it at a region centroid would state a precision the source
never claimed (`docs/PLAN-interface.md:31`). The guard is `lat is not None` in
`snapshot.build`, and these tests exist so that nobody relaxes it into something
that fills the map by inferring positions.

The second is that a plotted point must be able to open the evidence behind it,
and must not pretend to when it cannot. `map_points` carries a uid and nothing
else of the record -- inlining 500 titles and urls would roughly triple the
largest block in a document polled every 60 seconds -- so the point resolves
through `/api/event/{uid}` when it is opened.

Run: python -m unittest discover -s tests
"""
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from worldmonitor import api, snapshot
from worldmonitor.config import Config
from worldmonitor.model import Event
from worldmonitor.store import Store

# 16 lowercase hex, the shape every collector's `stable_uid` produces and the
# shape the route validates before it touches the store.
QUAKE = "a1b2c3d4e5f60718"
FLOOD = "00112233445566aa"
WIRE = "ffeeddccbbaa9988"
ABSENT = "0" * 16


class GeographyFixture(unittest.TestCase):
    """A corpus with two coordinate-bearing records and one without."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.cfg = Config(data_dir=Path(self.tmp.name))
        self.store = Store(self.cfg)
        self.previous = api._store
        api._store = self.store
        self.client = TestClient(api.app)
        self.now = time.time()
        self.store.insert_events([
            Event(QUAKE, self.now - 600, "usgs", "seismic", "M5.1 offshore", .5,
                  lat=38.5, lon=-122.8, country="US",
                  url="https://earthquake.usgs.gov/example"),
            Event(FLOOD, self.now - 1200, "gdacs", "flood", "Green flood alert", .3,
                  lat=43.5, lon=16.44),
            # The case the guard exists for: a wire story with a region and no
            # coordinate. It must be counted, and it must not be plotted.
            Event(WIRE, self.now - 900, "rss", "headline", "Flooding reported in Croatia", .4,
                  region="EUROPE"),
        ])

    def tearDown(self):
        self.client.close()
        api._store = self.previous
        self.tmp.cleanup()

    def points(self):
        return snapshot.build(self.store, self.cfg, now=self.now)["map_points"]


class PlotLayerTests(GeographyFixture):
    """What may be drawn as a position, and what the surface may claim."""

    def test_coordinate_bearing_sources_are_plotted(self):
        self.assertEqual({p["uid"] for p in self.points()}, {QUAKE, FLOOD})

    def test_a_record_without_coordinates_is_never_plotted(self):
        self.assertNotIn(WIRE, {p["uid"] for p in self.points()})

    def test_a_plotted_position_is_the_one_the_source_reported(self):
        quake = next(p for p in self.points() if p["uid"] == QUAKE)
        self.assertEqual((quake["lat"], quake["lon"]), (38.5, -122.8))

    def test_every_point_carries_the_identity_that_opens_it(self):
        self.assertTrue(all(p.get("uid") for p in self.points()))

    def test_the_uncoordinated_record_is_still_in_the_corpus(self):
        # Not plotted is not dropped: it is counted regionally, which is what
        # the surface says it does with publisher headlines.
        self.assertIsNotNone(self.store.event(WIRE))

    # --- what the surface may claim it is showing ---------------------------

    def test_map_coverage_states_the_window_and_the_cap(self):
        coverage = snapshot.build(self.store, self.cfg, now=self.now)["map_coverage"]
        self.assertEqual(coverage["window_hours"], snapshot.MAP_WINDOW_H)
        self.assertEqual(coverage["cap"], snapshot.MAP_CAP)
        self.assertEqual(coverage["plotted"], 2)
        self.assertEqual(coverage["eligible"], 2)

    def test_coverage_reports_what_the_cap_withheld(self):
        # A map showing the cap while its caption implies it holds everything is
        # a quiet overstatement, so `eligible` has to outrun `plotted` honestly.
        original = snapshot.MAP_CAP
        snapshot.MAP_CAP = 1
        try:
            doc = snapshot.build(self.store, self.cfg, now=self.now)
        finally:
            snapshot.MAP_CAP = original
        self.assertEqual(len(doc["map_points"]), 1)
        self.assertEqual(doc["map_coverage"], {
            "window_hours": snapshot.MAP_WINDOW_H, "cap": 1, "plotted": 1, "eligible": 2})

    def test_a_record_older_than_the_window_is_not_plotted(self):
        stale = self.now - (snapshot.MAP_WINDOW_H + 1) * 3600
        self.store.insert_events([
            Event("dddddddddddddddd", stale, "usgs", "seismic", "old quake", .9, lat=1.0, lon=1.0),
        ])
        self.assertNotIn("dddddddddddddddd", {p["uid"] for p in self.points()})


class EvidenceRouteTests(GeographyFixture):
    """`/api/event/{uid}` -- what a plotted point resolves to."""

    def test_a_plotted_point_opens_its_record(self):
        body = self.client.get(f"/api/event/{QUAKE}").json()
        self.assertEqual(body["uid"], QUAKE)
        self.assertEqual(body["source"], "usgs")
        self.assertEqual(body["title"], "M5.1 offshore")
        self.assertEqual(body["url"], "https://earthquake.usgs.gov/example")
        self.assertEqual((body["lat"], body["lon"]), (38.5, -122.8))

    def test_a_malformed_id_is_refused_without_touching_the_store(self):
        # The id arrives from a document, and a document is not a trusted source
        # of identifiers.
        for bad in ("../../etc/passwd", "NOTHEX0123456789", "a1b2", "a1b2c3d4e5f6071%"):
            self.assertEqual(self.client.get(f"/api/event/{bad}").status_code, 404, bad)

    def test_a_well_formed_id_the_corpus_does_not_hold(self):
        response = self.client.get(f"/api/event/{ABSENT}")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "no event with that id")

    def test_a_replayed_point_does_not_open_a_row_collected_later(self):
        # Lookahead in a smaller costume: the point was plotted on an as-of
        # document, so its evidence must be read as of the same instant.
        before = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.now - 86400))
        self.assertEqual(self.client.get(f"/api/event/{QUAKE}?at={before}").status_code, 404)

    def test_a_replayed_point_opens_a_row_already_collected(self):
        after = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.now + 86400))
        self.assertEqual(self.client.get(f"/api/event/{QUAKE}?at={after}").status_code, 200)

    def test_an_unparseable_instant_is_a_bad_request_not_a_miss(self):
        self.assertEqual(self.client.get(f"/api/event/{QUAKE}?at=notatime").status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
