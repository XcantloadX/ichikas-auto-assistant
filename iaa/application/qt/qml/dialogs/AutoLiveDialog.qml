import QtQuick
import KotonebotUi 1.0
import QtQuick.Controls
import QtQuick.Layouts
import "../controls"
import "../components/form"

Dialog {
    id: root
    modal: true
    title: Tr.t("task.auto_live")
    width: 620
    anchors.centerIn: Overlay.overlay
    property var runCtrl: null
    property var presets: []
    property string taskId: ""

    // 外壳任务页以 configure 形态打开本对话框时只会传 taskId，此时运行控制器从
    // 当前 tab 的运行控制器取（与控制页打开时传入的是同一个对象）。
    readonly property var activeRunCtrl: runCtrl
                                            ? runCtrl
                                            : (typeof IaaTabManager !== "undefined"
                                               ? IaaTabManager.activeRunController
                                               : null)

    readonly property string apKeepValue: activeRunCtrl ? activeRunCtrl.apKeepValue : ""
    readonly property string songKeepValue: activeRunCtrl ? activeRunCtrl.songKeepValue : ""

    function defaultPayload() {
        return {
            countMode: "specify",
            count: "10",
            loopMode: "list",
            playMode: "game_auto",
            debugEnabled: false,
            autoSetUnit: false,
            apMultiplier: root.apKeepValue,
            songName: root.songKeepValue,
            latencyCompensationMs: "0"
        }
    }

    property var formData: defaultPayload()

    function updateField(key, value) {
        formData = Object.assign({}, formData, { [key]: value })
    }

    function applyPreset(preset) {
        formData = {
            countMode: preset.countMode,
            count: preset.count,
            loopMode: preset.loopMode,
            playMode: preset.playMode,
            debugEnabled: preset.debugEnabled,
            autoSetUnit: preset.autoSetUnit,
            apMultiplier: preset.apMultiplier,
            songName: preset.songName || root.songKeepValue,
            latencyCompensationMs: preset.latencyCompensationMs || "0"
        }
    }

    function apMultiplierLabel(value) {
        if (value === root.apKeepValue) {
            return Tr.t("auto_live.ap.keep")
        }
        if (value === "maximum") {
            return Tr.t("auto_live.ap.maximum")
        }
        return value
    }

    function apMultiplierValue(label) {
        if (label === Tr.t("auto_live.ap.keep")) {
            return root.apKeepValue
        }
        if (label === Tr.t("auto_live.ap.maximum")) {
            return "maximum"
        }
        return label
    }

    function apMultiplierOptions() {
        return [
            Tr.t("auto_live.ap.keep"),
            Tr.t("auto_live.ap.maximum"),
            "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"
        ]
    }

    function songNameLabel(value) {
        return value === root.songKeepValue ? Tr.t("auto_live.song.keep") : value
    }

    function songNameValue(label) {
        return label === Tr.t("auto_live.song.keep") ? root.songKeepValue : label
    }

    function songNameOptions() {
        return [
            Tr.t("auto_live.song.keep"),
            "メルト",
            "独りんぼエンヴィー"
        ]
    }

    function presetNameLabel(name) {
        return root.activeRunCtrl.autoLivePresetLabel(name)
    }

    onOpened: {
        presets = JSON.parse(root.activeRunCtrl.builtinAutoPresetsJson())
        formData = defaultPayload()
    }

    standardButtons: Dialog.NoButton

    contentItem: ColumnLayout {
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            Label { text: Tr.t("auto_live.preset") }
            Repeater {
                model: root.presets
                delegate: Button {
                    text: root.presetNameLabel(modelData.name)
                    onClicked: root.applyPreset(modelData)
                }
            }
            Button {
                text: Tr.t("auto_live.preset.last")
                onClicked: {
                    var raw = root.activeRunCtrl.lastAutoPresetJson()
                    if (!raw) {
                        Notice.show("error", Tr.t("auto_live.notice.no_last_preset"))
                        return
                    }
                    root.applyPreset(JSON.parse(raw))
                }
            }
        }

        RowLayout {
            Label { text: Tr.t("auto_live.count") }
            RadioButton {
                text: Tr.t("auto_live.count.specify")
                checked: formData.countMode === "specify"
                onClicked: formData = Object.assign({}, formData, { countMode: "specify" })
            }
            TextField {
                enabled: formData.countMode === "specify"
                text: formData.count
                placeholderText: Tr.t("auto_live.count.placeholder")
                onTextEdited: formData = Object.assign({}, formData, { count: text })
            }
            RadioButton {
                text: Tr.t("auto_live.count.all")
                checked: formData.countMode === "all"
                onClicked: formData = Object.assign({}, formData, { countMode: "all" })
            }
        }

        RowLayout {
            Label { text: Tr.t("auto_live.loop_mode") }
            RadioButton {
                text: Tr.t("auto_live.loop.single")
                checked: formData.loopMode === "single"
                onClicked: formData = Object.assign({}, formData, { loopMode: "single" })
            }
            RadioButton {
                text: Tr.t("auto_live.loop.list")
                checked: formData.loopMode === "list"
                onClicked: formData = Object.assign({}, formData, { loopMode: "list" })
            }
            RadioButton {
                text: Tr.t("auto_live.loop.random")
                checked: formData.loopMode === "random"
                onClicked: formData = Object.assign({}, formData, { loopMode: "random" })
            }
        }

        FormNotice {
            visible: formData.playMode === "script_auto"
            style: "info"
            content: Tr.t("auto_live.notice.ap_locked_zero")
        }

        RowLayout {
            Label { text: Tr.t("auto_live.play_mode") }
            RadioButton {
                text: Tr.t("auto_live.play.game_auto")
                checked: formData.playMode === "game_auto"
                onClicked: formData = Object.assign({}, formData, { playMode: "game_auto" })
            }
            RadioButton {
                text: Tr.t("auto_live.play.script_auto")
                checked: formData.playMode === "script_auto"
                onClicked: formData = Object.assign({}, formData, { playMode: "script_auto", apMultiplier: "0" })
            }
        }

        RowLayout {
            Label { text: Tr.t("auto_live.ap_multiplier") }
            Select {
                model: root.apMultiplierOptions()
                enabled: formData.playMode !== "script_auto"
                currentIndex: Math.max(0, model.indexOf(root.apMultiplierLabel(formData.apMultiplier)))
                onActivated: formData = Object.assign({}, formData, { apMultiplier: root.apMultiplierValue(model[currentIndex]) })
            }
        }

        FormTextField {
            visible: root.formData.playMode === "script_auto"
            label: Tr.t("auto_live.latency_compensation.label")
            help: Tr.t("auto_live.latency_compensation.help")
            value: root.formData.latencyCompensationMs
            placeholder: ""
            onUserEdited: function(v) { root.updateField("latencyCompensationMs", v) }
        }

        RowLayout {
            Label { text: Tr.t("auto_live.song_name") }
            ComboBox {
                Layout.fillWidth: true
                model: root.songNameOptions()
                editable: true
                enabled: formData.loopMode === "single"
                currentIndex: Math.max(0, model.indexOf(root.songNameLabel(formData.songName)))
                onActivated: formData = Object.assign({}, formData, { songName: root.songNameValue(model[currentIndex]) })
                onEditTextChanged: formData = Object.assign({}, formData, { songName: root.songNameValue(editText) })
            }
        }

        CheckBox {
            text: Tr.t("auto_live.debug_display")
            checked: formData.debugEnabled
            onToggled: formData = Object.assign({}, formData, { debugEnabled: checked })
        }
        CheckBox {
            text: Tr.t("auto_live.auto_set_unit")
            checked: formData.autoSetUnit
            onToggled: formData = Object.assign({}, formData, { autoSetUnit: checked })
        }

        RowLayout {
            Layout.alignment: Qt.AlignRight
            Button { text: Tr.t("common.cancel"); onClicked: root.close() }
            Button {
                text: Tr.t("common.start")
                highlighted: true
                onClicked: {
                    try {
                        root.activeRunCtrl.runAutoLive(JSON.stringify(root.formData))
                        // 外壳任务页会监听 accepted 并再调一次 Tasks.commitConfigure() -> start_task('auto_live')
                        // （不带 plan 参数）；既然此处已带 plan 直接启动，taskId 非空时只 close 不 accept。
                        if (root.taskId) {
                            root.close()
                        } else {
                            root.accept()
                        }
                    } catch (error) {
                        Notice.show("error", String(error))
                    }
                }
            }
        }
    }
}
