"""Standalone native reader executable entry; no Umeko controller import."""
from argparse import ArgumentParser
from pathlib import Path
import json
import os
import re
from time import monotonic
from uuid import uuid4
from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot, QMetaObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent
from PySide6.QtQuick import QQuickWindow


class Bridge(QObject):
    event = Signal(str, 'QVariant')
    response = Signal(str, 'QVariant')
    activeChanged = Signal()

    def __init__(self, spool, language, lease=False):
        super().__init__()
        self.spool = spool
        self.pending = {}
        self.last_event = 0
        self.lang = language
        self.lease = lease
        self.lease_id = 0
        self.lease_seen = monotonic()
        self.abandoned = False
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self.poll)
        self.timer.start()

    @Property(bool, notify=activeChanged)
    def active(self):
        return self.spool.is_dir()

    @Property(str, constant=True)
    def language(self):
        return self.lang

    @Slot(str, 'QVariantMap', result=str)
    def call(self, method, arguments):
        if not self.active or len(self.pending) >= 8: return ''
        rid = uuid4().hex
        packet = json.dumps({'method':method,'arguments':arguments}, ensure_ascii=False, allow_nan=False)
        if len(packet.encode('utf-8')) > 16*1024: return ''
        tmp = self.spool / ('rq-' + rid + '.tmp')
        try:
            tmp.write_text(packet, encoding='utf-8')
            tmp.replace(tmp.with_suffix('.json'))
        except OSError:
            return ''
        self.pending[rid] = monotonic() + 7
        return rid

    def poll(self):
        if not self.active:
            QGuiApplication.quit()
            return
        if self.lease:
            try:
                with (self.spool/'lease.json').open('rb') as fp:
                    stamp = json.loads(fp.read(512)).get('sequence')
                if type(stamp) is int and stamp > self.lease_id:
                    self.lease_id, self.lease_seen = stamp, monotonic()
            except (OSError, ValueError, AttributeError):
                pass
            if monotonic() - self.lease_seen >= 2.5:
                self.abandoned = True
                QGuiApplication.quit()
                return
        for rid, until in list(self.pending.items()):
            path = self.spool / ('rs-' + rid + '.json')
            try:
                if path.is_file():
                    with path.open('rb') as fp:
                        text = fp.read(256*1024 + 1)
                    if len(text) > 256*1024: raise ValueError('Oversize')
                    answer = json.loads(text)
                    path.unlink(missing_ok=True)
                elif monotonic() >= until:
                    answer = {'ok':False, 'error':'早报服务没有响应'}
                else:
                    continue
            except (OSError, ValueError):
                answer = {'ok':False, 'error':'早报服务返回无效'}
            self.pending.pop(rid, None)
            self.response.emit(rid,answer)
        ev = self.spool / 'event.json'
        try:
            with ev.open('rb') as fp:
                data = json.loads(fp.read(8192))
            if data.get('id',0) > self.last_event:
                self.last_event = data['id']
                self.event.emit('morning.updated',data['value'])
        except (OSError, ValueError, KeyError):
            pass


def main():
    parser = ArgumentParser()
    parser.add_argument('--queue', required=True)
    parser.add_argument('--qml', required=True)
    parser.add_argument('--lease', action='store_true')
    parser.add_argument('--language', default='zh', choices=['zh','en'])
    args = parser.parse_args()
    queue = Path(args.queue).resolve(strict=True)
    source = Path(args.qml).resolve(strict=True)
    if not queue.is_dir() or source.name != 'MorningReader.qml':
        raise ValueError('Invalid reader inputs')
    os.environ['QT_QUICK_CONTROLS_STYLE'] = 'Basic'
    app = QGuiApplication([])
    engine = QQmlEngine()
    bridge = Bridge(queue,args.language,args.lease)
    component = QQmlComponent(engine,QUrl.fromLocalFile(str(source)))
    reader = component.createWithInitialProperties({'bridge':bridge})
    if reader is None:
        raise RuntimeError([e.toString() for e in component.errors()])
    if not QMetaObject.invokeMethod(reader,'present'):
        raise RuntimeError('No native reader presentation')
    try:
        return app.exec()
    finally:
        if bridge.abandoned:
            clean_abandoned_spool(queue)


def clean_abandoned_spool(queue):
    """Best effort, protocol files only; never recursively delete a supplied path."""
    if not re.fullmatch(r'reader-[a-z0-9_]{8}', queue.name):
        return
    allowed = {'lease.json', 'lease.tmp', 'event.json', 'event.tmp'}
    try:
        for item in queue.iterdir():
            if not item.is_symlink() and (item.name in allowed or re.fullmatch(
                    r'(?:rq|rs)-[0-9a-f]{32}\.(?:json|tmp)', item.name)):
                item.unlink(missing_ok=True)
        queue.rmdir()  # Fails safely if unexpected content is present.
    except OSError:
        pass


if __name__ == '__main__':
    raise SystemExit(main())
