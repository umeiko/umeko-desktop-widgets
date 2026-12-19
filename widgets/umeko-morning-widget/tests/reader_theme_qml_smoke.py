"""Native dual-theme preview with a fixture edition; independent of generic host."""
import json, os, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtCore import QPoint, Qt
from zodiac_bridge_harness import (Bridge, QGuiApplication, QQmlEngine, QMetaObject,
    QQuickWindow, QTest, create, edition, qml_eval, capture, wrapInstance, getCppPointer)
from scripts import morning_ritual
from scripts.service import Service
from scripts.reader_ipc import ReaderLaunch, atomic_write, read_json

OUT=Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True,exist_ok=True)
app=QGuiApplication([])
app.setQuitOnLastWindowClosed(False)
eng=QQmlEngine()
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
def view(bridge,w,h):
    r=create(eng,'MorningReader.qml',{'bridge':bridge})
    win=wrapInstance(getCppPointer(r)[0],QQuickWindow)
    win.resize(w,h)
    QMetaObject.invokeMethod(r,'present')
    QTest.qWait(330)
    assert r.property('themeReady') and win.isVisible()
    return r,win
def click(reader,paper,n):
    assert find(reader,n,'item && item.visible && item.enabled'),n
    point=QPoint(*[round(find(reader,n,'item.mapToItem(null,item.width/2,item.height/2).'+v)) for v in ('x','y')])
    QTest.mouseClick(paper,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point)
    QTest.qWait(185)
def check_colors(reader,name):
    assert reader.property('readerTheme')==name
    colors=('#080f1c','#78ede3') if name=='dark' else ('#fcfcfa','#365e47')
    assert reader.property('color').name()==colors[0]
    assert reader.property('accent').name()==colors[1]
    for obj,w,f in [('morningMascot',35,'yanami-pixel.png'),('morningCommentaryMascot',26,'morning-yanami-starry.png')]:
        assert find(reader,obj,'item && item.status === Image.Ready'),obj
        assert find(reader,obj,'item.width')==w and find(reader,obj,'String(item.source)').endswith(f)
with TemporaryDirectory(prefix='morning-reader-dual-qa-') as tmp:
    base=Path(tmp)
    edition(base)
    bridge=Bridge(base)
    s=bridge.service
    reader,paper=view(bridge,1100,730)
    check_colors(reader,'light')
    assert not s.appearance_path.exists()
    capture(paper,OUT/'Umeko-Morning-light-default-1100.png')
    archive={p.name:p.read_bytes() for p in s.archive.glob('*.json')}
    click(reader,paper,'morningCard-tarot')
    assert qml_eval(reader,'cardCover.opened && cardCover.artStatus === 1')
    with patch.object(morning_ritual,'randbelow',return_value=0):
        qml_eval(reader,'root.cardTap(cardCover.kind,null)')
        QTest.qWait(220)
    assert qml_eval(reader,'cardDetail.opened && cardDetail.artStatus === 1')
    assert qml_eval(reader,'!!cardDetail.titleText && !!cardDetail.detailText')
    capture(paper,OUT/'Umeko-Morning-light-detail.png')
    qml_eval(reader,'cardDetail.close()')
    QTest.qWait(150)
    ritual=(base/'ritual.json').read_bytes()
    qml_eval(reader,'view.contentY = 72')
    y=qml_eval(reader,'view.contentY')
    assert y>0
    click(reader,paper,'morningThemeSwitch')
    assert qml_eval(reader,'view.contentY')==y
    assert reader.property('tab')==0
    check_colors(reader,'dark')
    assert read_json(s.appearance_path)=={'theme':'dark'}
    assert (base/'ritual.json').read_bytes()==ritual
    assert {p.name:p.read_bytes() for p in s.archive.glob('*.json')}==archive
    qml_eval(reader,'view.contentY = 0')
    QTest.qWait(140)
    capture(paper,OUT/'Umeko-Morning-dark-original-1100.png')
    click(reader,paper,'morningCard-tarot')
    assert qml_eval(reader,'cardDetail.opened && cardDetail.artStatus === 1')
    capture(paper,OUT/'Umeko-Morning-dark-detail.png')
    qml_eval(reader,'cardDetail.close()')
    paper.resize(730,620)
    QTest.qWait(190)
    capture(paper,OUT/'Umeko-Morning-dark-compact-730.png')
    qml_eval(reader,'root.tab = 1; view.contentY = 0')
    click(reader,paper,'morningThemeSwitch')
    assert reader.property('tab')==1
    check_colors(reader,'light')
    qml_eval(reader,'root.tab = 0')
    QTest.qWait(170)
    capture(paper,OUT/'Umeko-Morning-light-compact-730.png')
    click(reader,paper,'morningThemeSwitch')
    check_colors(reader,'dark')
    paper.close()
    QTest.qWait(120)
    QMetaObject.invokeMethod(reader,'present')
    QTest.qWait(150)
    check_colors(reader,'dark')
    assert not any(m in ('edition.generate','edition.refresh') for m,_ in bridge.calls)
    paper.close(); s.close()
    fresh=Bridge(base)
    reader2,paper2=view(fresh,730,620)
    check_colors(reader2,'dark')
    assert (base/'ritual.json').read_bytes()==ritual
    assert {p.name:p.read_bytes() for p in fresh.service.archive.glob('*.json')}==archive
    # Verify the same allowlisted method through the real process spool dispatcher.
    new_spool=base/'ipc'
    new_spool.mkdir()
    reader_launch=ReaderLaunch(None,fresh.service)
    for ch,args,ok in [('a',{'theme':'light'},True),('b',{'theme':'sepia'},False),('c',{'theme':'light','path':'outside'},False)]:
        name=ch*32
        atomic_write(new_spool/('rq-'+name+'.json'),{'method':'reader.theme.set','arguments':args})
        reader_launch.serve_one_batch(new_spool)
        assert read_json(new_spool/('rs-'+name+'.json'))['ok'] is ok
    assert fresh.service.reader_theme=='light'
    paper2.close(); fresh.service.close()
print("PASS reader themes: default light, original dark, 730/1100 Qt, detail readability, no generation, preserved tab/scroll/cache/ritual, close/reopen/restart, narrow IPC.")

