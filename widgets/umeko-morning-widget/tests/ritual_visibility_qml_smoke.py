from __future__ import annotations
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFont, QFontDatabase
from zodiac_bridge_harness import (Bridge, QGuiApplication, QQmlEngine, QMetaObject,
    QQuickWindow, QTest, create, edition, qml_eval, capture, wrapInstance, getCppPointer)
from scripts.morning_ritual import SIGNLIST

OUT=Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True,exist_ok=True)
app=QGuiApplication([])
fonts=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
for name in ('msyh.ttc','msyhbd.ttc','simsun.ttc','segoeui.ttf','georgia.ttf'):
    if (fonts/name).is_file():
        QFontDatabase.addApplicationFont(str(fonts/name))
if fonts.is_dir():
    QFont.insertSubstitutions('Segoe UI',['Microsoft YaHei UI','Microsoft YaHei','SimSun'])
    app.setFont(QFont('Microsoft YaHei UI'))
app.setQuitOnLastWindowClosed(False)
eng=QQmlEngine()
flags={'fortune':'Fortune','tarot':'Tarot','draw':'Draw'}
labels={'fortune':'「运势」','tarot':'「占卜」','draw':'「抽签」'}

def find(window, name, expr):
    return qml_eval(window, '''(function() {
        function walk(node) {
            if (node.objectName === '''+json.dumps(name)+''') return node;
            for (const child of (node.children || [])) {
                const got = walk(child); if (got) return got;
            }
            return null;
        }
        const item = walk(root.contentItem);
        return '''+expr+''';
    })()''')

with TemporaryDirectory(prefix='morning-ritual-controls-') as tmp:
    base=Path(tmp)
    edition(base)
    bridge=Bridge(base)
    service=bridge.service
    settings=create(eng, 'Main.qml', {'sdk':bridge})
    window=QQuickWindow()
    window.resize(620,740)
    settings.setParentItem(window.contentItem())
    settings.setWidth(620); settings.setHeight(740)
    window.show()
    reader=create(eng,'MorningReader.qml',{'bridge':bridge})
    paper=wrapInstance(getCppPointer(reader)[0],QQuickWindow)
    paper.resize(1100,820)
    QMetaObject.invokeMethod(reader,'present')
    QTest.qWait(370)
    def assert_entries(expected):
        for kind in flags:
            name='morningCard-'+kind
            assert find(reader,name,'item ? item.text : ""')==(labels[kind] if kind in expected else ''),kind
            assert not find(reader,'morningArtThumb-'+kind,'!!item'),kind
        assert bool(find(reader,'morningRitualEntries','item && item.visible'))==bool(expected)
        if not expected:
            assert find(reader,'morningRitualEntries','item && item.Layout.maximumWidth')==0
    def scan_presentation():
        assert_entries(flags)
        last_right = None
        for kind in flags:
            name='morningCard-'+kind
            left=find(reader,name,'item.mapToItem(null,0,0).x')
            width=find(reader,name,'item.width')
            assert 35 <= width <= 75, (kind, width)
            assert find(reader,name,'item.height')==34, kind
            if last_right is not None:
                assert abs(left-last_right-8) < 1, (kind,left,last_right)
            last_right=left+width
        assert last_right <= paper.width()
    scan_presentation()
    capture(paper,OUT/'morning-revised-wide.png')
    paper.resize(730,620)
    QTest.qWait(170)
    scan_presentation()
    capture(paper,OUT/'morning-revised-compact.png')
    paper.resize(1100,820)
    QTest.qWait(170)
    def save_flags(**changes):
        for kind,on in changes.items():
            obj='morningShow'+flags[kind]
            assert qml_eval(settings, f'{obj[7:8].lower()+obj[8:]}.checked = {str(on).lower()}') == on
        qml_eval(settings,'root.save()'); QTest.qWait(170)
        for kind,on in changes.items():
            assert service.call('settings.get',{})['config']['show'+flags[kind]] is on
    def click_card(kind):
        nm='morningCard-'+kind
        pt=QPoint(*[round(find(reader,nm,'item.mapToItem(null,item.width/2,item.height/2).'+v)) for v in ('x','y')])
        QTest.mouseClick(paper,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,pt)
    for kind in flags:
        save_flags(**{kind:False})
        assert_entries(set(flags)-{kind})
        save_flags(**{kind:True}); assert_entries(flags)
    qml_eval(settings,'zodiac.currentIndex = 1')
    qml_eval(settings,'root.save()')
    QTest.qWait(200)
    assert service.call('settings.get',{})['config']['sign']==SIGNLIST[0]
    for kind in flags:
        click_card(kind); QTest.qWait(180)
        assert qml_eval(reader,'cardCover.opened && cardCover.artStatus === 1')
        assert find(reader,'morningRitualCoverArt','String(item.source)').endswith('/morning-art-'+kind+'.jpg')
        if kind=='tarot': capture(paper,OUT/'morning-ritual-tarot-cover.png')
        qml_eval(reader,'root.cardTap(cardCover.kind,null)'); QTest.qWait(200)
        assert qml_eval(reader,'cardDetail.opened && cardDetail.artStatus === 1')
        result=service.call('edition.read',{})['cards'][kind]
        assert qml_eval(reader,'cardDetail.titleText')==result['title']
        assert_entries(flags)
        capture(paper,OUT/f'morning-ritual-{kind}-detail.png')
        qml_eval(reader,'cardDetail.close()'); QTest.qWait(120)
    before=(base/'ritual.json').read_bytes()
    save_flags(**dict.fromkeys(flags,False)); assert_entries([])
    capture(paper,OUT/'morning-ritual-all-off.png')
    qml_eval(settings,'scroll.contentY = Math.max(0, scroll.contentHeight - scroll.height)')
    QTest.qWait(150)
    capture(window,OUT/'morning-ritual-settings.png')
    bridge.service.close()
    bridge.service=type(service)(base,poll=False)
    service=bridge.service
    service.publish=lambda data: bridge.event.emit('morning.updated',data)
    QMetaObject.invokeMethod(reader,'sync'); QTest.qWait(180)
    assert_entries([])
    assert (base/'ritual.json').read_bytes()==before
    qml_eval(settings,'root.call("settings.get")'); QTest.qWait(100)
    save_flags(**dict.fromkeys(flags,True)); assert_entries(flags)
    click_card('draw');QTest.qWait(170)
    assert qml_eval(reader,'cardDetail.opened && !cardCover.opened')
    assert (base/'ritual.json').read_bytes()==before
    assert not any(m in ('edition.generate','edition.refresh') for m,_ in bridge.calls)
    paper.close(); window.close(); service.close()
print('PASS Qt A: defaults/text-only, independent & all-off, restore/restart, three covers/details, no generation on visible settings save.')
