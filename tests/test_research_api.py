"""Research query and local web regression checks: python -m unittest discover -s tests."""
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from worldmonitor import api
from worldmonitor.config import Config
from worldmonitor.model import Event
from worldmonitor.research import search, series
from worldmonitor.store import Store


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store = Store(Config(data_dir=Path(self.tmp.name)))
        self.previous = api._store
        api._store = self.store
        self.client = TestClient(api.app)
        now = time.time()
        self.store.insert_events([
            Event('wanted', now - 3600, 'rss', 'headline', 'Iran shipping report', .3, region='MIDDLE_EAST'),
            Event('other', now - 3600, 'rss', 'headline', 'France shipping report', .3, region='EUROPE'),
            Event('old', now - 10 * 86400, 'rss', 'headline', 'Iran shipping report', .3, region='MIDDLE_EAST'),
        ])
        with sqlite3.connect(self.store.cfg.db_path) as conn:
            conn.execute("INSERT OR IGNORE INTO event_entities (uid, entity, kind) VALUES ('wanted', 'IRAN', 'actor')")

    def tearDown(self):
        self.client.close()
        api._store = self.previous
        self.tmp.cleanup()

    def test_entity_search_and_facets(self):
        for q in ('', 'shipping'):
            result = search(self.store, q, entity='iran', sources=['rss'], regions=['MIDDLE_EAST'], categories=['headline'])
            self.assertEqual([h['uid'] for h in result['hits']], ['wanted'])
        self.assertEqual(search(self.store, 'shipping', entity='IRAN', regions=['EUROPE'])['returned'], 0)

    def test_entity_series_counts_once(self):
        points = series(self.store, entity='iran', source='rss', region='MIDDLE_EAST', category='headline')
        self.assertEqual(sum(count for _, count in points), 1)

    def test_search_preserves_publisher_image(self):
        import json
        with sqlite3.connect(self.store.cfg.db_path) as conn:
            conn.execute("UPDATE events SET raw = ? WHERE uid = 'wanted'",
                         (json.dumps({"image": "https://example.org/report.jpg"}),))
        hits = self.client.get('/api/search?days=1').json()['hits']
        by_id = {hit['uid']: hit for hit in hits}
        self.assertEqual(by_id['wanted']['image_url'], 'https://example.org/report.jpg')
        self.assertIsNone(by_id['other']['image_url'])

    def test_invalid_api_bounds(self):
        for url in ('search?limit=-1', 'search?limit=501', 'search?days=nan', 'entity/IRAN?days=0', 'spikes?hours=0', 'series?bucket_hours=0', 'series?days=inf', 'leadlag?a=x&b=y&max_lag=-1'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get('/api/' + url).status_code, 422)

    def test_invalid_instants(self):
        for endpoint in ('snapshot', 'replay', 'escalation'):
            for value in ('nan', 'inf', '1e300', 'invalid'):
                with self.subTest(endpoint=endpoint, value=value):
                    self.assertEqual(self.client.get(f'/api/{endpoint}', params={'at': value}).status_code, 400)

    def test_preview_assets_and_console(self):
        for path in ('/', '/preview/', '/preview/app.js', '/preview/style.css', '/preview/coastlines.js'):
            self.assertEqual(self.client.get(path).status_code, 200)
        self.assertIn('AETHERWATCH', self.client.get('/preview/').text)
        self.assertEqual(self.client.get('/api/search', params={'entity': 'IRAN'}) .json()['returned'], 1)


if __name__ == '__main__':
    unittest.main()
