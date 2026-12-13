import QtQuick
import "../pages" as Pages

// 过渡期宿主：外壳按控制器键注入 runCtrl（运行控制器）与 progressCtrl（进度桥），
// iaa 的旧控制页读的是 runCtrl / progBridge。页面重写后本文件随之删除。
Item {
    id: host
    objectName: "controlPageHost"

    property var runCtrl: null
    property var progressCtrl: null

    Pages.ControlPage {
        anchors.fill: parent
        runCtrl: host.runCtrl
        progBridge: host.progressCtrl
    }
}
