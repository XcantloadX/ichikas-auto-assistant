import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import KotonebotUi 1.0

// iaa 的启动画面：形态与 kaa 的启动画面一致（品牌图 + 应用名 + 版本 + 启动阶段 + 进度），
// 由外壳在 Boot 未完成时盖住主界面显示。
Rectangle {
    anchors.fill: parent

    color: palette.window

    Column {
        anchors.centerIn: parent
        spacing: 20

        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            source: Shell.iconPath
            visible: Shell.iconPath.length > 0
            width: 120
            height: 120
            fillMode: Image.PreserveAspectFit
            smooth: true
            // 与侧栏、关于页同一个 256 原图，避免小图被拉大
            sourceSize.width: 256
            sourceSize.height: 256
            mipmap: true
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Shell.appName
            color: palette.windowText
            font.pixelSize: 36
            font.weight: Font.DemiBold
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Shell.version.length > 0 ? "v" + Shell.version : ""
            color: palette.windowText
            opacity: 0.45
            font.pixelSize: 15
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Boot.stageTitle
            visible: Boot.stageTitle.length > 0
            color: palette.windowText
            opacity: 0.6
            font.pixelSize: 15
        }

        BusyIndicator {
            objectName: "splashBusyIndicator"
            anchors.horizontalCenter: parent.horizontalCenter
            running: Boot.state !== "ready"
            implicitWidth: 48
            implicitHeight: 48
        }

        ProgressBar {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 220
            from: 0
            to: 1
            value: Boot.progress
        }
    }
}
