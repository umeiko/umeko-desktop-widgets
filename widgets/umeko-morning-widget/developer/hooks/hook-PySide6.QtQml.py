"""Collect only the transitive QML imports used by Morning (Basic style)."""
from pathlib import PurePosixPath
from PyInstaller.utils.hooks.qt import add_qt6_dependencies, pyside6_library_info

MODULES = {'QtQml', 'QtQml/Models', 'QtQml/WorkerScript',
           'QtQuick', 'QtQuick/Window', 'QtQuick/Layouts', 'QtQuick/Templates',
           'QtQuick/Controls', 'QtQuick/Controls/impl',
           'QtQuick/Controls/Basic', 'QtQuick/Controls/Basic/impl'}


def allowed(destination):
    path = PurePosixPath(destination.replace('\\','/'))
    parts = path.parts
    if 'qml' not in parts:
        return False
    module = '/'.join(parts[parts.index('qml')+1:])
    return module in MODULES


hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
qml_binaries, qml_datas = pyside6_library_info.collect_qtqml_files()
binaries += [row for row in qml_binaries if allowed(row[1])]
datas += [row for row in qml_datas if allowed(row[1])]
