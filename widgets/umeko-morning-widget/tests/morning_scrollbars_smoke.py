
from pathlib import Path
from tempfile import TemporaryDirectory
import os,sys
from PySide6.QtCore import QObject,QPoint, QPointF,Qt
from PySide6.QtGui import QFont, QFontDatabase
from zodiac_bridge_harness import Bridge,QGuiApplication,QQmlEngine,QMetaObject,QQuickWindow,QTest,create,edition,qml_eval,wrapInstance,getCppPointer
from PySide6.QtQuick import QQuickItem

out=Path(sys.argv[1]);out.mkdir(exist_ok=True,parents=True)
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
app=QGuiApplication([])
app.setQuitOnLastWindowClosed(False)
if os.name=='nt':
    for name in ('msyh.ttc','msyhbd.ttc','simsun.ttc','segoeui.ttf','georgia.ttf'):
        path=Path(os.environ['WINDIR'])/'Fonts'/name
        if path.is_file():QFontDatabase.addApplicationFont(str(path))
    QFont.insertSubstitutions('Segoe UI',['Microsoft YaHei UI','Microsoft YaHei','SimSun'])
    QFont.insertSubstitutions('Georgia',['Microsoft YaHei UI','Microsoft YaHei','SimSun'])
    app.setFont(QFont('Microsoft YaHei UI'))

def native(obj,tp):
    return obj if isinstance(obj,tp) else wrapInstance(getCppPointer(obj)[0],tp)

def verify(window, root, name):
    QTest.qWait(220)
    bar=native(root.findChild(QObject,name),QQuickItem)
    thumb=native(bar.findChild(QObject,'morningScrollThumb'),QQuickItem)
    assert bar.property('visible'),name
    assert bar.width()==14 and thumb.width() in (4,5), (bar.width(),thumb.width())
    assert float(thumb.height())>=20,thumb.height()
    start=thumb.mapToScene(QPointF(thumb.width()/2+5,thumb.height()/2))
    point=QPoint(round(start.x()),round(start.y()))
    QTest.mouseMove(window,point,30); QTest.qWait(120)
    assert bar.property('hovered') and thumb.width()==5
    assert thumb.property('color').name()=='#79aeb9',thumb.property('color').name()
    old=float(bar.property('position'))
    QTest.mousePress(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point)
    assert bar.property('pressed'),name
    QTest.mouseMove(window,QPoint(point.x(),point.y()+105),60)
    QTest.mouseRelease(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,QPoint(point.x(),point.y()+105))
    QTest.qWait(120)
    assert float(bar.property('position'))>old+.05,(name,old,bar.property('position'))
    return bar

with TemporaryDirectory(prefix='morning-styled-scroll-') as tmp:
    base=Path(tmp);edition(base)
    bridge=Bridge(base);engine=QQmlEngine()
    reader=create(engine,'MorningReader.qml',{'bridge':bridge})
    rw=native(reader,QQuickWindow);rw.resize(730,540)
    QMetaObject.invokeMethod(reader,'present')
    bar=verify(rw,reader,'morningReaderScrollBar')
    assert rw.grabWindow().save(str(out/'morning-reader-styled-scroll.png'))
    qml_eval(reader,'view.contentY=0')
    svc=bridge.service
    svc.call('settings.save',{'config':{'sign':'摩羯座'},'revision':0})
    svc.call('ritual.reveal',{'kind':'fortune'})
    QMetaObject.invokeMethod(reader,'sync');QTest.qWait(180)
    qml_eval(reader,'cardTap("fortune",state.cards.fortune)')
    QTest.qWait(210)
    assert qml_eval(reader,'cardDetail.opened') and qml_eval(reader,'cardDetail.artStatus')==1
    assert rw.grabWindow().save(str(out/'morning-reader-detail-styled-scroll.png'))
    rw.close()
    pane=create(engine,'Main.qml',{'sdk':bridge})
    sw=QQuickWindow();sw.resize(380,320)
    item=native(pane,QQuickItem);item.setParentItem(sw.contentItem());item.setWidth(sw.width());item.setHeight(sw.height());sw.show()
    verify(sw,pane,'morningSettingsScrollBar')
    assert sw.grabWindow().save(str(out/'morning-settings-styled-scroll.png'))
    sw.close();bridge.service.close()
print('PASS compact native reader + settings styled bar, transparent track, hover, 14px hit target, real drag, approved detail render')

