import QtQuick
import KotonebotUi 1.0
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../dialogs"

PageContainer {
    id: root
    title: Tr.t("nav.control")
    property var tasks: []
    required property var runCtrl
    required property var progressCtrl

    readonly property bool ctrl_running:    runCtrl ? runCtrl.running    : false
    readonly property bool ctrl_isStarting: runCtrl ? runCtrl.isStarting : false
    readonly property bool ctrl_isStopping: runCtrl ? runCtrl.isStopping : false
    readonly property bool ctrl_isQueued:   runCtrl ? runCtrl.isQueued   : false
    readonly property bool ctrl_exportBusy: runCtrl ? runCtrl.exportBusy : false
    readonly property string ctrl_taskName: runCtrl ? runCtrl.currentTaskName : ""
    readonly property bool ctrl_busy: ctrl_isStarting || ctrl_isStopping || ctrl_isQueued

    function reloadTasks() {
        tasks = root.runCtrl ? JSON.parse(root.runCtrl.tasksStateJson()) : []
    }

    Component.onCompleted: reloadTasks()

    Connections {
        target: root.runCtrl
        function onTasksChanged() { root.reloadTasks() }
    }

    // 任务名走文案键，切界面语言后重新取一次。
    Connections {
        target: Shell
        function onLanguageChanged() { root.reloadTasks() }
    }

    AutoLiveDialog {
        id: autoLiveDialog
        runCtrl: root.runCtrl
    }

    Dialog {
        id: mainStoryDialog
        title: Tr.t("control.main_story_confirm.title")
        modal: true
        standardButtons: Dialog.NoButton
        width: 420
        anchors.centerIn: Overlay.overlay
        contentItem: ColumnLayout {
            spacing: 12
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: Tr.t("control.main_story_confirm.content")
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                Button { text: Tr.t("common.cancel"); onClicked: mainStoryDialog.close() }
                Button {
                    text: Tr.t("common.start")
                    highlighted: true
                    onClicked: {
                        mainStoryDialog.close()
                        if (root.runCtrl) root.runCtrl.runTask("main_story")
                    }
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 16

        GroupBox {
            Layout.fillWidth: true
            title: Tr.t("control.group.run")

            ColumnLayout {
                anchors.fill: parent
                spacing: 10

                RowLayout {
                    Layout.fillWidth: true
                    Button {
                        text: {
                            if (root.ctrl_isQueued)   return Tr.t("control.queued")
                            if (root.ctrl_isStarting) return Tr.t("control.starting")
                            if (root.ctrl_isStopping) return Tr.t("control.stopping")
                            if (root.ctrl_running)    return Tr.t("control.stop")
                            return Tr.t("control.start")
                        }
                        enabled: !root.ctrl_busy
                        highlighted: !root.ctrl_running
                        onClicked: {
                            if (root.ctrl_running) root.runCtrl.stop()
                            else if (root.runCtrl) root.runCtrl.startRegular()
                        }
                    }
                    Button {
                        text: root.ctrl_exportBusy ? Tr.t("control.exporting_report") : Tr.t("control.export_report")
                        enabled: !root.ctrl_exportBusy
                        onClicked: { if (root.runCtrl) root.runCtrl.exportReport() }
                    }
                    Item { Layout.fillWidth: true }
                    Label {
                        text: root.ctrl_taskName
                            ? Tr.t("control.current_task").replace(
                                "{task}",
                                root.ctrl_taskName
                            )
                            : ""
                    }
                }

                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: root.progressCtrl ? root.progressCtrl.statusText : ""
                }
                ProgressBar {
                    Layout.fillWidth: true
                    from: 0
                    to: 100
                    value: root.progressCtrl ? root.progressCtrl.progressPercent : 0
                }
                Label {
                    Layout.fillWidth: true
                    visible: !!(root.progressCtrl && root.progressCtrl.lastErrorText)
                    color: "#b91c1c"
                    wrapMode: Text.Wrap
                    text: root.progressCtrl ? root.progressCtrl.lastErrorText : ""
                }
            }
        }

        GroupBox {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumWidth: 0
            implicitWidth: 0
            title: Tr.t("control.group.tasks")

            ScrollView {
                id: taskScroll
                anchors.fill: parent
                implicitWidth: 0
                clip: true
                contentWidth: width
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                GridLayout {
                    id: taskGrid
                    width: taskScroll.width
                    columns: 3
                    rowSpacing: 8
                    columnSpacing: 8

                    Repeater {
                        model: root.tasks
                        delegate: Frame {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            Layout.preferredWidth: (
                                taskGrid.width - taskGrid.columnSpacing * (taskGrid.columns - 1)
                            ) / taskGrid.columns
                            Layout.preferredHeight: 76
                            padding: 10

                            RowLayout {
                                anchors.fill: parent
                                spacing: 10

                                Switch {
                                    visible: !!modelData.checkable
                                    checked: !!modelData.enabled
                                    enabled: !root.ctrl_busy
                                    onToggled: { if (root.runCtrl) root.runCtrl.setRegularTaskEnabled(modelData.id, checked) }
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.name
                                    wrapMode: Text.WordWrap
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                    verticalAlignment: Text.AlignVCenter
                                }
                                Button {
                                    Layout.preferredWidth: 78
                                    Layout.minimumWidth: 68
                                    text: Tr.t("control.run_task")
                                    enabled: !root.ctrl_busy
                                    onClicked: {
                                        if (modelData.id === "auto_live") {
                                            root.autoLiveDialog.open()
                                        } else if (modelData.id === "main_story") {
                                            mainStoryDialog.open()
                                        } else if (root.runCtrl) {
                                            root.runCtrl.runTask(modelData.id)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
