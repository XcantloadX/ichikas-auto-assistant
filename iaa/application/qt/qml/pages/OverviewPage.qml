import QtQuick
import KotonebotUi 1.0
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

PageContainer {
    id: root
    showTitle: false
    padding: 0

    required property var configManagerDialog

    property var _allConfigs: []

    function _reload() {
        _allConfigs = JSON.parse(IaaTabManager.allConfigsJson())
    }

    Component.onCompleted: _reload()

    Connections {
        target: IaaTabManager
        function onTabsChanged() { root._reload() }
        function onActiveTabChanged() { root._reload() }
    }

    ScrollView {
        id: scrollView
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: scrollView.availableWidth
            spacing: 0

            // ── Brand（居中）────────────────────────────────────────────────
            RowLayout {
                Layout.topMargin: 48
                Layout.alignment: Qt.AlignHCenter
                spacing: 14

                Rectangle {
                    width: 100
                    height: 100
                    color: "transparent"
                    clip: true

                    Image {
                        anchors.fill: parent
                        source: Shell.resourceUrl("chibi/ichika.png")
                        fillMode: Image.PreserveAspectFit
                        smooth: true
                    }
                }

                ColumnLayout {
                    spacing: 2

                    Label {
                        text: {
                            var h = new Date().getHours()
                            if (h < 6)  return Tr.t("overview.greeting.evening")
                            if (h < 11) return Tr.t("overview.greeting.morning")
                            if (h < 13) return Tr.t("overview.greeting.noon")
                            if (h < 18) return Tr.t("overview.greeting.afternoon")
                            return Tr.t("overview.greeting.evening")
                        }
                        font.pixelSize: 30
                        font.weight: Font.DemiBold
                    }

                    Label {
                        text: Tr.t("app.name") + " v" + Shell.version
                        font.pixelSize: 16
                        opacity: 0.65
                    }
                }
            }

            // ── 有配置 ────────────────────────────────────────────────────────
            ColumnLayout {
                visible: root._allConfigs.length > 0
                Layout.fillWidth: true
                spacing: 0

                // 启动按钮行（居中）
                RowLayout {
                    Layout.topMargin: 28
                    Layout.alignment: Qt.AlignHCenter
                    spacing: 12

                    Button {
                        id: seqBtn
                        readonly property bool isStopMode: IaaTabManager.batchMode === "sequential"
                        highlighted: true
                        enabled: IaaTabManager.batchMode === ""
                                 || (isStopMode && !IaaTabManager.stopAllBusy)
                        leftPadding: 16
                        rightPadding: 16
                        topPadding: 8
                        bottomPadding: 8
                        onClicked: {
                            if (isStopMode) IaaTabManager.stopAll()
                            else IaaTabManager.startAllSequential()
                        }

                        contentItem: Row {
                            spacing: 7
                            anchors.centerIn: parent

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                font.family: "FluentSystemIcons-Regular"
                                font.pixelSize: 17
                                text: seqBtn.isStopMode ? "\uF72A" : "\uF605"
                                color: seqBtn.highlighted ? (AppTheme.isDark ? "black" : "white") : AppTheme.fg
                            }

                            Label {
                                anchors.verticalCenter: parent.verticalCenter
                                text: {
                                    if (!seqBtn.isStopMode)    return Tr.t("overview.start_sequential")
                                    if (IaaTabManager.stopAllBusy) return Tr.t("control.stopping")
                                    return Tr.t("overview.stop_all")
                                }
                                font.pixelSize: 14
                                color: seqBtn.highlighted ? (AppTheme.isDark ? "black" : "white") : AppTheme.fg
                            }
                        }
                    }

                    Button {
                        id: parBtn
                        readonly property bool isStopMode: IaaTabManager.batchMode === "parallel"
                        highlighted: true
                        enabled: IaaTabManager.batchMode === ""
                                 || (isStopMode && !IaaTabManager.stopAllBusy)
                        leftPadding: 16
                        rightPadding: 16
                        topPadding: 8
                        bottomPadding: 8
                        onClicked: {
                            if (isStopMode) IaaTabManager.stopAll()
                            else IaaTabManager.startAllParallel()
                        }

                        contentItem: Row {
                            spacing: 7
                            anchors.centerIn: parent

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                font.family: "FluentSystemIcons-Regular"
                                font.pixelSize: 17
                                text: parBtn.isStopMode ? "\uF72A" : "\uF100"
                                color: parBtn.highlighted ? (AppTheme.isDark ? "black" : "white") : AppTheme.fg
                            }

                            Label {
                                anchors.verticalCenter: parent.verticalCenter
                                text: {
                                    if (!parBtn.isStopMode)    return Tr.t("overview.start_parallel")
                                    if (IaaTabManager.stopAllBusy) return Tr.t("control.stopping")
                                    return Tr.t("overview.stop_all")
                                }
                                font.pixelSize: 14
                                color: parBtn.highlighted ? (AppTheme.isDark ? "black" : "white") : AppTheme.fg
                            }
                        }
                    }
                }

                // 配置小标题
                Label {
                    Layout.topMargin: 28
                    Layout.leftMargin: 40
                    text: Tr.t("nav.config")
                    font.pixelSize: 13
                    font.weight: Font.Medium
                    opacity: 0.55
                }

                // 配置卡片列表（全部配置）
                Flow {
                    Layout.fillWidth: true
                    Layout.topMargin: 10
                    Layout.leftMargin: 32
                    Layout.rightMargin: 32
                    Layout.bottomMargin: 32
                    spacing: 16

                    Repeater {
                        model: root._allConfigs

                        delegate: Rectangle {
                            id: card

                            readonly property int _tabIdx: modelData.tabIndex
                            readonly property var runCtrl: _tabIdx >= 0 ? IaaTabManager.runControllerAt(_tabIdx) : null
                            readonly property var progressBridge: _tabIdx >= 0 ? IaaTabManager.progressBridgeAt(_tabIdx) : null

                            width: 260
                            height: contentCol.implicitHeight + 32
                            radius: 8
                            color: cardHover.containsMouse
                                ? (AppTheme.isDark ? Qt.rgba(1,1,1,0.06) : Qt.rgba(0,0,0,0.06))
                                : (AppTheme.isDark ? Qt.rgba(1,1,1,0.03) : Qt.rgba(0,0,0,0.03))
                            border.color: AppTheme.isDark ? Qt.rgba(1,1,1,0.1) : Qt.rgba(0,0,0,0.1)
                            border.width: 1

                            HoverHandler { id: cardHover }

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    if (card._tabIdx < 0) {
                                        IaaTabManager.openTab(modelData.configName)
                                    } else {
                                        IaaTabManager.setActiveTab(card._tabIdx)
                                    }
                                }
                            }

                            ColumnLayout {
                                id: contentCol
                                anchors {
                                    left: parent.left
                                    right: parent.right
                                    top: parent.top
                                    margins: 16
                                }
                                spacing: 8

                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.configName
                                    font.pixelSize: 15
                                    font.weight: Font.Medium
                                    elide: Text.ElideRight
                                }

                                RowLayout {
                                    spacing: 6

                                    Rectangle {
                                        width: 8
                                        height: 8
                                        radius: 4
                                        color: {
                                            if (card.runCtrl && card.runCtrl.running) return palette.highlight
                                            if (card.runCtrl && card.runCtrl.isQueued) return "#f59e0b"
                                            return AppTheme.isDark ? Qt.rgba(1,1,1,0.3) : Qt.rgba(0,0,0,0.3)
                                        }
                                    }

                                    Label {
                                        text: {
                                            if (!card.runCtrl) return Tr.t("status.ready")
                                            if (card.runCtrl.isQueued) return Tr.t("control.queued")
                                            if (card.runCtrl.isStarting) return Tr.t("control.starting")
                                            if (card.runCtrl.isStopping) return Tr.t("control.stopping")
                                            if (card.runCtrl.running) return Tr.t("status.running")
                                            return Tr.t("status.ready")
                                        }
                                        font.pixelSize: 12
                                        opacity: 0.7
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        text: (card.runCtrl && card.runCtrl.running && card.runCtrl.currentTaskName)
                                            ? "· " + card.runCtrl.currentTaskName
                                            : ""
                                        font.pixelSize: 12
                                        opacity: 0.5
                                        elide: Text.ElideRight
                                    }
                                }

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: visible ? -1 : 0
                                    Layout.minimumHeight: 0
                                    clip: true
                                    spacing: 4
                                    visible: card.runCtrl && card.runCtrl.running

                                    ProgressBar {
                                        Layout.fillWidth: true
                                        value: card.progressBridge ? (card.progressBridge.progressPercent / 100.0) : 0
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        text: card.progressBridge ? card.progressBridge.statusText : ""
                                        font.pixelSize: 11
                                        opacity: 0.55
                                        elide: Text.ElideRight
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // ── 无配置 ────────────────────────────────────────────────────────
            ColumnLayout {
                visible: root._allConfigs.length === 0
                Layout.fillWidth: true
                Layout.topMargin: 32
                Layout.leftMargin: 40
                Layout.bottomMargin: 32
                spacing: 12

                Label {
                    text: Tr.t("overview.no_configs")
                    font.pixelSize: 14
                    opacity: 0.7
                }

                Row {
                    spacing: 5

                    Label {
                        anchors.verticalCenter: parent.verticalCenter
                        text: Tr.t("overview.empty.click")
                        font.pixelSize: 14
                        opacity: 0.7
                    }

                    Button {
                        id: createBtn
                        highlighted: true
                        text: Tr.t("overview.empty.create_button")
                        font.pixelSize: 14
                        topPadding: 4
                        bottomPadding: 4
                        leftPadding: 10
                        rightPadding: 10
                        anchors.verticalCenter: parent.verticalCenter
                        onClicked: root.configManagerDialog.open()
                    }

                    Label {
                        anchors.verticalCenter: parent.verticalCenter
                        text: Tr.t("overview.empty.or_toolbar")
                        font.pixelSize: 14
                        opacity: 0.7
                    }

                    Rectangle {
                        width: 22
                        height: 22
                        radius: 4
                        color: AppTheme.hover
                        anchors.verticalCenter: parent.verticalCenter

                        Text {
                            anchors.centerIn: parent
                            font.family: "FluentSystemIcons-Regular"
                            font.pixelSize: 13
                            text: ""
                            color: AppTheme.fg
                            opacity: 0.7
                        }
                    }

                    Label {
                        anchors.verticalCenter: parent.verticalCenter
                        text: Tr.t("overview.empty.create_suffix")
                        font.pixelSize: 14
                        opacity: 0.7
                    }
                }
            }
        }
    }
}
