"""Native PetCore settings contribution. No live preview means cancellation has no side effects."""

from petcore.ui.settings.base import SettingsPage
from PySide6.QtWidgets import QCheckBox, QPushButton, QSpinBox

from .preferences import Options


class TwinsPage(SettingsPage):
    title = "双生"

    def __init__(self, host, runtime):
        super().__init__(host)
        self.runtime = runtime
        self.fields = {}
        show = self.section("双生", level=3)
        action = QPushButton("打开双生面板")
        action.setEnabled(runtime is not None and not runtime.stopped)
        action.clicked.connect(self._open)
        show.add_row(
            "选择搭档和动作",
            action,
            "选本地目录、指定谁起跳，也可以随时切回内置搭档。",
            search_keys=("Spine", "双宠", "滑铲", "抬头", "腾跃", "模型导入"),
        )
        play = self.section("活动与节奏", level=3)
        self._toggle(
            play, "automatic", "自动互动", "在同一屏幕靠近并停留后触发互动。点一只，附近的搭档会回应。"
        )
        self._toggle(
            play,
            "active_games",
            "自动追逐和腾跃",
            "关闭后，相遇时只自动进行日常互动，仍可手动点播追逐、过招和腾跃。",
        )
        self.interval = QSpinBox()
        self.interval.setRange(15, 300)
        self.interval.setSuffix(" 秒")
        self.interval.setSingleStep(5)
        self.interval.valueChanged.connect(lambda _value: self.changed.emit())
        play.add_row(
            "互动间隔",
            self.interval,
            "从上次互动结束计时。间隔结束后仍需相遇。",
            search_keys=("追逐", "频率"),
        )
        self._toggle(
            play,
            "roam",
            "自由散步",
            "两只可以分别走动、张望、打盹。单只的大小、播放速度和固定位置可在它的右键菜单设置。",
        )
        self._toggle(
            play,
            "gravity",
            "重力与窗口停靠",
            "松手后落在下方可见的应用窗口顶边或桌面底部。仅在 Windows 上检测其他窗口的边界。",
        )
        view = self.section("显示方式", level=3)
        self._toggle(
            view, "launch", "载入扩展时显示双宠", "只在桌宠启动或扩展重新加载后生效，不更改系统开机启动。"
        )
        self._toggle(
            view,
            "replace_pet",
            "暂时收起发起桌宠",
            "双宠出现后收起发起操作的宿主桌宠。收起双宠或停用扩展时恢复。",
        )
        self._toggle(view, "on_top", "双宠窗口置顶", "让两个透明窗口显示在普通窗口上方。")
        data = self.section("本机数据", level=3)
        self.forget = QCheckBox("保存时清除")
        self.forget.setEnabled(
            runtime is not None and runtime.ports.storage is not None and not runtime.stopped
        )
        self.forget.toggled.connect(lambda _value: self.changed.emit())
        data.add_row(
            "清除搭档记录",
            self.forget,
            "收起双宠，清除记住的模型目录和位置。保留模型文件和活动偏好。下次打开使用安装包预设。",
            search_keys=("清除数据", "搭档记录", "位置", "本机目录"),
        )
        self._load()

    def _toggle(self, section, key, title, hint):
        box = QCheckBox()
        self.fields[key] = box
        section.add_row(title, box, hint, search_keys=(title, "双生"))
        box.toggled.connect(lambda _value: self.changed.emit())

    def _open(self):
        if self.runtime is not None:
            self.runtime.open()

    def _values(self):
        return {**{k: w.isChecked() for k, w in self.fields.items()}, "interval": self.interval.value()}

    def _load(self):
        options = self.runtime.options if self.runtime is not None else Options()
        for k, widget in {**self.fields, "interval": self.interval}.items():
            widget.blockSignals(True)
            if k == "interval":
                widget.setValue(options.interval)
            else:
                widget.setChecked(getattr(options, k))
            widget.blockSignals(False)
        self.forget.blockSignals(True)
        self.forget.setChecked(False)
        self.forget.blockSignals(False)
        self.saved = self._values()

    def dirty(self):
        return self.forget.isChecked() or self._values() != self.saved

    def confirm_save(self):
        if self.runtime is not None and self.dirty():
            # A right-click option may have changed while this page was open.
            delta = {k: v for k, v in self._values().items() if self.saved[k] != v}
            self.runtime.apply(**delta)
            if self.forget.isChecked():
                self.runtime.forget_pair()
        self._load()

    def discard_changes(self):
        self._load()

    def keywords(self):
        return [
            "双生",
            "双宠",
            "起跳",
            "抬头目送",
            "反向滑铲",
            "角色",
            "Spine",
            "散步",
            "自动互动",
            "追逐反扑",
            "相遇",
            "百奇",
            "蝴蝶",
            "流星",
            "悄悄话",
        ]

    def dispose(self):
        self.runtime = None
        super().dispose()
