"""Application-wide scheduler. No Qt imports; all writes are under one lock."""
from datetime import date, datetime, time, timedelta
from pathlib import Path
from threading import Event, RLock, Thread
from time import monotonic

from . import morning, morning_ritual

RETRY = (120, 300, 900)
TIMEOUT = 90
WORKER_LIMIT = 2


def slots(day, hhmm):
    due = datetime.combine(day, time.fromisoformat(hhmm))
    prebuild = datetime.combine(day - timedelta(days=1), time(16))
    return tuple(x.astimezone().timestamp() for x in
                 (prebuild, due - timedelta(hours=2), due))


class Service:
    def __init__(self, base, *, clock=None, elapsed=monotonic, fetch=morning.download,
                 publish=None, english=False, local_sections=None, poll=True):
        self.base = Path(base)
        self.archive = self.base / 'editions'
        self.cfg_path = self.base / 'preferences.json'
        self.appearance_path = self.base / 'reader-appearance.json'
        self.clock = clock or (lambda: datetime.now().astimezone())
        self.elapsed, self.fetch, self.english = elapsed, fetch, english
        self.publish = publish or (lambda data: None)
        self.local_sections = local_sections
        self.stop = Event()
        self.lock = RLock()
        self.jobs = {}
        self.running = set()
        self.plan = {}
        self.serial = 0
        self.error = ''
        appearance = self.read(self.appearance_path)
        self.reader_theme = 'dark' if appearance.get('theme') == 'dark' else 'light'
        saved = self.read(self.cfg_path)
        try:
            self.cfg = morning.settings(saved.get('config', {}))
        except ValueError:
            self.cfg = morning.settings({})
            self.error = '早报设置无法读取，已使用默认设置'
        self.revision = saved.get('revision', 0)
        if type(self.revision) is not int or self.revision < 0:
            self.revision = 0
        self.timer = None
        if poll:
            self.timer = Thread(target=self.loop, daemon=True, name='morning-scheduler')
            self.timer.start()

    def loop(self):
        while not self.stop.is_set():
            try:
                self.tick()
            except (OSError, ValueError):
                with self.lock:
                    self.error = '暂时无法读取或保存早报'
            self.stop.wait(15)

    def close(self):
        self.stop.set()
        if self.timer:
            self.timer.join(2)

    def read(self, path):
        try:
            value = morning.read_json(path, {})
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def settings_view(self):
        return dict(config=dict(self.cfg, subscriptions=list(self.cfg['subscriptions'])),
                    revision=self.revision, presets=list(morning.PRESETS),
                    signs=list(morning_ritual.SIGNLIST),
                    capabilities=dict(todos=bool(self.local_sections), recap=bool(self.local_sections),
                                      ai=False, persona=False, petReminder=False))

    def notify(self):
        if not self.stop.is_set():
            self.publish({'revision': self.revision, 'busy': bool(self.jobs), 'error': self.error})

    def dates(self):
        return [day for day in morning.editions(self.archive)
                if morning.read_edition(self.archive, day)]

    def draft(self, target):
        val = self.read(self.base / 'drafts' / (target.isoformat() + '.json'))
        if val.get('fingerprint') == morning.news_fingerprint(self.cfg, self.english):
            data = val.get('edition')
            if isinstance(data, dict) and data.get('date') == target.isoformat():
                return data
        return {}

    def phase_already_saved(self, target, phase):
        row = self.read(self.base / 'drafts' / (target.isoformat() + '.json'))
        return bool(self.draft(target) and row.get('phase') == phase)

    def commit(self, draft, now, *, cached, replace=None):
        current = morning.read_edition(self.archive, now.date())
        if current != (replace or {}):
            return False
        # Missing host integrations stay absent, not represented by fabricated data.
        cfg = dict(self.cfg, recap=False, todos=False)
        edition = morning.publish_draft(draft, cfg, now, (), cached=cached)
        if self.local_sections:
            edition.update(self.local_sections(self.cfg, now))
        morning.write_json(self.archive / (now.date().isoformat() + '.json'), edition)
        for old in self.dates()[morning.DAYS:]:
            (self.archive / (old + '.json')).unlink(missing_ok=True)
        self.error = ''
        self.notify()
        return True

    def start(self, target, phase, now, *, replace=None):
        key = (target, phase)
        count, after = self.plan.get(key, (0, 0))
        if self.stop.is_set() or len(self.running) >= WORKER_LIMIT or key in self.jobs:
            return False
        if phase not in ('manual', 'catchup', 'user-refresh') and self.phase_already_saved(target, phase):
            return False
        if phase not in ('manual', 'user-refresh') and self.elapsed() < after:
            return False
        self.serial += 1
        serial, cfg = self.serial, self.settings_view()['config']
        self.jobs[key] = (serial, self.elapsed())
        self.running.add(serial)

        def build():
            result = {}
            try:
                result = morning.prepare_news(self.archive, cfg, now, target, self.english,
                                              fetch=self.fetch)
            except (OSError, ValueError, TypeError):
                pass
            finally:
                with self.lock:
                    self.running.discard(serial)
                    if self.stop.is_set() or self.jobs.get(key, (None,))[0] != serial:
                        return
                    del self.jobs[key]
                    try:
                        self.complete(key, result, count, replace=replace)
                    except (OSError, ValueError, KeyError, TypeError):
                        self.retry(key, count)
                    self.notify()
        try:
            Thread(target=build, daemon=True, name='morning-prepare').start()
        except RuntimeError:
            self.jobs.pop(key, None)
            self.running.discard(serial)
            return False
        return True

    def retry(self, key, count):
        if key[1] in ('manual', 'catchup', 'user-refresh'):
            self.error = '暂未取得新闻，已保留现有早报'
        self.plan[key] = (count + 1, self.elapsed() + RETRY[count] if count < len(RETRY) else float('inf'))

    def complete(self, key, data, count, *, replace=None):
        target, phase = key
        now = self.clock()
        # Guard all phases, including a manual fetch that was still in-flight when
        # a previous draft was atomically promoted by tick at the deadline.
        if target < now.date() or morning.read_edition(self.archive, target) != (replace or {}):
            return
        if not data.get('newsAsOf') or (data['sourceCount'] and len(data['failed']) == data['sourceCount']):
            self.retry(key, count)
            return
        if phase == 'user-refresh':
            if replace and target == now.date():
                new_stamp = datetime.fromisoformat(data['newsAsOf'])
                old_stamp = datetime.fromisoformat(replace['newsAsOf'])
                if new_stamp > old_stamp and len(data['failed']) <= len(replace.get('failed', [])):
                    self.commit(data, now, cached=False, replace=replace)
            return
        if phase in ('manual', 'catchup'):
            if target == now.date():
                self.commit(data, now, cached=False)
            return
        old = self.draft(target)
        # A partial refresh must not displace a complete prebuild.
        if old and len(old.get('failed', [])) < len(data['failed']):
            self.retry(key, count)
            return
        cutoff = datetime.fromisoformat(data['newsAsOf'])
        if old and cutoff <= datetime.fromisoformat(old['newsAsOf']):
            self.retry(key, count)
            return
        morning.write_json(self.base / 'drafts' / (target.isoformat() + '.json'),
                           dict(fingerprint=morning.news_fingerprint(self.cfg, self.english),
                                edition=data, phase=phase))
        self.plan[key] = ((count + 1), float('inf'))

    def tick(self):
        with self.lock:
            if self.stop.is_set():
                return
            now = self.clock()
            today = now.date()
            for key, (_, started) in list(self.jobs.items()):
                if self.elapsed() - started >= TIMEOUT:
                    del self.jobs[key]
                    self.retry(key, self.plan.get(key, (0, 0))[0])
            self.plan = {key: value for key, value in self.plan.items() if key[0] >= today}
            for path in (self.base / 'drafts').glob('????-??-??.json'):
                if path.stem < today.isoformat():
                    path.unlink(missing_ok=True)
            if not self.cfg['automatic']:
                return
            for target in (today, today + timedelta(days=1)):
                if self.cfg['weekdays'] and target.weekday() >= 5:
                    continue
                if morning.read_edition(self.archive, target):
                    continue
                prebuild, refresh, due = slots(target, self.cfg['time'])
                stamp = now.timestamp()
                if stamp >= due:
                    fallback = self.draft(target)
                    if fallback:
                        try:
                            if self.commit(fallback, now, cached=True):
                                continue
                        except (ValueError, KeyError, TypeError):
                            pass
                    if (target, 'manual') not in self.jobs:
                        self.start(target, 'catchup', now)
                elif stamp >= min(prebuild, refresh):
                    self.start(target, 'refresh' if stamp >= refresh else 'prebuild', now)

    def call(self, method, args):
        with self.lock:
            if method == 'settings.get':
                return self.settings_view()
            if method == 'settings.save':
                if type(args.get('revision')) is not int or args['revision'] != self.revision:
                    return dict(self.settings_view(), conflict=True)
                cfg = morning.settings(args.get('config'))
                if cfg != self.cfg:
                    morning.write_json(self.cfg_path, {'revision': self.revision + 1, 'config': cfg})
                    display_only = all(
                        self.cfg[key] == value for key, value in cfg.items()
                        if key not in morning.RITUAL_VISIBILITY.values()
                    )
                    self.revision += 1
                    self.cfg = cfg
                    if not display_only:
                        # Clearing tracked serials invalidates stale worker callbacks.
                        self.jobs.clear()
                        self.plan.clear()
                        self.error = ''
                    self.notify()
                return self.settings_view()
            if method == 'reader.theme.set':
                if set(args) != {'theme'} or args.get('theme') not in ('light', 'dark'):
                    raise ValueError('无效的阅读器主题')
                theme = args['theme']
                if theme != self.reader_theme:
                    morning.write_json(self.appearance_path, {'theme': theme})
                    self.reader_theme = theme
                return {'theme': self.reader_theme}
            today = self.clock().date()
            if method == 'edition.refresh':
                existing = morning.read_edition(self.archive, today)
                return {'accepted': self.start(today, 'user-refresh' if existing else 'manual',
                                               self.clock(), replace=existing or None)}
            if method == 'edition.generate':
                if morning.read_edition(self.archive, today):
                    return {'accepted': False, 'alreadyPublished': True}
                return {'accepted': self.start(today, 'manual', self.clock())}
            if method in ('edition.read', 'edition.list'):
                dates = self.dates()
                result = dict(dates=dates, busy=bool(self.jobs), error=self.error)
                if method == 'edition.read':
                    result['readerTheme'] = self.reader_theme
                    day = args.get('date') or next(iter(dates), '')
                    result['edition'] = morning.read_edition(self.archive, day) if day in dates else {}
                    result['ritualVisibility'] = {
                        kind: self.cfg[key] for kind, key in morning.RITUAL_VISIBILITY.items()
                    }
                    saved = self.cards(today)
                    result['cards'] = {}
                    for kind in ('fortune', 'tarot', 'draw'):
                        if kind in saved:
                            face = morning_ritual.face(kind, saved[kind], str(today), self.cfg['sign'])
                            if face:
                                result['cards'][kind] = face
                    if result['cards'].get('tarot', {}).get('variant') == 'clock' and 'clock' in saved:
                        face = morning_ritual.clock_face(saved['clock'])
                        if face:
                            result['cards']['clock'] = face
                return result
            if method == 'ritual.clock':
                cards = self.cards(today)
                face = morning_ritual.reveal_clock(cards)
                if face is None:
                    return {'needsClockCard': True}
                morning.write_json(self.base / 'ritual.json', {'date': str(today), 'cards': cards})
                return {'face': face}
            if method == 'ritual.reveal':
                kind = args.get('kind')
                if kind not in ('fortune', 'tarot', 'draw'):
                    raise ValueError('未知卡牌')
                cards = self.cards(today)
                if morning_ritual.reveal(kind, str(today), self.cfg['sign'], cards) is None:
                    return {'needsSign': True}
                morning.write_json(self.base / 'ritual.json', {'date': str(today), 'cards': cards})
                return {'face': morning_ritual.face(kind, cards[kind], str(today), self.cfg['sign'])}
            raise ValueError('未知早报操作')

    def cards(self, today):
        saved = self.read(self.base / 'ritual.json')
        cards = saved.get('cards')
        return cards if saved.get('date') == str(today) and isinstance(cards, dict) else {}
