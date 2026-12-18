import QtQuick
import QtQuick.Templates as T

T.ScrollBar {
    id: control
    implicitWidth: 14
    topPadding: 4
    bottomPadding: 4
    leftPadding: 0
    rightPadding: 0
    hoverEnabled: true
    property color idleColor: "#526f83"
    property color hoverColor: "#79aeb9"
    property color pressColor: "#9cd8df"
    interactive: true
    policy: T.ScrollBar.AsNeeded
    visible: size > 0 && size < 0.999
    minimumSize: height > 0 ? Math.min(1, 28 / height) : 0
    background: Item {}
    contentItem: Item {
        implicitWidth: 14
        implicitHeight: 14
        Rectangle {
            objectName: "morningScrollThumb"
            anchors.horizontalCenter: parent.horizontalCenter
            height: parent.height
            width: control.pressed || control.hovered ? 5 : 4
            radius: width / 2
            color: control.pressed ? control.pressColor : control.hovered || control.active ? control.hoverColor : control.idleColor
            Behavior on color { ColorAnimation { duration: 100 } }
        }
    }
}
