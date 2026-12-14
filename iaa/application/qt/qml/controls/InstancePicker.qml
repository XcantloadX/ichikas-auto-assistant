pragma ComponentBehavior: Bound

import QtQuick
import KotonebotUi 1.0
import QtQuick.Controls
import QtQuick.Layouts
import ".." as App

// 选择器 + 加载指示器 + 刷新按钮（裸控件版本，不带 label/binding 封装）。
// loading 时显示占位项、禁用交互、刷新按钮文案切换。需要 label/binding 请使用 FormInstancePicker。
RowLayout {
    id: root

    property var options: []
    property bool loading: false
    property int currentIndex: -1
    readonly property var currentValue: comboBox.currentValue

    signal activated()
    signal refreshTriggered()

    Select {
        id: comboBox
        Layout.fillWidth: true
        enabled: root.enabled && !root.loading
        model: root.loading ? [{label: Tr.t("common.loading"), value: ""}] : (root.options || [])
        textRole: "label"
        valueRole: "value"
        currentIndex: root.loading ? 0 : root.currentIndex
        onActivated: root.activated()
    }

    BusyIndicator {
        visible: root.loading
        running: root.loading
        Layout.preferredWidth: 20
        Layout.preferredHeight: 20
    }

    Button {
        text: root.loading ? Tr.t("settings.action.loading") : Tr.t("settings.action.refresh")
        enabled: root.enabled && !root.loading
        onClicked: root.refreshTriggered()
    }
}
