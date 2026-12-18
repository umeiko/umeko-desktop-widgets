from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch

from scripts import morning_ritual

from scripts.service import Service, slots


class CoreTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.now = datetime(2026, 12, 18, 16).astimezone()
        self.elapsed = 0
        self.blob = ('<rss><channel><item><title>First</title><link>https://example.org/a</link>'
                     f'<pubDate>{self.now.isoformat()}</pubDate></item></channel></rss>').encode()
        self.release = Event()
        self.addCleanup(self.release.set)
        self.s = self.make()
        self.events = []
        self.s.publish = self.events.append

    def make(self, fetch=None):
        svc = Service(self.base, poll=False, clock=lambda: self.now,
                      elapsed=lambda: self.elapsed, fetch=fetch or (lambda _: self.blob))
        self.addCleanup(svc.close)
        return svc

    def save(self, **opts):
        view = self.s.call('settings.get', {})
        return self.s.call('settings.save', dict(revision=view['revision'], config={**view['config'], **opts}))

    def join(self):
        end = monotonic() + 3
        while self.s.running and monotonic() < end:
            sleep(.005)
        self.assertFalse(self.s.running)

    def archive(self):
        return self.s.call('edition.read', {})['edition']

    def test_timing(self):
        day = (self.now + timedelta(days=1)).date()
        a, b, c = slots(day, '09:00')
        self.assertEqual(datetime.fromtimestamp(a).hour, 16)
        self.assertEqual(datetime.fromtimestamp(b).hour, 7)
        self.assertEqual(datetime.fromtimestamp(c).hour, 9)

    def test_restart_prebuild_and_due_fallback_while_refresh_hangs(self):
        self.save(automatic=True, subscriptions=['https://example.org/feed'])
        self.s.archive.mkdir()
        (self.s.archive / f'{self.now.date()}.json').write_text(
            '{"date":"' + str(self.now.date()) + '","news":[]}')
        self.s.tick()
        self.join()
        self.assertNotIn(str(self.now.date() + timedelta(days=1)), self.s.dates())
        self.now = self.now.replace(hour=7) + timedelta(days=1)
        self.s = self.make(lambda url: self.release.wait(2) and self.blob or b'')
        self.s.tick()
        self.assertTrue(self.s.running)
        self.now = self.now.replace(hour=9)
        self.s.tick()
        result = self.archive()
        self.assertTrue(result['newsFromCache'])
        self.assertEqual([row['title'] for row in result['news']], ['First'])
        self.assertEqual(datetime.fromisoformat(result['newsAsOf']).hour, 16)
        self.release.set()
        self.join()
        self.s.tick()
        self.assertEqual(self.archive(), result)

    def test_manual_late_cannot_overwrite_deadline_edition(self):
        self.save(automatic=True, subscriptions=['https://example.org/feed'])
        self.s.tick()
        self.join()
        self.now += timedelta(hours=16)
        self.s.fetch = lambda _: self.release.wait(2) and self.blob or b''
        self.assertTrue(self.s.call('edition.generate', {})['accepted'])
        self.now = self.now.replace(hour=9)
        self.s.tick()
        initial = self.archive()
        self.assertTrue(initial['newsFromCache'])
        self.release.set()
        self.join()
        self.assertEqual(self.archive(), initial)
        self.assertTrue(self.s.call('edition.generate', {})['alreadyPublished'])

    def test_explicit_refresh_may_replace_only_the_edition_it_started_from(self):
        self.save(subscriptions=['https://example.org/feed'])
        self.assertTrue(self.s.call('edition.generate', {})['accepted'])
        self.join()
        before = self.archive()
        self.now += timedelta(minutes=15)
        self.blob = self.blob.replace(b'First', b'Refreshed')
        self.assertTrue(self.s.call('edition.refresh', {})['accepted'])
        self.join()
        self.assertEqual([r['title'] for r in self.archive()['news']], ['Refreshed'])
        self.assertNotEqual(self.archive()['newsAsOf'], before['newsAsOf'])

    def test_two_views_cas_and_no_generation_on_save(self):
        x = self.s.call('settings.get', {})
        y = self.s.call('settings.get', {})
        x['config']['time'] = '09:45'
        y['config']['time'] = '07:15'
        self.assertEqual(self.s.call('settings.save', x)['revision'], 1)
        v = self.s.call('settings.save', y)
        self.assertTrue(v['conflict'])
        self.assertEqual(v['config']['time'], '09:45')
        self.assertFalse(self.s.running)
        self.assertEqual(self.make().call('settings.get', {})['revision'], 1)

    def test_ritual_display_toggles_preserve_generation_archive_and_daily_choices(self):
        from scripts import morning
        with self.assertRaises(ValueError):
            morning.settings({'showFortune': 1})
        flags = {'fortune': 'showFortune', 'tarot': 'showTarot', 'draw': 'showDraw'}
        self.assertEqual(self.s.call('edition.read', {})['ritualVisibility'],
                         dict.fromkeys(flags, True))
        self.save(sign='白羊座', subscriptions=['https://example.org/feed'])
        for kind, flag in flags.items():
            self.save(**{flag: False})
            self.assertEqual(self.s.call('edition.read', {})['ritualVisibility'],
                             {name: name != kind for name in flags})
            self.save(**{flag: True})
        self.assertFalse(self.s.running)
        self.s.fetch = lambda _: self.release.wait(2) and self.blob or b''
        self.assertTrue(self.s.call('edition.generate', {})['accepted'])
        self.assertTrue(self.s.running)
        jobs = dict(self.s.jobs)
        self.s.plan[(self.now.date(), 'catchup')] = (1, 100)
        plan = dict(self.s.plan)
        cards = {k: self.s.call('ritual.reveal', {'kind': k})['face'] for k in flags}
        ritual = (self.base / 'ritual.json').read_bytes()
        self.save(**dict.fromkeys(flags.values(), False))
        self.assertEqual(self.s.jobs, jobs)
        self.assertEqual(self.s.plan, plan)
        self.assertEqual((self.base / 'ritual.json').read_bytes(), ritual)
        self.release.set()
        self.join()
        before = self.archive()
        self.assertEqual([r['title'] for r in before['news']], ['First'])
        self.s = self.make()
        self.assertEqual(self.s.call('edition.read', {})['ritualVisibility'],
                         dict.fromkeys(flags, False))
        self.assertEqual(self.s.call('edition.read', {})['cards'], cards)
        self.save(**dict.fromkeys(flags.values(), True))
        self.assertEqual(self.s.call('edition.read', {})['ritualVisibility'],
                         dict.fromkeys(flags, True))
        self.assertEqual(self.archive(), before)
        self.assertEqual((self.base / 'ritual.json').read_bytes(), ritual)
        self.assertFalse(self.s.running)

    def test_stale_manual_cannot_publish_after_config_saved(self):
        self.s.fetch = lambda _: self.release.wait(2) and self.blob or b''
        self.save(subscriptions=['https://example.org/feed'])
        self.s.call('edition.generate', {})
        self.save(subscriptions=['https://example.net/feed'])
        self.release.set()
        self.join()
        self.assertEqual(self.archive(), {})

    def test_network_fail_reports_and_backoff(self):
        self.save(automatic=True, subscriptions=['https://example.org/feed'])
        self.s.fetch = lambda _: b'not xml'
        self.s.tick()
        self.join()
        initial = self.s.serial
        self.s.tick()
        self.assertEqual(initial, self.s.serial)
        self.elapsed += 120
        self.s.tick()
        self.join()
        self.assertEqual(initial + 2, self.s.serial)
        self.assertEqual(self.archive(), {})

    def test_corrupt_archive_not_a_published_edition(self):
        self.s.archive.mkdir()
        (self.s.archive / f'{self.now.date()}.json').write_text('{')
        self.assertEqual(self.s.call('edition.list', {})['dates'], [])
        self.save(subscriptions=['https://example.org/feed'])
        self.assertTrue(self.s.call('edition.generate', {})['accepted'])
        self.join()
        self.assertEqual(self.archive()['date'], str(self.now.date()))

    def test_disabled_scheduler_and_clock_sign(self):
        self.s.tick()
        self.assertFalse(self.s.running)
        self.assertTrue(self.s.call('ritual.reveal', {'kind':'fortune'})['needsSign'])
        self.save(sign='白羊座')
        first = self.s.call('ritual.reveal', {'kind':'fortune'})
        self.assertEqual(first, self.s.call('ritual.reveal', {'kind':'fortune'}))

    def test_clock_only_after_timing_card_in_same_pool_then_persists(self):
        self.assertTrue(self.s.call('ritual.clock', {})['needsClockCard'])
        with patch.object(morning_ritual, 'randbelow', side_effect=[6, 7]):
            tarot = self.s.call('ritual.reveal', {'kind': 'tarot'})['face']
            self.assertEqual(tarot['artKey'], 'tarot-07')
            clock = self.s.call('ritual.clock', {})['face']
        self.assertEqual(clock['roman'], 'VII')
        self.s = self.make()
        self.assertEqual(self.s.call('ritual.clock', {})['face'], clock)
        self.assertEqual(self.s.call('edition.read', {})['cards']['clock'], clock)
        self.now += timedelta(days=1)
        self.assertTrue(self.s.call('ritual.clock', {})['needsClockCard'])
