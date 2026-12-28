"""Commands on the two guest windows. The initiating actor stays explicit."""

from .duet import SCENES
from .session import SOCIAL


def _checked(menu, title, checked, fn):
    item = menu.addAction(title)
    item.setCheckable(True)
    item.setChecked(checked)
    item.triggered.connect(fn)
    return item


def populate(menu, session, index):
    w = session.windows[index]
    menu.addAction("双生", lambda: session.controls(index))
    actions = menu.addMenu("双宠互动")
    for kind, label in {**SCENES, **SOCIAL}.items():
        actions.addAction(label, lambda _check=False, kind=kind: session.begin(kind, index))
    actions.addSeparator()
    actions.addAction("停止本次互动", lambda: session.interrupt())
    _checked(
        actions, "自动互动", session.options.automatic, lambda value: session.runtime.apply(automatic=value)
    )
    menu.addAction("两只并排", session.arrange)
    menu.addSeparator()
    for key, label, options in (
        ("sizes", "大小", (0.4, 0.5, 0.6, 0.72, 0.8, 1.0, 1.15, 1.25, 1.4, 1.6)),
        ("speeds", "播放速率", tuple(i / 10 for i in range(6, 21))),
    ):
        sub = menu.addMenu(label)
        for value in options:
            text = f"{value:.0%}" if key == "sizes" else f"{value:.1f}×"
            _checked(
                sub,
                text,
                getattr(session.options, key)[index] == value,
                lambda _check, k=key, v=value: session.change_one(k, index, v),
            )
    _checked(
        menu, "重力与窗口停靠", session.options.gravity, lambda value: session.runtime.apply(gravity=value)
    )
    _checked(menu, "固定位置", w.locked, lambda value: session.change_one("locks", index, value))

    def solo(name):
        session.interrupt(index, keep_rest=name in ("sit", "sleep"))
        if name in ("walk", "run"):
            if not session._walk(index, run=name == "run"):
                session.controls(index)
                session.refresh("请先取消固定位置，并给这只角色留出活动空间。")
        else:
            w.play(name, session.now())

    sub = menu.addMenu("单只动作")
    for action, title in (
        ("walk", "散步"),
        ("run", "跑步"),
        ("click", "回应"),
        ("wave", "招手"),
        ("stretch", "伸懒腰"),
        ("sit", "坐下"),
        ("sleep", "打盹"),
    ):
        sub.addAction(title, lambda _check=False, key=action: solo(key))
    if w.role.dedicated and w.role.role == "partner":
        sub.addAction("吃百奇", lambda: solo("taste"))
    menu.addSeparator()
    menu.addAction("收起双宠", session.hide)
