from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts import morning_ritual as r
from scripts.service import Service

DAY = datetime(2026,12,19,9,tzinfo=timezone(timedelta(hours=8)))
ART = Path(__file__).resolve().parents[1] / 'qml/result-art'


class TestZodiac(unittest.TestCase):
    def test_28_stable_distinct_days_and_sign_bound_illustration(self):
        for i,sign in enumerate(r.SIGNLIST,1):
            faces=[r.face('fortune',True,(DAY+timedelta(days=n)).date().isoformat(),sign) for n in range(28)]
            self.assertEqual(28,len({face['detail'] for face in faces}))
            self.assertTrue(all(a['title']!=b['title'] for a,b in zip(faces,faces[1:])))
            self.assertEqual({f'zodiac-{i:02d}'},{face['artKey'] for face in faces})
            self.assertTrue((ART/f'zodiac-{i:02d}.webp').is_file())
            self.assertEqual(faces[0],r.face('fortune',True,'2026-12-19',sign))
        day=[r.face('fortune',True,'2026-12-19',sign) for sign in r.SIGNLIST]
        self.assertEqual(12,len({f['title'] for f in day}))
        self.assertEqual(12,len({f['detail'] for f in day}))
        self.assertEqual(12,len({f['artKey'] for f in day}))
        self.assertEqual({},r.face('fortune',True,'2026-12-19',''))
        self.assertEqual({},r.face('fortune',True,'2026-13-19','双鱼座'))

    def test_actual_settings_and_read_legacy_reopen(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            now = DAY
            svc = Service(root,poll=False,clock=lambda: now)
            self.assertEqual({'needsSign':True},svc.call('ritual.reveal',{'kind':'fortune'}))
            # Existing boolean fortune state in old ritual file remains valid.
            from scripts.morning import write_json
            write_json(root/'ritual.json', {'date':'2026-12-19','cards':{'fortune':True,'tarot':6,'clock':8,'draw':2}})
            a=svc.call('settings.save',{'config':{'sign':'白羊座'},'revision':0})
            old=svc.call('edition.read',{})['cards']
            self.assertTrue(old['fortune']['detail'].startswith('白羊座 · 星笺'))
            self.assertEqual('tarot-07',old['tarot']['artKey'])
            self.assertEqual('VIII',old['clock']['roman'])
            self.assertEqual('draw-03',old['draw']['artKey'])
            a=svc.call('settings.save',{'config':{'sign':'双鱼座'},'revision':a['revision']})
            new=svc.call('ritual.reveal',{'kind':'fortune'})['face']
            self.assertEqual('zodiac-12',new['artKey'])
            self.assertEqual(svc.call('edition.read',{})['cards']['fortune'],new)
            svc.close()
            svc=Service(root,poll=False,clock=lambda: now)
            self.assertEqual(svc.call('edition.read',{})['cards']['fortune'],new)
            now += timedelta(days=1)
            self.assertEqual({},svc.call('edition.read',{})['cards'])
            future=svc.call('ritual.reveal',{'kind':'fortune'})['face']
            self.assertNotEqual(future['title'],new['title'])
            self.assertEqual(new['artKey'],future['artKey'])
            svc.close()
