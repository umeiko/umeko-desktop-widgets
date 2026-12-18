pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Window
import QtQuick.Controls
import QtQuick.Layouts

Window {
    id: root
    objectName: "morningReader"
    title: "Umeko Morning"
    transientParent: null
    color: root.themeColor("#080f1c","#fcfcfa")
    flags: Qt.Window
    width: Math.min(1250, Screen.desktopAvailableWidth - 48)
    height: Math.min(914, Screen.desktopAvailableHeight - 68)
    minimumWidth: 730
    minimumHeight: 540
    required property var bridge
    readonly property bool zh: bridge.language !== "en"
    property string readRequest: ""
    property var requests: ({})
    function settingsRequested() { announce(t("请回到 Umeko → Widgets → Umeko Morning 修改早报设置。","In Umeko, open Widgets → Umeko Morning to edit your settings.")) }
    readonly property color ink: root.themeColor("#f3f7ff","#252d28")
    readonly property color muted: root.themeColor("#98abc4","#606c63")
    readonly property color accent: root.themeColor("#78ede3","#365e47")
    readonly property color rule: root.themeColor("#223044","#e5e8e1")
    readonly property int pad: Math.max(30, Math.round(width * .052))
    readonly property int inside: width - pad * 2
    readonly property bool wide: width >= 975
    property var state: ({})
    property string readerTheme: "light"
    readonly property bool readerDark: readerTheme === "dark"
    property bool themeReady: false
    property bool themePending: false
    function themeColor(darkColor, lightColor) { return readerDark ? darkColor : lightColor }
    function switchReaderTheme() {
        if (!themeReady || themePending) return
        themePending = true
        const nextTheme = readerDark ? "light" : "dark"
        root.action("reader.theme.set", {theme:nextTheme}, function(reply) {
            if (reply.theme === "light" || reply.theme === "dark") root.readerTheme = reply.theme
            root.themePending = false
        }, function() { root.themePending = false })
    }
    property string notice: ""
    property int selected: 0
    property int tab: 0
    property string day: ""
    function cardArt(kind) {
        return kind === "fortune" || kind === "tarot" || kind === "draw"
              ? Qt.resolvedUrl("morning-art-" + kind + ".jpg") : ""
    }
    function resultArt(kind, key) {
        const patterns = {fortune: /^zodiac-(0[1-9]|1[0-2])$/,
                          tarot: /^tarot-0[1-7]$/, draw: /^draw-0[1-4]$/}
        const pattern = patterns[kind]
        return pattern && pattern.test && typeof key === "string" && pattern.test(key)
               ? Qt.resolvedUrl("result-art/" + key + (kind === "fortune" ? ".webp" : ".jpg")) : cardArt(kind)
    }
    readonly property var ritualEntries: [
        {key:"fortune", title:root.t("运势","Fortune"), tint:root.themeColor("#a1d5f6","#58645b")},
        {key:"tarot", title:root.t("占卜","Tarot"), tint:root.themeColor("#c8b4f4","#58645b")},
        {key:"draw", title:root.t("抽签","Draw"), tint:root.themeColor("#f0ca91","#58645b")}
    ].filter(entry => (root.state.ritualVisibility || {})[entry.key] !== false)
    function openRitual(entry, before) {
        if (before && before.title) {
            cardTap(entry.key, before)
            return
        }
        cardCover.kind = entry.key
        cardCover.heading = entry.title
        cardCover.open()
    }
    function cardTap(kind, before) {
        if (day && day !== Qt.formatDate(new Date(), "yyyy-MM-dd")) return
        if (before && before.title) {
            cardDetail.artKind = kind
            cardDetail.artKey = before.artKey || ""
            cardDetail.titleText = before.title
            cardDetail.detailText = before.detail
            cardDetail.clockCard = kind === "tarot" && before.variant === "clock"
            cardDetail.clockFace = cardDetail.clockCard ? ((state.cards || {}).clock || null) : null
            cardDetail.open()
            if (cardDetail.clockFace) clockDial.setResult(cardDetail.clockFace.number, false)
            return
        }
        if (cardCover.opened && cardCover.kind === kind) cardCover.pending = true
        action("ritual.reveal", {kind:kind}, function(reply) {
            const fromCover = cardCover.opened && cardCover.kind === kind
            cardCover.pending = false
            if (fromCover) cardCover.close()
            if (reply.needsSign) {
                announce(root.t("请先在早报设置中选择星座。", "Choose your sign in Morning settings first."))
                settingsRequested()
            } else if (reply.face) {
                const cards = Object.assign({}, state.cards || {})
                cards[kind] = reply.face
                state = Object.assign({}, state, {cards:cards})
                if (fromCover) cardTap(kind, reply.face)
            }
        }, function() { cardCover.pending = false })
    }
    function turnClock() {
        if (!cardDetail.opened || !cardDetail.clockCard || cardDetail.clockPending || cardDetail.displayClock) return
        cardDetail.clockPending = true
        root.action("ritual.clock", {}, function(reply) {
            cardDetail.clockPending = false
            if (!reply.face) return
            const cards = Object.assign({}, root.state.cards || {}, {clock:reply.face})
            root.state = Object.assign({}, root.state, {cards:cards})
            if (cardDetail.opened && cardDetail.clockCard) {
                cardDetail.clockFace = reply.face
                clockDial.setResult(reply.face.number, true)
            }
        }, function() { cardDetail.clockPending = false })
    }
    readonly property var issue: state.edition || ({})
    readonly property var stories: issue.news || []
    readonly property var article: stories[selected] || ({})
    readonly property var work: issue.recap || []
    readonly property var outcomes: workEvidence(work, "outcomes")
    readonly property var followUps: workEvidence(work, "followUps")
    readonly property var workPreview: followUps.length
        ? outcomes.slice(0, 2).concat(followUps.slice(0, 1)) : outcomes.slice(0, 3)
    function workEvidence(rows, kind) {
        const evidence = []
        for (const row of rows) {
            for (const statement of row[kind] || []) {
                if (!evidence.some(entry => entry.statement === statement))
                    evidence.push({id:row.id, title:row.title, time:row.time,
                                   cowork:row.cowork, statement:statement, kind:kind})
            }
        }
        return evidence
    }
    readonly property var todos: issue.todos || []
    readonly property bool ai: issue.selection === "ai"
    readonly property string date: issue.date || Qt.formatDate(new Date(), "yyyy-MM-dd")
    readonly property string newsStatus: editionStatus()
    function t(cn,en) { return zh ? cn : en }
    function editionStatus() {
        if (!day && (state.pendingDate || (issue.date && issue.date < Qt.formatDate(new Date(), "yyyy-MM-dd")))) {
            return issue.date
                ? t("今日早报尚未就绪，正在显示 " + issue.date + " 的早报。", "Today’s edition isn’t ready. Showing the edition for " + issue.date + ".")
                : t("今日早报尚未就绪，暂无可读的缓存。", "Today’s edition isn’t ready and there is no cached edition yet.")
        }
        if (issue.newsFromCache !== true) return ""
        const stamp = new Date(issue.newsAsOf || "")
        if (isNaN(stamp.getTime()))
            return t("正文来自缓存，暂未刷新。", "Showing cached news. It hasn’t refreshed yet.")
        const asOf = Qt.formatDateTime(stamp, "yyyy-MM-dd HH:mm")
        return t("正文来自缓存 · 内容截至 " + asOf, "Cached news · Content as of " + asOf)
    }
    function sync() {
        if (root.visible) root.readRequest = root.bridge.call("edition.read", {date:root.day})
    }
    function present() {
        if (!root.visible) {
            root.day = ""; root.selected = 0; root.tab = 0
            root.showNormal(); root.sync()
        }
        root.raise(); root.requestActivate()
    }
    function announce(text) { root.notice = text; messageTimer.restart() }
    function action(method,args,done,failed) {
        const id = root.bridge.call(method,args || {})
        if (!id) {
            announce(t("早报服务不可用。","Morning is unavailable."))
            if (failed) failed()
            return
        }
        root.requests[id] = [done || function(result) {}, failed || function() {}]
    }
    function generate() {
        if (state.busy) return
        day = ""; selected = 0; tab = 0
        const method = issue.date === Qt.formatDate(new Date(), "yyyy-MM-dd") ? "edition.refresh" : "edition.generate"
        action(method, {}, function(result) { sync() })
    }
    function pick(index) {
        leadEnter.restart(); selected = index; tab = 0; view.contentY = 0
    }
    function original() {
        if (/^https?:\/\//i.test(article.url)) Qt.openUrlExternally(article.url)
    }
    function prettyDate() {
        const d = new Date(date+"T12:00:00")
        return Qt.locale(zh ? "zh_CN" : "en_US").toString(d, zh ? "yyyy 年 M 月 d 日   dddd" : "dddd, MMMM d, yyyy")
    }
    Connections {
        target: root.bridge
        function onEvent(topic, data) { if (topic === "morning.updated") root.sync() }
        function onResponse(id, response) {
            const callback = root.requests[id]
            if (callback) delete root.requests[id]
            const isRead = id === root.readRequest
            if (!isRead && !callback) return
            if (!response.ok) {
                root.announce(response.error || root.t("早报服务不可用。","Morning is unavailable."))
                if (callback) callback[1]()
                return
            }
            if (isRead) {
                root.state = response.result
                if (!root.themeReady) {
                    root.readerTheme = root.state.readerTheme === "dark" ? "dark" : "light"
                    root.themeReady = true
                }
                if (root.selected >= root.stories.length) root.selected = 0
            } else callback[0](response.result)
        }
    }
    Timer { interval: 30000; repeat: true; running: root.visible; onTriggered: root.sync() }
    Timer { id: messageTimer; interval: 4200; onTriggered: root.notice = "" }
    Shortcut { sequence: "Right"; enabled: root.visible && !cardDetail.opened && !cardCover.opened && root.stories.length > 1; onActivated: root.pick((root.selected+1)%root.stories.length) }
    Shortcut { sequence: "Left"; enabled: root.visible && !cardDetail.opened && !cardCover.opened && root.stories.length > 1; onActivated: root.pick((root.selected+root.stories.length-1)%root.stories.length) }

    component Type: Text {
        color: root.ink
        textFormat: Text.PlainText
        font.family: Qt.platform.os === "windows" ? "Segoe UI" : "sans-serif"
        font.pixelSize: 14
        wrapMode: Text.Wrap
        renderType: Text.QtRendering
    }
    component Small: Type { font.pixelSize: 12; color: root.muted }
    component Mono: Type { font.family: "Georgia"; font.pixelSize: 13; color: root.muted; font.letterSpacing: .6 }
    component LabelText: Type { font.pixelSize: 20; font.weight: Font.DemiBold }
    component Rule: Rectangle { height: 1; width: parent.width; color: root.rule }
    component Press: AbstractButton {
        id: button
        property bool primary: false
        property bool quiet: false
        property color tint: root.ink
        hoverEnabled: true
        padding: quiet ? 3 : 15
        implicitHeight: quiet ? 28 : 38
        implicitWidth: contentItem.implicitWidth + 2*padding
        opacity: enabled ? 1 : .5
        contentItem: Type {
            text: button.text
            color: button.primary ? root.themeColor("#041a21","#ffffff") : button.hovered ? root.accent : button.tint
            font.pixelSize: button.quiet ? 13 : 14
            font.weight: Font.Medium
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            wrapMode: Text.NoWrap
        }
        background: Rectangle {
            radius: 8
            color: button.primary ? (button.hovered ? root.themeColor("#b8fff6","#294a37") : root.accent)
                    : button.quiet ? "transparent" : button.hovered ? root.themeColor("#24394e","#e9ede7") : root.themeColor("#98142439","#ffffff")
            border.color: button.activeFocus ? root.accent : button.quiet || button.primary ? "transparent" : root.themeColor("#50687e","#e5e8e1")
        }
        HoverHandler {cursorShape: Qt.PointingHandCursor}
    }

    Item {
        id: readerBody
        width: root.width
        height: root.height

    Rectangle {
        id: header
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: 68; color: root.themeColor("#060d19","#f2f3ef")
        Row {
            x: root.pad; anchors.verticalCenter: parent.verticalCenter; spacing: 10
            Image {
                objectName: "morningMascot"
                width: 35; height: width
                source: "yanami-pixel.png"; smooth: true; mipmap: true
                fillMode: Image.PreserveAspectFit
            }
            Type {
                anchors.verticalCenter: parent.verticalCenter
                font.family: "Segoe UI"; font.pixelSize: 23; font.weight: Font.DemiBold
                text: "Umeko Morning"; font.letterSpacing: -.55
            }
        }
        Row {
            anchors.centerIn: parent; spacing: root.wide ? 30 : 13
            Repeater {
                model: [root.t("今日早报","Today"),root.t("昨日回顾","Yesterday"),root.t("往期","Archive")]
                delegate: Press {
                    id: nav
                    required property int index
                    required property string modelData
                    quiet: true; height: 68; text: modelData
                    tint: root.tab === index ? root.accent : root.muted
                    onClicked: {
                        if (index === 0) { root.day = ""; root.selected = 0; root.sync() }
                        root.tab = index; view.contentY = 0
                    }
                    Rectangle { visible: nav.index === root.tab; anchors.bottom: parent.bottom; height: 2; width: parent.width; color: root.accent }
                }
            }
        }
        Row {
            anchors.right: parent.right; anchors.rightMargin: root.pad
            anchors.verticalCenter: parent.verticalCenter; spacing: 15
            Press {
                objectName: "morningRefresh"; enabled: !root.state.busy
                text: root.state.busy ? root.t("生成中…","Preparing…") : root.issue.date === Qt.formatDate(new Date(), "yyyy-MM-dd") ? root.t("刷新今日","Refresh") : root.t("生成今日","Generate")
                quiet: true; tint: root.muted; onClicked: root.generate()
            }
            Press {
                objectName: "morningConfigure"; text: root.t("订阅设置","Settings"); implicitHeight: 33
                onClicked: root.settingsRequested()
            }
            Press {
                id: themeSwitch
                objectName: "morningThemeSwitch"
                readonly property string label: root.readerDark ? root.t("切换到浅色","Switch to light mode")
                                                              : root.t("切换到深色","Switch to dark mode")
                text: root.readerDark ? "☼" : "☾"
                quiet: true
                implicitWidth: 30
                implicitHeight: 33
                enabled: root.themeReady && !root.themePending
                focusPolicy: Qt.StrongFocus
                Accessible.name: label
                ToolTip.visible: hovered
                ToolTip.delay: 420
                ToolTip.text: label
                contentItem: Type {
                    text: themeSwitch.text
                    font.pixelSize: 19
                    font.family: "sans-serif"
                    color: themeSwitch.hovered ? root.accent : root.ink
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
                onClicked: root.switchReaderTheme()
            }
        }
    }
    Flickable {
        id: view
        anchors { left: parent.left; right: parent.right; top: header.bottom; bottom: parent.bottom }
        contentWidth: width
        contentHeight: page.height + 46
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: MorningScrollBar {
            objectName: "morningReaderScrollBar"
            idleColor: root.themeColor("#526f83","#a7b2a8")
            hoverColor: root.themeColor("#79aeb9","#758c7b")
            pressColor: root.themeColor("#9cd8df","#758c7b")
        }
        Column {
            id: page
            width: root.width
            spacing: 24
            Item {
                id: hero
                objectName: "morningMasthead"
                visible: root.tab === 0
                width: parent.width; height: root.wide ? 362 : 350
                clip: true
                Image {
                    anchors.top: parent.top; anchors.bottom: parent.bottom; anchors.right: parent.right
                    width: parent.width * .57
                    source: "orbit.png"; fillMode: Image.PreserveAspectCrop; asynchronous: true; mipmap: true
                    verticalAlignment: Image.AlignVCenter
                }
                Rectangle {
                    anchors.fill: parent
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: root.themeColor("#0b1525","#fcfcfa") }
                        GradientStop { position: .48; color: root.themeColor("#0b1525","#fcfcfa") }
                        GradientStop { position: .84; color: root.themeColor("#42081120","#98fcfcfa") }
                        GradientStop { position: 1; color: root.themeColor("#16081120","#66fcfcfa") }
                    }
                }
                Rectangle {
                    anchors.fill: parent
                    gradient: Gradient {
                        GradientStop { position: .67; color: "transparent" }
                        GradientStop { position: 1; color: root.themeColor("#080f1c","#fcfcfa") }
                    }
                }
                RowLayout {
                    id: dateBar
                    x: root.pad; width: root.inside; y: 17; height: 64; spacing: 15
                    Type {
                        text: root.date.slice(-2)
                        font.family: "Georgia"; font.pixelSize: root.wide ? 57 : 47
                        font.weight: Font.Normal; color: root.themeColor("#f6eddd","#303a32")
                    }
                    Column {
                        spacing: 6
                        Small { text: Qt.locale(root.zh ? "zh_CN" : "en_US").toString(new Date(root.date+"T12:00:00"), root.t("M 月 · dddd", "MMMM · dddd")); font.letterSpacing: 1.1; color: root.themeColor("#e1d8cd","#58645b") }
                        Small { text: "DAILY EDITION"; font.letterSpacing: 1.65 }
                    }
                    Item { Layout.fillWidth: true }
                    RowLayout {
                        objectName: "morningRitualEntries"
                        visible: root.ritualEntries.length > 0
                        Layout.maximumWidth: visible ? Infinity : 0
                        Layout.fillWidth: false
                        spacing: 8
                        Repeater {
                            model: root.ritualEntries
                            delegate: Press {
                                id: card
                                required property var modelData
                                objectName: "morningCard-" + modelData.key
                                readonly property var exposed: (root.state.cards || {})[modelData.key]
                                text: root.zh ? "「" + modelData.title + "」" : modelData.title
                                Accessible.name: text
                                quiet: true
                                Layout.preferredHeight: 34
                                Layout.minimumHeight: 34
                                Layout.fillWidth: false
                                tint: modelData.tint
                                enabled: !root.day || root.day === Qt.formatDate(new Date(), "yyyy-MM-dd")
                                onClicked: root.openRitual(modelData, exposed)
                            }
                        }
                    }
                    Small {
                        visible: root.wide
                        text: root.t("UMEKO MORNING / 早刊","UMEKO MORNING / EDITION")
                        font.letterSpacing: 1.3; color:root.themeColor("#ddd2c9","#58645b")
                        Layout.leftMargin: 8
                    }
                }
                Rectangle { x:root.pad; y:92; width:root.inside; height:1; color:root.themeColor("#465668","#e5e8e1") }
                Column {
                    id: lead
                    x: root.pad; y: 119
                    width: Math.min(root.inside - 58, 790)
                    spacing: 12
                    Small {
                        text: root.t("今日头条","TOP STORY") + "  ·  " + (root.article.source || "Umeko Morning")
                        color: root.themeColor("#edcbaa","#695d4d"); font.letterSpacing: 1.3; width:parent.width
                        maximumLineCount:1; elide:Text.ElideRight
                    }
                    Type {
                        width: parent.width
                        text: root.article.title || root.t("打开今天的早刊","Open today’s edition")
                        font.family: Qt.platform.os === "windows" ? "Microsoft YaHei UI" : "sans-serif"
                        font.pixelSize: root.wide ? 41 : 31
                        font.weight: Font.DemiBold; font.letterSpacing: -.65
                        maximumLineCount: 2; elide: Text.ElideRight
                    }
                    Small {
                        text: root.article.reason || root.article.summary || root.t("选择订阅后，Umeko 会为你整理每日头条。","Choose sources and Umeko will prepare your briefing.")
                        color: root.themeColor("#c0cde1","#58645b"); font.pixelSize: 14; maximumLineCount: 2; elide: Text.ElideRight
                        width: Math.min(parent.width,710); lineHeight:1.25
                    }
                    Row {
                        spacing: 12
                        Press {
                            objectName:"morningLeadAction"; primary:true
                            text: root.article.url ? root.t("阅读原文","Read source") : root.t("选择订阅","Choose topics")
                            onClicked: root.article.url ? root.original() : root.settingsRequested()
                        }
                        Press {
                            objectName:"morningAsk"
                            text: root.t("生成早刊","Generate")
                            visible: !root.article.url
                            enabled: !root.state.busy
                            onClicked: root.generate()
                        }
                    }
                }
                NumberAnimation { id:leadEnter; target:lead; property:"opacity"; from:.35; to:1; duration:235; easing.type:Easing.OutCubic }
                Press {
                    objectName:"morningPrev"; text:"‹"; x:6; y:hero.height/2; quiet:true
                    width:32; height:42; visible:root.stories.length>1
                    Accessible.name:root.t("上一条","Previous")
                    contentItem: Type { text:"‹"; color:root.themeColor("#e4ebf4","#365e47"); font.pixelSize:23; horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter }
                    background: Rectangle { radius:9; color:parent.hovered ? root.themeColor("#29435c","#e9ede7") : root.themeColor("#b40c1829","#d9fcfcfa"); border.color:parent.activeFocus ? root.accent : root.themeColor("#40546a","#e5e8e1") }
                    onClicked:root.pick((root.selected+root.stories.length-1)%root.stories.length)
                }
                Press {
                    objectName:"morningNext"; text:"›"; x:hero.width-width-6; y:hero.height/2; quiet:true
                    width:32; height:42; visible:root.stories.length>1
                    Accessible.name:root.t("下一条","Next")
                    contentItem: Type { text:"›"; color:root.themeColor("#e4ebf4","#365e47"); font.pixelSize:23; horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter }
                    background: Rectangle { radius:9; color:parent.hovered ? root.themeColor("#29435c","#e9ede7") : root.themeColor("#b40c1829","#d9fcfcfa"); border.color:parent.activeFocus ? root.accent : root.themeColor("#40546a","#e5e8e1") }
                    onClicked:root.pick((root.selected+1)%root.stories.length)
                }
                Mono {
                    anchors.right:parent.right; anchors.rightMargin:root.pad
                    anchors.bottom:parent.bottom; anchors.bottomMargin:16
                    visible:root.stories.length>1; color:root.themeColor("#ddccba","#695d4d")
                    text:String(root.selected+1).padStart(2,"0")+" / "+String(root.stories.length).padStart(2,"0")
                }
            }
            RowLayout {
                objectName: "morningCacheStatus"
                visible: root.tab === 0 && root.newsStatus !== ""
                width: root.inside; x: root.pad; spacing: 9
                Rectangle {
                    Layout.preferredWidth: 6; Layout.preferredHeight: 6
                    Layout.alignment: Qt.AlignTop; Layout.topMargin: 5
                    radius: 3; color: root.themeColor("#ffbf8c","#695d4d")
                }
                Small {
                    Layout.fillWidth: true
                    text: root.newsStatus; color: root.themeColor("#ffbf8c","#695d4d")
                    Accessible.name: text
                }
            }
            Small {
                visible: text !== ""; width: root.inside; x:root.pad; color: root.themeColor("#ffbf8c","#695d4d")
                text: root.state.error || [root.issue.selection === "fallback" ? root.t("模型未配置或筛选未完成，现按来源交替展示。","Local ordering used for this edition.") : "",
                        (root.issue.failed || []).length ? root.t("未能更新 ","Could not refresh ") + root.issue.failed.map(s=>s.split("?")[0]).join(" · ") : ""].filter(Boolean).join("   ·   ")
            }
            GridLayout {
                id: grid
                x:root.pad; width: root.inside
                visible: root.tab !== 2
                columns: root.wide ? 2 : 1
                columnSpacing: 42; rowSpacing: 25
                Column {
                    id: mainList
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: root.wide ? root.inside*.6 : root.inside
                    Layout.fillWidth: true
                    spacing: 2
                    RowLayout {
                        width: parent.width; height: 42
                        LabelText { text: root.tab === 1 ? root.t("昨日工作回顾","Yesterday's work") : root.ai ? root.t("今天值得看的 "+Math.min(root.stories.length,3)+" 件事","Today’s "+Math.min(root.stories.length,3)+" essentials") : root.t("过去 24 小时","Past 24 hours") }
                        Item { Layout.fillWidth: true }
                        Small {
                            text: root.tab === 1 ? (root.issue.recapDate || "") : root.ai ?
                                root.t("从 "+(root.issue.candidateCount || root.stories.length)+" 条中精选 "+root.stories.length+" 条",root.stories.length+" of "+(root.issue.candidateCount || root.stories.length)+" sources")
                                : root.issue.time ? (root.issue.newsFromCache === true ? root.t("出刊于 ","Published ") : root.t("更新于 ","Updated "))+root.issue.time : ""
                        }
                    }
                    Small {
                        width: parent.width
                        visible: root.tab === 1 ? !root.work.length : !root.stories.length
                        text: root.tab === 1 ? (root.issue.recap ? root.t("昨天没有找到会话活动。","No recent work.") : root.t("未连接会话回顾来源。","No recap data source is connected.")) :
                              root.issue.sourceCount ? root.t("暂时没有新的精选资讯。","No fresh picks yet.") : root.t("添加关键词或订阅源，生成第一份早报。","Choose topics or feeds for your first edition.")
                    }
                    Repeater {
                        model: root.tab === 0 ? root.stories : []
                        delegate: AbstractButton {
                            id: news
                            required property var modelData
                            required property int index
                            readonly property bool current: index === root.selected
                            objectName: "morningItem"+index
                            width: mainList.width
                            height: Math.max(94, story.height+22) + (index === 3 ? 33 : 0)
                            hoverEnabled: true
                            onClicked: root.pick(index)
                            Accessible.name: modelData.title
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            Rectangle {
                                anchors.fill:parent; anchors.leftMargin:-12; anchors.rightMargin:-12
                                radius:10; anchors.topMargin: news.index === 3 ? 33 : 0
                                color: news.hovered || news.activeFocus ? root.themeColor("#17283b","#e9ede7") : news.current ? root.themeColor("#101d2c","#ffffff") : "transparent"
                            }
                            Small {
                                visible: news.index === 3
                                text: root.t("更多动态", "More stories"); color: root.themeColor("#8191a8","#606c63")
                                y: 4
                            }
                            Rule { visible: news.index !== 0; y: news.index === 3 ? 33 : 0 }
                            Mono {
                                y: (news.index === 3 ? 33 : 0) + 17
                                width: 47
                                text: String(news.index + 1).padStart(2,"0")
                                color: news.current ? root.themeColor("#ff8387","#365e47") : root.themeColor("#8c9ab0","#606c63")
                                font.pixelSize: 22; font.weight: Font.Normal
                            }
                            Column {
                                id: story
                                y: (news.index === 3 ? 33 : 0) + 11
                                x: 48; width: parent.width-52; spacing: 5
                                Row {
                                    spacing: 10
                                    Small {
                                        text: news.modelData.source
                                        elide: Text.ElideRight; width:Math.min(implicitWidth,story.width*.56); maximumLineCount:1
                                        color:news.current ? root.accent : root.themeColor("#b0c3dc","#58645b")
                                    }
                                    Mono { font.pixelSize:12; text:Qt.formatDateTime(new Date(news.modelData.published),"MM-dd HH:mm") }
                                }
                                Type {
                                    width:parent.width; font.pixelSize:17; font.weight:Font.DemiBold
                                    maximumLineCount:2; elide:Text.ElideRight
                                    color: news.current ? root.accent : root.ink
                                    text: news.modelData.title
                                }
                                Small {
                                    width:parent.width; font.pixelSize:13; visible:!!text
                                    text: news.modelData.reason || news.modelData.summary; maximumLineCount:2; elide:Text.ElideRight
                                }
                            }
                        }
                    }
                    Column {
                        visible: root.tab === 1 && root.work.length > 0
                        width: parent.width; spacing: 10
                        Small { width:parent.width; text:root.t("仅整理会话中明确记录的信息，点击可查看出处。","Based on explicit notes in your chats. Click to see the source.") }
                        LabelText { text:root.t("做了什么","What was done"); font.pixelSize:18 }
                        Small { visible:!root.outcomes.length; text:root.t("没有找到明确记录的工作结果。","No explicit outcomes were recorded.") }
                        Repeater {
                            model: root.tab === 1 ? root.outcomes : []
                            delegate: WorkLine { width:mainList.width; full:true }
                        }
                        LabelText { text:root.t("待跟进","Follow-ups"); font.pixelSize:18 }
                        Small { visible:!root.followUps.length; text:root.t("没有明确记录待跟进事项。","No follow-ups were explicitly recorded.") }
                        Repeater {
                            model: root.tab === 1 ? root.followUps : []
                            delegate: WorkLine { width:mainList.width; full:true }
                        }
                        Small {
                            visible:!!root.work.length && !root.outcomes.length && !root.followUps.length
                            text:root.t("相关会话","Related conversations")
                        }
                        Repeater {
                            model: root.tab === 1 && !root.outcomes.length && !root.followUps.length ? root.work : []
                            delegate: WorkLine { width:mainList.width; full:true }
                        }
                    }
                }
                Column {
                    id: rail
                    Layout.alignment: Qt.AlignTop
                    Layout.preferredWidth: root.wide ? root.inside*.4-42 : root.inside
                    spacing: 20
                    Rectangle {
                        width:parent.width; visible:root.tab === 0 && !!root.article.comment
                        height: thought.height+38
                        radius:15; border.color:root.themeColor("#224957","#e5e8e1")
                        gradient: Gradient {
                            orientation:Gradient.Horizontal
                            GradientStop { position:0; color:root.themeColor("#10303a","#f1f4ee") }
                            GradientStop { position:1; color:root.themeColor("#101e31","#f7f8f5") }
                        }
                        Column {
                            id:thought
                            x:21;y:18;width:parent.width-42;spacing:12
                            RowLayout {
                                width:parent.width; spacing:10
                                Image { objectName:"morningCommentaryMascot"; Layout.preferredWidth:26; Layout.preferredHeight:26; source:"morning-yanami-starry.png"; smooth:true; mipmap:true; fillMode:Image.PreserveAspectFit }
                                Type {
                                    Layout.fillWidth:true; font.weight:Font.Medium; font.pixelSize:15; color:root.accent
                                    text: (root.article.byline || "Umeko")+root.t(" · 点评"," · Take")
                                }
                                Mono { text:"AI"; color:root.themeColor("#7dc7c8","#606c63"); font.pixelSize:12 }
                            }
                            Type {width:parent.width;text:root.article.comment || "";color:root.themeColor("#d2ebf3","#252d28");font.pixelSize:15;lineHeight:1.4}
                        }
                    }
                    Column {
                        visible:root.tab === 0 && root.issue.recap !== undefined
                        width:parent.width;spacing:3
                        RowLayout {
                            width:parent.width
                            LabelText { text:root.t("昨日回顾","Yesterday");font.pixelSize:18 }
                            Item {Layout.fillWidth:true}
                            Press {quiet:true;tint:root.muted;text:root.t("全部  →","View all  →"); onClicked:{root.tab=1;view.contentY=0}}
                        }
                        Small {
                            visible:!root.workPreview.length
                            text:root.work.length ? root.t("未找到明确记录的结果或待跟进事项。","No explicit outcomes or follow-ups were recorded.")
                                                  : root.t("昨天没有找到会话活动。","No recent work.")
                        }
                        Repeater {
                            model:root.workPreview
                            delegate:WorkLine {width:rail.width}
                        }
                    }
                    Column {
                        width:parent.width;spacing:10;visible:!!root.issue.hasTodos
                        RowLayout {
                            width:parent.width
                            LabelText {text:root.t("今日要事","To-dos");font.pixelSize:18}
                            Item {Layout.fillWidth:true}
                            
                        }
                        Small {visible: !root.todos.length; text:root.t("今天暂无待处理事项。","Nothing scheduled today.")}
                        Repeater {
                            model:root.todos.slice(0,6)
                            delegate:RowLayout {
                                id:todo
                                required property var modelData
                                width:rail.width;spacing:12
                                Mono {text:todo.modelData.overdue ? root.t("逾期","Late") : todo.modelData.due || "—";color:root.themeColor("#fab884","#a25a44");Layout.preferredWidth:52}
                                Type {text:todo.modelData.title;Layout.fillWidth:true}
                            }
                        }
                    }
                }
            }
            Column {
                x:root.pad; width:root.inside;visible:root.tab===2;spacing:10
                LabelText {text:root.t("往期早报","Archive")}
                Small {visible:!(root.state.dates||[]).length;text:root.t("还没有保存的早报。","No editions yet.")}
                Repeater {
                    model:root.tab===2 ? root.state.dates || [] : []
                    delegate:Press {
                        required property string modelData
                        width:parent.width; height:48
                        text:modelData+"      "+root.t("打开早报  →","Read  →")
                        onClicked:{root.day=modelData;root.sync();root.pick(0)}
                    }
                }
            }
        }
    }
    component WorkLine: AbstractButton {
        id: workButton
        required property var modelData
        property bool full:false
        height:Math.max(44,info.height+22)
        hoverEnabled:true
        enabled: false
        Accessible.name:modelData.statement || modelData.title
        Rule {anchors.bottom:parent.bottom}
        Mono {text:workButton.modelData.time;y:13;color:root.muted}
        Column {
            id:info;x:57;y:11;width:parent.width-62;spacing:8
            Type {
                width:parent.width
                text:workButton.modelData.statement || workButton.modelData.title
                textFormat:Text.PlainText
                color:workButton.hovered || workButton.activeFocus ? root.accent : root.ink
                maximumLineCount:workButton.full ? 3 : 1;elide:Text.ElideRight
            }
            Small {
                visible:workButton.full; width:parent.width
                textFormat:Text.PlainText
                text:(workButton.modelData.cowork ? "Cowork" : "Coding")+"   ·   "+workButton.modelData.title
            }
            Small {
                visible:!workButton.full && workButton.modelData.kind === "followUps"
                text:root.t("待跟进","Follow-up"); color:root.accent
            }
        }
    }
    Popup {
        id: cardCover
        objectName: "morningRitualCover"
        property string kind: ""
        property string heading: ""
        property bool pending: false
        readonly property alias artStatus: coverIllustration.status
        width: Math.min(root.width - 56, 400)
        anchors.centerIn: Overlay.overlay
        modal: true; focus: true; padding: 24
        background: Rectangle {color:root.themeColor("#101c2c","#ffffff"); radius:14; border.color:root.themeColor("#46576e","#e5e8e1")}
        contentItem: ColumnLayout {
            spacing: 16
            LabelText {text: cardCover.heading; Layout.alignment: Qt.AlignHCenter}
            Image {
                id: coverIllustration
                objectName: "morningRitualCoverArt"
                Layout.preferredWidth: 154
                Layout.preferredHeight: 206
                Layout.alignment: Qt.AlignHCenter
                source: cardCover.visible ? root.cardArt(cardCover.kind) : ""
                fillMode: Image.PreserveAspectFit
            }
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                Press {text: root.t("关闭","Close"); onClicked: cardCover.close()}
                Press {
                    objectName: "morningRitualReveal"
                    text: root.t("翻开","Reveal")
                    enabled: !cardCover.pending
                    primary: true
                    onClicked: root.cardTap(cardCover.kind, null)
                }
            }
        }
    }
    Popup {
        id: cardDetail
        objectName: "morningCardDetails"
        property string titleText: ""
        property string detailText: ""
        property string artKind: ""
        property string artKey: ""
        property bool clockCard: false
        property var clockFace: null
        property bool clockPending: false
        property bool displayClock: clockCard && !!clockFace
        readonly property url artSource: clockCard ? clockDial.artSource : resultIllustration.source
        readonly property int artStatus: clockCard ? clockDial.artStatus : resultIllustration.status
        width: Math.min(root.width - 56, 472)
        anchors.centerIn: Overlay.overlay
        modal: true; focus:true; padding:24
        background:Rectangle {color:root.themeColor("#101c2c","#ffffff"); radius:14; border.color:root.themeColor("#46576e","#e5e8e1")}
        contentItem: ColumnLayout {
            spacing:16
            RowLayout {
                spacing: 18
                Layout.fillWidth: true
                Item {
                    objectName: "morningCardArtFrame"
                    Layout.minimumWidth: 154; Layout.preferredWidth: 154; Layout.maximumWidth: 154
                    Layout.minimumHeight: 206; Layout.preferredHeight: 206; Layout.maximumHeight: 206
                    Image {
                        id: resultIllustration
                        objectName: "morningArtDetail"
                        anchors.fill: parent
                        visible: !cardDetail.clockCard
                        source: visible ? root.resultArt(cardDetail.artKind, cardDetail.artKey) : ""
                        fillMode: Image.PreserveAspectFit
                    }
                    ClockDial {
                        id: clockDial
                        objectName:"morningClockDial"
                        anchors.fill: parent
                        visible: cardDetail.clockCard
                    }
                }
                ColumnLayout {
                    spacing: 12
                    Layout.fillWidth: true
                    Layout.alignment: Qt.AlignTop
                    Layout.topMargin: 18
                    LabelText {
                        objectName: "morningCardTitle"
                        text: cardDetail.displayClock && !clockDial.running ? cardDetail.clockFace.title : cardDetail.titleText
                        Layout.fillWidth:true
                    }
                    Type {
                        objectName: "morningCardCopy"
                        text: cardDetail.displayClock && !clockDial.running ? cardDetail.clockFace.detail : cardDetail.detailText
                        Layout.fillWidth:true
                        wrapMode: Text.Wrap
                    }
                }
            }
            Small {text:root.t("不作为现实事件的预测。","Not a prediction of real events."); Layout.fillWidth:true}
            RowLayout {
                Layout.fillWidth:true
                Item { Layout.fillWidth:true }
                Press {
                    objectName:"morningDialAction"
                    text:root.t("拨针问时","Turn the dial")
                    visible:cardDetail.clockCard && !cardDetail.displayClock
                    enabled:!cardDetail.clockPending
                    primary:true
                    onClicked: root.turnClock()
                }
                Press {text:root.t("关闭","Close"); onClicked:cardDetail.close()}
            }
        }
    }
    Rectangle {
        anchors.bottom:parent.bottom;anchors.bottomMargin:24;anchors.horizontalCenter:parent.horizontalCenter
        visible:!!root.notice; color:root.themeColor("#162e40","#f1f4ee");radius:10;width:message.width+32;height:message.height+24
        Type {id:message;text:root.notice;anchors.centerIn:parent;width:Math.min(implicitWidth,root.width-140)}
    }
    }
}

