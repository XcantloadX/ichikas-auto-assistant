import QtQuick
import "../pages" as Pages

// 过渡期宿主：偏好是清单里的固定 tab（没有会话），外壳把 Shell.preferencesCtrl
// 以 prefsCtrl 注入，iaa 的旧偏好页读的是 prefsController。
// 页面重写后本文件随之删除。
Item {
    id: host
    objectName: "preferencesPageHost"

    property var prefsCtrl: null

    Pages.PreferencesPage {
        anchors.fill: parent
        prefsController: host.prefsCtrl
    }
}
