"""Widget-owned native reader: fixed executable, local private spool, no host expansion."""
from pathlib import Path
import json
import os
import platform
import re
import tempfile
import threading
from time import monotonic

_ALLOWED = {'settings.get', 'edition.read', 'edition.list', 'edition.generate',
            'edition.refresh', 'reader.theme.set', 'ritual.reveal', 'ritual.clock'}
_TOKEN = re.compile(r'[0-9a-f]{32}')
_LIMIT = 256 * 1024


def atomic_write(path, packet):
    raw = json.dumps(packet, ensure_ascii=False, allow_nan=False).encode('utf-8')
    if len(raw) > _LIMIT:
        raise ValueError('早报阅读器响应超限')
    scratch = path.with_suffix('.tmp')
    scratch.write_bytes(raw)
    scratch.replace(path)


def read_json(path):
    with path.open('rb') as stream:
        raw = stream.read(_LIMIT + 1)
    if len(raw) > _LIMIT:
        raise ValueError('早报阅读器请求超限')
    return json.loads(raw)


class ReaderLaunch:
    def __init__(self, context, service):
        self.context = context
        self.service = service
        self.root = None
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.session = None
        self.event_id = 0

    def available(self):
        os_key = 'windows' if os.name == 'nt' else 'macos' if platform.system() == 'Darwin' else 'linux'
        arch = 'arm64' if platform.machine().lower() in ('arm64','aarch64') else 'x64'
        spec = getattr(self.context, 'executables', {}).get('morning-reader', {})
        relative = spec.get(f'{os_key}-{arch}')
        if not relative:
            return False
        base = self.context.package_dir.resolve()
        candidate = (base / relative).resolve()
        return candidate.is_relative_to(base) and candidate.is_file()

    def open(self):
        if not self.available() or self.stop.is_set():
            return {'accepted': False, 'error': '阅读器组件未安装'}
        with self.lock:
            if self.session and self.session.is_alive():
                return {'accepted': False, 'alreadyOpen': True}
            self.session = threading.Thread(target=self._launch, daemon=True, name='morning-reader-launch')
            self.session.start()
        return {'accepted': True}

    def publish(self, value):
        with self.lock:
            if self.root:
                self.event_id += 1
                try:
                    atomic_write(self.root / 'event.json', {'id':self.event_id, 'value':value})
                except (OSError, ValueError):
                    pass  # Opens/explicit reloads still query the canonical worker.

    def _launch(self):
        try:
            with tempfile.TemporaryDirectory(prefix='reader-', dir=self.context.state_dir) as folder:
                p = Path(folder)
                with self.lock:
                    self.root = p
                closed = threading.Event()
                dispatch = threading.Thread(target=self._serve, args=(p,closed), daemon=True)
                dispatch.start()
                try:
                    document = self.context.package_dir / 'qml' / 'MorningReader.qml'
                    result = self.context.run_executable('morning-reader',
                        ['--queue', str(p), '--qml', str(document), '--lease'], timeout=21600, limit=16*1024)
                    if result.get('code') and not self.stop.is_set():
                        self.context.publish('morning.reader.error', {'error':'阅读器退出，请重试'})
                finally:
                    closed.set()
                    dispatch.join(1)
                    with self.lock:
                        self.root = None
        except Exception:
            if not self.stop.is_set():
                self.context.publish('morning.reader.error', {'error':'无法启动独立阅读器'})

    def _serve(self, root, closed):
        deadline = 0.0
        sequence = 0
        while not (self.stop.is_set() or closed.wait(.04)):
            now = monotonic()
            if now >= deadline:
                sequence += 1
                try:
                    atomic_write(root / 'lease.json', {'sequence': sequence})
                except OSError:
                    pass  # A Windows reader can briefly hold the lease file.
                deadline = now + .25
            self.serve_one_batch(root)

    def serve_one_batch(self, root):
        for path in sorted(root.glob('rq-*.json'))[:8]:
            key = path.stem[3:]
            if not _TOKEN.fullmatch(key) or path.is_symlink():
                continue
            try:
                request = read_json(path)
                if set(request) != {'method','arguments'} or request['method'] not in _ALLOWED or not isinstance(request['arguments'], dict):
                    raise ValueError('此阅读器操作不受支持')
                response = {'ok':True, 'result':self.service.call(request['method'], request['arguments'])}
            except (OSError, ValueError, TypeError, KeyError):
                response = {'ok':False, 'error':'无法完成此早报操作'}
            try:
                atomic_write(root / ('rs-' + key + '.json'), response)
            except (OSError, ValueError):
                pass
            finally:
                path.unlink(missing_ok=True)
