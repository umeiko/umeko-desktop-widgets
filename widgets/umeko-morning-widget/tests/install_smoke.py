"""Real Umeko host manager + imported ZIP + native Widget button, isolated fixture.

QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software python reader/install_smoke.py HOST ZIP
"""
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import argparse
import importlib.util
import json
import os
import sys
from unittest.mock import patch

from PySide6.QtCore import QObject, Property, QMetaObject, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine


class Sdk(QObject):
    """Same minimal adapter shape as DesktopPluginSurface going to real manager."""
    response = Signal(str, 'QVariant')
    event = Signal(str, 'QVariant')
    changed = Signal()

    def __init__(self, manager):
        super().__init__(); self.manager = manager
        manager.response.connect(self.response.emit)
        manager.event.connect(self.event.emit)
        manager.pageChanged.connect(self.changed.emit)

    @Property(bool, notify=changed)
    def active(self):
        return bool(self.manager.page.get('id'))

    @Property(str, constant=True)
    def language(self):
        return 'zh'

    @Slot(str, 'QVariantMap', result=str)
    def call(self, method, arguments):
        return self.manager.call(method, json.dumps(arguments, ensure_ascii=False))


def check(root, archive, *, active_uninstall=False, kill_worker=False, retry_cleanup=False):
    fixture_path = root / 'tests' / 'test_desktop_plugins.py'
    sys.path.insert(0, str(root))
    spec = importlib.util.spec_from_file_location('host_fixture', fixture_path)
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    from umeko_plugin_sdk.packages import inspect_archive
    from app.desktop_plugins import DesktopPlugins
    m = inspect_archive(archive)
    identifier = m['id']
    assert 'window' not in m and 'process.execute' in m['permissions']
    app = QGuiApplication([])
    engine = QQmlEngine()

    def wait(condition, label, timeout=12):
        end = monotonic() + timeout
        while monotonic() < end:
            app.processEvents()
            if condition(): return
            sleep(.01)
        raise AssertionError(label)

    with TemporaryDirectory(prefix='umeko-morning-a-smoke-') as tmp:
        host = fixture.Host(Path(tmp))
        # Suppress unrelated built-in services in this synthetic profile.
        plugins = host.store.directory/'desktop-plugins'
        plugins.mkdir(parents=True)
        (plugins/'settings.json').write_text(json.dumps({'enabled': {
            'desktop-pet': False, 'global-agents': False, 'scheduled-tasks': False
        }}), encoding='utf-8')
        mgr = DesktopPlugins(host)
        errors = []
        mgr.event.connect(lambda topic, data: errors.append(data) if topic == 'morning.reader.error' else None)
        done = {}
        mgr.managed.connect(lambda token, value: done.__setitem__(token, value))
        try:
            token = mgr.importZip(QUrl.fromLocalFile(str(archive)).toString())
            wait(lambda: token in done, 'ZIP import timed out')
            assert done[token]['ok'], done[token]
            assert not mgr.enabled(identifier)
            install = mgr.path(identifier)
            assert install.is_dir()
            for relative in m['executables']['morning-reader'].values():
                assert (install/relative).is_file()
            state = mgr.worker_state(identifier)
            (state/'editions').mkdir(parents=True)
            now = datetime.now().astimezone()
            prior = (now - timedelta(days=1)).replace(hour=16, minute=0, second=0)
            (state/'editions'/f'{now.date()}.json').write_text(json.dumps({
                'date':str(now.date()), 'time':'09:00', 'newsAsOf':prior.isoformat(),
                'newsFromCache':True, 'news':[{'title':'Umeko Morning A 原生安装验证',
                    'source':'本地合成测试', 'summary':'不是用户的真实数据。', 'url':'https://example.org/story'}],
                'failed':[], 'sourceCount':1, 'selection':'local'
            }, ensure_ascii=False), encoding='utf-8')
            mgr.setEnabled(identifier, True)
            wait(lambda: mgr.workers.get(identifier, {}).get('ready'), 'worker failed to initialize')
            assert mgr.openPage(identifier)
            if os.name=='nt':
                from app.windows_job import scoped_job_active
                tree=mgr._retiring[identifier][-1]
                assert tree.job is not None, 'Win32 process scope was not created'
                initial_count=scoped_job_active(tree.job)
            sdk = Sdk(mgr)
            comp = QQmlComponent(engine, QUrl(mgr.page['url']))
            widget = comp.createWithInitialProperties({'sdk': sdk})
            assert widget is not None, [e.toString() for e in comp.errors()]
            button = widget.findChild(QObject, 'morningOpenReader')
            assert button is not None
            wait(lambda: button.property('visible') and button.property('enabled'), 'Open reader action not exposed')
            assert QMetaObject.invokeMethod(button, 'clicked'), 'Could not invoke Widget button'
            wait(lambda: bool(list(state.glob('reader-*'))), 'reader was not launched from installed Widget')
            spool = next(state.glob('reader-*'))
            # First read request and several poll cycles: the bundled QML has
            # to instantiate its Window for the IPC to happen.
            wait(lambda: not widget.property('running'), 'reader.open did not reply')
            mgr.closePage()
            def saw_reader_use_rpc():
                if not spool.exists() or errors:
                    raise AssertionError((errors, 'helper exited or could not load QML'))
                # This side of the spool is read-only. A request can disappear
                # between listing and reading when the worker serves it.
                for f in spool.glob('rq-*.json'):
                    try:
                        if json.loads(f.read_text(encoding='utf-8')).get('method') == 'edition.read':
                            return True
                    except (OSError, ValueError):
                        pass
                for f in spool.glob('rs-*.json'):
                    try:
                        reply = json.loads(f.read_text(encoding='utf-8'))
                        if reply.get('result', {}).get('edition', {}).get('date') == str(now.date()):
                            return True
                    except (OSError, ValueError):
                        pass
                return False
            wait(saw_reader_use_rpc, 'native QML did not request the fixture edition', timeout=22)
            if os.name=='nt':
                assert scoped_job_active(tree.job)>initial_count, 'The reader was not in its widget-specific Job' 
            process = mgr.workers[identifier]['process']
            finished = []
            process.finished.connect(lambda *args: finished.append(args))
            if kill_worker:
                process.kill()
                wait(lambda: bool(finished), 'forced worker process did not exit')
            if retry_cleanup:
                with patch('app.widget_uninstall.clean_package', return_value=False):
                    assert mgr.uninstall(identifier)
                    wait(lambda: not mgr.busy, 'simulated file lock did not settle')
                assert '卸载待完成' in mgr.status
                saved=json.loads(mgr.registry.read_text(encoding='utf-8'))
                assert identifier in saved['installed'] and identifier in saved['uninstallPending']
                assert not mgr.enabled(identifier) and install.exists()
                mgr.close()
                # Qt can deliver finished after close() returns; model a completed shutdown.
                wait(lambda: bool(finished), 'old worker did not exit before restart')
                mgr=DesktopPlugins(host)
                assert identifier in mgr.entries and not mgr.enabled(identifier)
                assert not mgr.openPage(identifier) and not mgr.call_for(identifier,'reader.open','{}')
            if not active_uninstall:
                mgr.setEnabled(identifier, False)  # Immediately uninstall, without sleeping.
            assert mgr.uninstall(identifier), mgr.status
            assert mgr.busy and identifier in mgr.entries
            assert not mgr.enabled(identifier)
            assert not mgr.openPage(identifier)
            assert not mgr.call_for(identifier,'reader.open','{}')
            assert not mgr.uninstall(identifier), 'duplicate request should not start another deletion'
            wait(lambda: not mgr.busy, 'asynchronous uninstall did not complete')
            assert finished, 'original Widget worker did not exit'
            assert identifier not in mgr.entries, 'uninstall kept the Widget registered'
            assert not install.exists(), 'uninstall kept the Widget install directory'
            saved=json.loads(mgr.registry.read_text(encoding='utf-8'))
            assert identifier not in saved['installed'] and identifier not in saved.get('uninstallPending',[])
            assert (state/'editions'/f'{now.date()}.json').exists(), 'uninstall should retain edition state'
            print(f'PASS installed; native QML edition RPC; precise scoped stop; package and registry removed; edition retained [active={active_uninstall}, kill={kill_worker}, retry={retry_cleanup}]')
        finally:
            mgr.close()
            app.processEvents()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('host', type=Path)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--uninstall-active', action='store_true')
    parser.add_argument('--kill-worker', action='store_true')
    parser.add_argument('--retry-cleanup', action='store_true')
    opts = parser.parse_args()
    check(opts.host.resolve(strict=True), opts.archive.resolve(strict=True), active_uninstall=opts.uninstall_active, kill_worker=opts.kill_worker, retry_cleanup=opts.retry_cleanup)
