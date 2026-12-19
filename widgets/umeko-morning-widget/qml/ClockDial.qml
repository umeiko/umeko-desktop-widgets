import QtQuick

Item {
    id: dial
    implicitWidth: 154
    implicitHeight: 206
    clip: true
    Accessible.role: Accessible.Graphic
    Accessible.name: qsTr("时轮钟面")
    property bool reduceMotion: false
    readonly property bool running: spin.running
    readonly property url artSource: plate.source
    readonly property int artStatus: plate.status
    property int displayedIndex: -1
    property int queuedIndex: -1
    property real sweep: 44
    property real hourSweep: 305
    property real pulse: 0
    readonly property real pivotX: 570
    readonly property real pivotY: 478
    readonly property var marks: [
        [570,147],[734,207],[852,320],[903,471],[864,648],[751,777],
        [573,828],[390,778],[235,643],[210,471],[263,299],[397,206]
    ]
    signal settled(int index)
    function angle(index) {
        let m = marks[index]
        let a = Math.atan2(m[0]-pivotX, pivotY-m[1])*180/Math.PI
        return (a+360)%360
    }
    function setResult(index, animate) {
        if (!Number.isInteger(index) || index < 0 || index >= marks.length || running)
            return false
        queuedIndex = index
        displayedIndex = -1
        pulse = 0
        if (animate && !reduceMotion) {
            spin.start()
        } else {
            sweep = angle(index)
            hourSweep = angle((index+2)%12)
            finish()
        }
        return true
    }
    function finish() {
        if (queuedIndex < 0) return
        displayedIndex = queuedIndex
        queuedIndex = -1
        pulse = 1
        settled(displayedIndex)
    }
    onSweepChanged: ink.requestPaint()
    onHourSweepChanged: ink.requestPaint()
    onDisplayedIndexChanged: ink.requestPaint()
    onPulseChanged: ink.requestPaint()

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "#302749" }
            GradientStop { position: .50; color: "#473453" }
            GradientStop { position: 1; color: "#211933" }
        }
    }

    Image {
        id: plate
        // Art is a 3:2 plate with recessed dial at (570,478). Use the dial's
        // intrinsic crop in portrait without distorting the artwork or hand bearings.
        width: dial.width * (1536 / 1140)
        height: width * (1024 / 1536)
        x: dial.width / 2 - dial.pivotX * width / 1536
        y: dial.height / 2 - 1 - dial.pivotY * height / 1024
        source: "result-art/clock-plate.jpg"
        asynchronous: true
        fillMode: Image.PreserveAspectFit
        onPaintedWidthChanged: ink.requestPaint()
        onPaintedHeightChanged: ink.requestPaint()
        onStatusChanged: ink.requestPaint()
    }

    // Blend the original wider plate into the portrait grounds, with no hard crop bars.
    Rectangle {
        x: 2; y: plate.y - 1; width: dial.width - 4; height: 18
        gradient: Gradient {
            GradientStop { position: 0; color: "#372b4b" }
            GradientStop { position: 1; color: "#00372b4b" }
        }
    }
    Rectangle {
        x: 2; y: plate.y + plate.height - height + 1; width: dial.width - 4; height: 22
        gradient: Gradient {
            GradientStop { position: 0; color: "#0028203b" }
            GradientStop { position: 1; color: "#28203b" }
        }
    }

    ParallelAnimation {
        id: spin
        NumberAnimation {
            target: dial; property: "sweep"
            to: 720 + dial.angle(Math.max(0,dial.queuedIndex)); duration: 1650
            easing.type: Easing.OutCubic
        }
        NumberAnimation {
            target: dial; property: "hourSweep"
            to: 720 + dial.angle((Math.max(0,dial.queuedIndex)+2)%12); duration: 1630
            easing.type: Easing.OutQuart
        }
        onFinished: dial.finish()
    }

    Canvas {
        id: ink
        anchors.fill: parent
        onPaint: {
            const c = getContext("2d");
            c.reset();
            c.clearRect(0,0,width,height);
            if (!plate.paintedWidth || !plate.paintedHeight) return;
            c.translate(plate.x + (plate.width-plate.paintedWidth)/2,
                        plate.y + (plate.height-plate.paintedHeight)/2)
            c.scale(plate.paintedWidth/1536,plate.paintedHeight/1024)
            function pointer(ang, length, halfWidth, tint) {
                c.save()
                c.translate(dial.pivotX,dial.pivotY)
                c.rotate(ang*Math.PI/180)
                const gold = c.createLinearGradient(-halfWidth,0,halfWidth,0)
                gold.addColorStop(0,"#634020")
                gold.addColorStop(.31,tint)
                gold.addColorStop(.52,"#fff0c9")
                gold.addColorStop(1,"#ad7430")
                c.fillStyle=gold
                c.strokeStyle="#3c2740"
                c.lineWidth=4.0
                c.shadowColor="#312045"
                c.shadowBlur=6
                c.shadowOffsetY=4
                c.beginPath()
                c.moveTo(0,-length)
                c.lineTo(-halfWidth*.87,-length+44)
                c.lineTo(-halfWidth*.31,-length+39)
                c.lineTo(-halfWidth*.21,-61)
                c.quadraticCurveTo(-halfWidth*1.32,-45,-halfWidth*.63,-35)
                c.quadraticCurveTo(-halfWidth*.41,-25,-halfWidth*.26,-24)
                c.lineTo(halfWidth*.26,-24)
                c.quadraticCurveTo(halfWidth*.41,-25,halfWidth*.63,-35)
                c.quadraticCurveTo(halfWidth*1.32,-45,halfWidth*.21,-61)
                c.lineTo(halfWidth*.31,-length+39)
                c.lineTo(halfWidth*.87,-length+44)
                c.closePath(); c.fill(); c.stroke()
                c.restore()
            }
            pointer(dial.hourSweep,208,30,"#cfac70")
            pointer(dial.sweep,318,20,"#ead4a0")
            if (dial.displayedIndex < 0) return
            const m=dial.marks[dial.displayedIndex]
            const g=c.createRadialGradient(m[0],m[1],7,m[0],m[1],75)
            g.addColorStop(0,"rgba(255,233,168,0.54)")
            g.addColorStop(.48,"rgba(240,199,120,0.19)")
            g.addColorStop(1,"rgba(237,192,116,0)")
            c.globalAlpha=dial.pulse
            c.fillStyle=g
            c.beginPath();c.arc(m[0],m[1],75,0,2*Math.PI);c.fill()
            c.globalAlpha=dial.pulse * .82
            c.strokeStyle="#ffe4ad"
            c.lineWidth=6
            c.beginPath()
            c.arc(m[0],m[1],31,0,2*Math.PI)
            c.stroke()
        }
    }
    Canvas {
        anchors.fill: parent
        Accessible.ignored: true
        onPaint: {
            const c = getContext("2d")
            c.reset()
            c.scale(width/154,height/206)
            const tau = Math.PI*2
            const bronze = "#594025", shadow = "#291a30", bright = "#e8c683"
            c.lineJoin="round"; c.lineCap="round"
            const edge = c.createLinearGradient(2,0,15,0)
            edge.addColorStop(0,"#402b28"); edge.addColorStop(.26,"#9c693c")
            edge.addColorStop(.41,"#f3cf91"); edge.addColorStop(.53,"#875632")
            edge.addColorStop(.72,"#cda05e"); edge.addColorStop(1,"#614329")

            function groove(path, width) {
                c.beginPath(); path()
                c.lineWidth=width+1.22; c.strokeStyle=shadow; c.stroke()
                c.lineWidth=width; c.strokeStyle=bronze; c.stroke()
                c.lineWidth=width*.60; c.strokeStyle="#ae7945"; c.stroke()
                c.lineWidth=width*.26; c.strokeStyle=bright; c.stroke()
            }
            function bead(x,y,r) {
                c.fillStyle="#513124"
                c.beginPath(); c.arc(x+.32,y+.5,r+.31,0,tau); c.fill()
                const g=c.createRadialGradient(x-r*.3,y-r*.45,.02,x,y,r)
                g.addColorStop(0,"#ffe7b0"); g.addColorStop(.47,"#c99858")
                g.addColorStop(.80,"#9b6239"); g.addColorStop(1,"#654226")
                c.fillStyle=g; c.beginPath(); c.arc(x,y,r,0,tau); c.fill()
            }
            function tendril(x,y,angle,length,flip) {
                c.save(); c.translate(x,y); c.rotate(angle); c.scale(length/12,flip)
                groove(function() {
                    c.moveTo(0,0); c.bezierCurveTo(2,-4,5,-7,9,-6)
                    c.bezierCurveTo(12,-6,13,-2,10,-1)
                    c.bezierCurveTo(7.5,-.4,7,-3.7,9.8,-3.6)
                },1.15)
                c.restore()
            }
            function leaf(x,y,angle,k) {
                c.save(); c.translate(x,y); c.rotate(angle); c.scale(k,k)
                const gold=c.createLinearGradient(0,-2,6,3)
                gold.addColorStop(0,"#563622"); gold.addColorStop(.35,"#a57241")
                gold.addColorStop(.55,"#f3cb89"); gold.addColorStop(1,"#805434")
                c.fillStyle=gold; c.strokeStyle="#452d29"; c.lineWidth=.38
                c.beginPath(); c.moveTo(0,0)
                c.bezierCurveTo(2,-4.9,6,-4.5,9,-5); c.bezierCurveTo(7,-1,5.8,1.9,0,0)
                c.fill(); c.stroke()
                c.strokeStyle="#f2ce86"; c.lineWidth=.36
                c.beginPath(); c.moveTo(.8,-.2); c.quadraticCurveTo(5.1,-1.4,7.5,-4); c.stroke()
                c.restore()
            }
            function gear(x,y,rx,ry,number,width){
                groove(function(){
                    for(let i=0;i<number*4;i++){
                        const a=tau*i/(number*4)
                        const r=i%4===1||i%4===2 ? 1 : .84
                        const xx=x+rx*r*Math.cos(a), yy=y+ry*r*Math.sin(a)
                        if(i===0)c.moveTo(xx,yy);else c.lineTo(xx,yy)
                    }
                    c.closePath()
                },width)
            }
            function hourglass(x,y,k) {
                c.save();c.translate(x,y);c.scale(k,k)
                const glass=c.createLinearGradient(-6,-8,6,8)
                glass.addColorStop(0,"#6f4f55");glass.addColorStop(.46,"#302741")
                glass.addColorStop(1,"#946851")
                c.fillStyle=glass
                c.beginPath();c.moveTo(-5.2,-7)
                c.bezierCurveTo(-5.2,-3,-2,-1,0,0)
                c.bezierCurveTo(-2,1,-5.2,3,-5.2,7)
                c.lineTo(5.2,7)
                c.bezierCurveTo(5.2,3,2,1,0,0)
                c.bezierCurveTo(2,-1,5.2,-3,5.2,-7)
                c.closePath();c.fill()
                groove(function(){
                    c.moveTo(-5.8,-7.4);c.lineTo(5.8,-7.4)
                    c.moveTo(-6.4,7.4);c.lineTo(6.4,7.4)
                    c.moveTo(-4.8,-6.9);c.quadraticCurveTo(-4.8,-2.8,0,0)
                    c.quadraticCurveTo(-4.8,2.8,-4.8,6.9)
                    c.moveTo(4.8,-6.9);c.quadraticCurveTo(4.8,-2.8,0,0)
                    c.quadraticCurveTo(4.8,2.8,4.8,6.9)
                },1.13)
                c.fillStyle="#e9bf79"
                c.beginPath();c.moveTo(-3.2,-4.7);c.quadraticCurveTo(-.7,-5.7,3.2,-4.7)
                c.lineTo(0,-.9);c.closePath();c.fill()
                c.beginPath();c.moveTo(-3.2,6.3);c.lineTo(0,3.9);c.lineTo(3.2,6.3);c.closePath();c.fill()
                bead(0,1.8,.47)
                c.restore()
            }
            function cornerCog(x,y,sx,sy) {
                c.save();c.translate(x,y);c.scale(sx,sy)
                // Reveal the inner-facing teeth only; trim and vine go over them.
                c.beginPath();c.moveTo(0,3);c.lineTo(22,3);c.lineTo(22,18)
                c.quadraticCurveTo(9,19,2,20);c.closePath();c.clip()
                c.globalAlpha=.89
                gear(9,10,8.4,8.4,10,1.21)
                groove(function(){c.arc(9,10,4.9,0,tau)},.58)
                for(let i=0;i<5;i++){
                    const angle=i*tau/5
                    groove(function(){c.moveTo(9+2.5*Math.cos(angle),10+2.5*Math.sin(angle))
                        c.lineTo(9+4.7*Math.cos(angle),10+4.7*Math.sin(angle))},.57)
                }
                bead(9,10,1.15)
                c.restore()
            }
            function side() {
                // Continuous dark raised rail with interrupted filaments and springs.
                c.beginPath();c.moveTo(4,4)
                c.bezierCurveTo(8,13,8,29,7,47)
                c.bezierCurveTo(4,79,6.5,130,6,160)
                c.bezierCurveTo(5.5,186,8,194,4,202)
                c.lineTo(1,202);c.lineTo(1,4);c.closePath()
                c.fillStyle=edge;c.fill()
                groove(function() {
                    c.moveTo(3.7,3);c.bezierCurveTo(4.8,6,17,5,20,9)
                    c.bezierCurveTo(14,14,12,23,8,36)
                    c.bezierCurveTo(6.3,56,6.2,71,5.7,94)
                    c.bezierCurveTo(5.5,123,6,151,7.7,170)
                    c.bezierCurveTo(10.2,189,13,192,20,198)
                    c.bezierCurveTo(15,201,6.6,199,3.7,203)
                },1.65)
                groove(function(){
                    c.moveTo(7.2,73);c.bezierCurveTo(1.8,82,2.5,105,6,113)
                    c.bezierCurveTo(9.4,122,8.8,137,7.2,143)
                },1.08)
                for (let j=0;j<8;j++){
                    const y=42+j*17.4
                    tendril(6.4,y,1.36,9,1)
                    leaf(6.4,y+4,.38,.63)
                    bead(4.7,y-3,.69)
                }
            }
            side(); c.save(); c.translate(154,0); c.scale(-1,1); side(); c.restore()

            cornerCog(0,0,1,1);cornerCog(154,0,-1,1)
            cornerCog(0,206,1,-1);cornerCog(154,206,-1,-1)

            function corner() {
                groove(function(){
                    c.moveTo(5,4); c.bezierCurveTo(14,9,29,2,39,6)
                    c.bezierCurveTo(46,10,42,19,36,17)
                    c.bezierCurveTo(33,15,35,11,38,12)
                },1.65)
                groove(function(){
                    c.moveTo(5,5); c.bezierCurveTo(22,11,30,21,28,29)
                    c.bezierCurveTo(27,34,20,32,19,29)
                    c.bezierCurveTo(18,26,20,23,23,25)
                },1.5)
                groove(function(){
                    c.moveTo(9,7);c.bezierCurveTo(14,9,12,17,8,18)
                    c.bezierCurveTo(5,19,6,13,8,14)
                },1.1)
                leaf(16,10,-.2,.84); leaf(22,15,.53,.86)
                leaf(27,22,.81,.71); leaf(30,10,-.65,.7)
                leaf(5,22,1.05,.68); leaf(9,28,.69,.53)
                bead(7,7,1.65); bead(15,16,1.10); bead(23,31,.95); bead(45,8,.81)
            }
            for (let sx of [1,-1]){
                for (let sy of [1,-1]){
                    c.save();c.translate(sx<0?154:0, sy<0?206:0)
                    c.scale(sx,sy);corner();c.restore()
                }
            }

            // Orbital marks are joined to the curling shoulders, not floating stars.
            groove(function() {
                c.moveTo(27,29);c.bezierCurveTo(44,17,48,10,60,8)
                c.bezierCurveTo(70,5.3,73,6.8,77,10)
                c.bezierCurveTo(81,6.8,84,5.3,94,8)
                c.bezierCurveTo(106,10,110,17,127,29)
            },1.45)
            groove(function() {
                c.moveTo(32,29);c.bezierCurveTo(48,19,54,14,62,15)
                c.bezierCurveTo(71,17,83,17,92,15)
                c.bezierCurveTo(100,14,106,19,122,29)
            },.73)
            for (let i=0;i<5;i++){
                const x=49+i*14, y=22+Math.abs(i-2)*2.45
                if(i===2){
                    groove(function(){
                        c.moveTo(x-7.2,y+5); c.bezierCurveTo(x-9,y-1,x-8,y-5,x-5,y-7.6)
                        c.moveTo(x+7.2,y+5); c.bezierCurveTo(x+9,y-1,x+8,y-5,x+5,y-7.6)
                    },.64)
                    hourglass(x,y,.78)
                } else {
                    c.save();c.translate(x,y);c.scale(i<2?1:-1,1)
                    const moon=c.createLinearGradient(-3,-3,2,3)
                    moon.addColorStop(0,"#f1d092");moon.addColorStop(1,"#805434")
                    c.fillStyle=moon;c.beginPath();c.moveTo(0,-2.7)
                    c.bezierCurveTo(-4.5,-3,-4.5,3,0,2.7)
                    c.bezierCurveTo(i===0||i===4?-2.5:-1,1,i===0||i===4?-2.5:-1,-1,0,-2.7)
                    c.fill();c.restore()
                }
            }
            bead(77,5.9,1.22)
            for(let i=0;i<7;i++){ bead(52+i*8.2,12.8-Math.sin(i/6*Math.PI)*3.2,.52) }

            // Watch-chain loops run from the side rails to a hanging hourglass.
            groove(function(){c.moveTo(23,176);c.bezierCurveTo(31,189,46,198,64,193)
                c.moveTo(131,176);c.bezierCurveTo(123,189,108,198,90,193)},1.18)
            for(let i=0;i<9;i++){
                const x=26+i*4.45, y=180+Math.sin(i/10*Math.PI*.93)*14
                for(const sign of [1,-1]){
                    c.save();c.translate(sign===1?x:154-x,y);c.rotate(sign*(.54-i*.100))
                    groove(function(){c.ellipse(0,0,2.83,1.22,0,0,tau)},.72)
                    c.restore()
                }
            }
            tendril(55,193,-1.55,11.9,1);tendril(99,193,-1.60,11.9,-1)
            leaf(61,189,-1.12,.73);leaf(93,188,-2.05,.72)
            gear(77,190.5,14.7,12.1,12,1.15)
            gear(55,187,4.7,4.7,8,.71);gear(99,187,4.7,4.7,8,.71)
            bead(55,187,.83);bead(99,187,.83)
            c.fillStyle="#3c2b44"
            c.beginPath();c.ellipse(77,190.5,9,10,0,0,tau);c.fill()
            hourglass(77,190.5,1.31)
        }
    }
}
