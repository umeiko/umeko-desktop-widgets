"""Qt UI smoke for authored QML via service shim. Not product host or package."""
from __future__ import annotations
import datetime
import itertools
import pathlib
import sys
import tempfile

from PySide6.QtCore import QObject, Property, Signal, Slot, QTimer, QUrl, QMetaObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent, QQmlExpression, qmlContext
from PySide6.QtTest import QTest
from PySide6.QtQuick import QQuickWindow, QQuickItem
from shiboken6 import wrapInstance, getCppPointer

HERE = pathlib.Path(__file__).absolute().parent
sys.path.insert(0, str(HERE.parent))
from scripts.service import Service
from scripts import morning

class Bridge(QObject):
    response = Signal(str, "QVariant")
    event = Signal(str, "QVariant")
    activeChanged = Signal()

    def __init__(self, root):
        super().__init__()
        self.requests = itertools.count()
        self.service = Service(root, poll=False, clock=lambda: datetime.datetime.now().astimezone(), fetch=lambda *_: None)
        self.service.publish = lambda data: self.event.emit("morning.updated", data)
        self.calls = []
        self.preview_open = None

    @Property(bool, notify=activeChanged)
    def active(self):
        return True

    @Property(str, constant=True)
    def language(self):
        return "zh"

    @Slot(str, "QVariantMap", result=str)
    def call(self, method, args):
        rid = str(next(self.requests))
        self.calls.append((method, args))
        def answer():
            try:
                if method == "reader.open":
                    self.preview_open()
                    result = dict(ok=True, result={"accepted":True})
                else:
                    result = dict(ok=True, result=self.service.call(method, args))
                    if method == "settings.get" and self.preview_open:
                        result["result"]["capabilities"]["reader"] = True
            except Exception as ex:
                result = dict(ok=False, error=str(ex))
            self.response.emit(rid, result)
        QTimer.singleShot(0, answer)
        return rid

def create(engine, name, props):
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(HERE.parent / "qml" / name)))
    if component.isError():
        raise RuntimeError([e.toString() for e in component.errors()])
    obj = component.createWithInitialProperties(props)
    if obj is None:
        raise RuntimeError([e.toString() for e in component.errors()])
    obj._qml_component = component
    return obj

def edition(base):
    today = datetime.date.today()
    prior = today - datetime.timedelta(days=1)
    path = base / "editions"
    for d in (prior, today):
        morning.write_json(path / (d.isoformat() + ".json"), {
            "date": d.isoformat(), "time":"09:00", "newsAsOf": prior.isoformat() + "T16:00:00+00:00",
            "newsFromCache":True, "selection":"ai", "recapDate":prior.isoformat(),
            "candidateCount":15, "failed":[],
            "news":[dict(title="Umeko 桌面伴侣记忆能力更新", source="Umeko Desktop · 演示数据",
                         url="https://example.com/article", summary="示例出刊数据，用于验证桌面原生排版。", reason="桌面伴侣能把最近一次工作进度带入下一次会话。", byline="八奈见杏菜", comment="比新功能更重要的是，让昨天没有做完的事接得上。对了，别因为任务还没做完，就忘了好好吃早餐。")],
            "recap":[dict(id="fixture",title="修复早报离线缓存标识", time="16:10", cowork=True,
                          outcomes=["预稿可在离线情况下按时发布"], followUps=["复核休眠唤醒后补刊逻辑"])],
            "hasTodos":True, "todos":[dict(title="整理本周产品更新",due="15:00",overdue=False)],
            "capabilities":{"recap":{"status":"ready"},"todos":{"status":"ready"}},
        })

def qml_eval(obj, body):
    exp = QQmlExpression(qmlContext(obj), obj, body)
    result, _ = exp.evaluate()
    if exp.hasError():
        raise AssertionError(exp.error().toString())
    return result

def capture(window, path):
    assert window.grabWindow().save(str(path)), f"QQuickWindow screenshot {path}"
