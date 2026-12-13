import QtQuick
import "../pages" as Pages

// 过渡期宿主：外壳注入 settingsCtrl，iaa 的旧设置页读的是 formController。
// 页面重写后本文件随之删除。
Item {
    id: host
    objectName: "settingsPageHost"

    property var settingsCtrl: null

    Pages.SettingsPage {
        anchors.fill: parent
        formController: host.settingsCtrl
    }
}
