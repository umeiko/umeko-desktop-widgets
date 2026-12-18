"""Capture native Virgo/Pisces/Scorpio and verify all 12 actual QML image loads."""
import sys
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter
import os
from zodiac_bridge_harness import (Bridge, QGuiApplication, QQmlEngine, QMetaObject, QQuickWindow,
                            QTest, create, edition, qml_eval, wrapInstance, getCppPointer)
from scripts.morning_ritual import SIGNLIST

OUT=Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True,exist_ok=True)
frames=[]
ART=Path(__file__).resolve().parent/'qml/result-art'
def card_value(reader, expression):
    return qml_eval(reader, '''(function() {
        function walk(node) {
            if (node.objectName === "morningCard-fortune") return node;
            for (const child of (node.children || [])) {
                const got = walk(child); if (got) return got;
            }
            return null;
        }
        const card = walk(root.contentItem);
        return ''' + expression + ''';
    })()''')

app=QGuiApplication([])
fonts=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
registered=[]
for file in ('msyh.ttc','msyhbd.ttc','simsun.ttc','segoeui.ttf','georgia.ttf','arial.ttf'):
    if (fonts/file).is_file():
        fid=QFontDatabase.addApplicationFont(str(fonts/file))
        if fid>=0:registered.extend(QFontDatabase.applicationFontFamilies(fid))
if registered:
    QFont.insertSubstitutions('Segoe UI',['Microsoft YaHei UI','Microsoft YaHei','SimSun'])
    QFont.insertSubstitutions('Georgia',['Microsoft YaHei UI','Microsoft YaHei','SimSun'])
    app.setFont(QFont('Microsoft YaHei UI'))
print('Offscreen QA process fonts:', ', '.join(registered), flush=True)
app.setQuitOnLastWindowClosed(False)
eng=QQmlEngine()
with TemporaryDirectory(prefix='morning-zodiac-qa-') as d:
    base=Path(d)
    edition(base)
    bridge=Bridge(base)
    svc=bridge.service
    reader=create(eng,'MorningReader.qml',{'bridge':bridge})
    window=wrapInstance(getCppPointer(reader)[0],QQuickWindow)
    window.resize(730,540)
    QMetaObject.invokeMethod(reader,'present')
    QTest.qWait(300)
    assert window.isVisible() and reader.property('date')==str(date.today())
    out=[]
    def click():
        assert card_value(reader,'card && card.visible && card.enabled')
        point=QPoint(*[round(card_value(reader,'card.mapToItem(null,card.width/2,card.height/2).'+v)) for v in ('x','y')])
        QTest.mouseClick(window,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point)
    def reveal():
        click(); QTest.qWait(160)
        assert qml_eval(reader,'cardCover.opened && cardCover.artStatus === 1')
        qml_eval(reader,'root.cardTap("fortune",null)')
    reveal()
    QTest.qWait(160)
    assert '设置' in qml_eval(reader,'notice') and not card_value(reader,'!!card.exposed')
    qml_eval(reader,'notice = ""')
    for i,sign in enumerate(SIGNLIST):
        (base/'ritual.json').unlink(missing_ok=True)
        qml_eval(reader,'cardDetail.close()')
        QTest.qWait(100)
        save=svc.call('settings.save',{'revision':i,'config':{'sign':sign}})
        assert save['config']['sign']==sign
        QMetaObject.invokeMethod(reader,'sync')
        QTest.qWait(145)
        assert not card_value(reader,'!!card.exposed')
        reveal();QTest.qWait(385)
        face=svc.call('edition.read',{})['cards']['fortune']
        assert qml_eval(reader,'cardDetail.opened')
        assert face['artKey']==f'zodiac-{i+1:02d}'
        assert qml_eval(reader,'cardDetail.opened') and qml_eval(reader,'cardDetail.artStatus')==1
        assert qml_eval(reader,'cardDetail.detailText')==face['detail']
        assert qml_eval(reader,'cardDetail.titleText')==face['title']
        art=qml_eval(reader,'cardDetail.artSource.toString()')
        assert art.endswith(f'zodiac-{i+1:02d}.webp'),art
        h=qml_eval(reader,'cardDetail.height')
        assert 0<h<window.height()-20,h
        win=window.grabWindow()
        assert not win.isNull(), sign
        assert win.save(str(OUT/f'actual-zodiac-{i+1:02d}-detail.png'))
        frames.append(win)
        out.append((sign,face))
    assert len(set(face['title'] for _,face in out))==12
    board = QImage(1460,1620,QImage.Format.Format_RGB32)
    board.fill(QColor('#0f1727'))
    p=QPainter(board)
    for index,image in enumerate(frames):
        thumb=image.scaled(365,270,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)
        p.drawImage((index%4)*365,(index//4)*270,thumb)
    p.end()
    assert board.copy(0,0,1460,810).save(str(OUT/'umeko-morning-a-bstyle-windows-12-detail-screens.png'))
    print('PASS: 12 real UI settings/flip/details, art loads in compact window. Cover kept; no-sign cue retained.')
    window.close()
    svc.close()
