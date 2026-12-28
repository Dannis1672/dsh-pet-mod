"""One session per loaded feature. Windows, timers and menus never outlive it."""

from __future__ import annotations

import random
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QMenu

from ..preferences import bounded
from .accents import Accent
from .actor import Actor
from .duet import SCENES, Scene
from .ledges import keep_on_stage, platform_pair
from .letter import Letter
from .models import load_pair
from .routine import DAILY, PLAYFUL, Routine, nearby
from .spine.biscuit import aim_offer

SOCIAL = {"mail": "传一封信", "stroll": "结伴散步", "cheer": "一起欢呼", "nap": "一起打盹"}


class Session(QObject):
    now = staticmethod(time.monotonic)

    def __init__(self, runtime):
        super().__init__()
        self.runtime = runtime
        self.pair = None
        self.windows = ()
        self.index = 0
        self.panel = None
        self.active = False
        self.closed = False
        self.scene = self.social = None
        self.last = self.popup = None
        self.note = ""
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.poll = QTimer(self)
        self.poll.setInterval(30)
        self.poll.timeout.connect(self._finish_load)
        self.work = ThreadPoolExecutor(max_workers=1, thread_name_prefix="twins-read")
        self.pending = None
        self.accents = (Accent(0), Accent(1))
        self.letter = Letter()
        self.next_auto = self.next_echo = 0.0
        self.routine = Routine(self.now())
        self.follow = self.reply_facing = None
        self.response = None
        self.refresh_clocks()

    @property
    def options(self):
        return self.runtime.options

    @property
    def busy(self):
        return self.scene is not None or self.social is not None

    def refresh_clocks(self, initial=False):
        now = self.now()
        self.next_auto = now + (8 if initial else self.options.interval)
        self.routine.reset(now, initial=initial)

    def present(self, automatic=False):
        if self.closed:
            return
        if not automatic:
            self.controls()
        if self.windows:
            if not self.active:
                self._show()
        elif self.pending is None:
            self.request(None)

    def controls(self, index=None):
        if self.closed:
            return
        if index is not None:
            self.index = index
        if self.panel is None:
            from .panel import Panel

            self.panel = Panel(self)
        self.refresh()
        self.panel.show()
        self.panel.raise_()
        self.panel.activateWindow()

    def refresh(self, note=None):
        if note is not None:
            self.note = note
        if self.panel is not None:
            self.panel.sync()

    def request(self, folder):
        if self.closed or self.pending is not None:
            return
        # Immediate reopening must not race a pending request to forget the previous pair.
        storage = None if self.runtime.skip_record else self.runtime.ports.storage
        self.pending = self.work.submit(load_pair, folder, storage)
        self.refresh("正在读取两份模型…")
        self.poll.start()

    def _finish_load(self):
        if self.closed or self.pending is None or not self.pending.done():
            return
        self.poll.stop()
        future, self.pending = self.pending, None
        staged = []
        try:
            pair = future.result()
            for i, role in enumerate(pair.actors):
                staged.append(Actor(self, i, role))
            self._place(staged, pair.positions)
        except Exception as exc:  # noqa: BLE001 - contain parser failures at the GUI boundary
            for window in staged:
                window.deleteLater()
            self.runtime.context.log("模型读取失败 " + type(exc).__name__, level="warning")
            reason = str(exc) if isinstance(exc, ValueError) else "请检查文件、格式和目录访问权限"
            self.controls()
            self.refresh("无法切换。" + reason[:95])
            return
        self._reset_activity()
        self._close_menu()
        previous = self.windows
        self.windows = tuple(staged)
        self.pair = pair
        self.index = 0
        for window in previous:
            window.hide()
            window.deleteLater()
        self._show()
        if not pair.warning:
            self.save()
        if pair.warning:
            self.controls()
        self.refresh(pair.warning)

    def _screen(self):
        rect = self.runtime.host_rect()
        screen = QGuiApplication.screenAt(QRect(*rect).center()) if rect else None
        return screen or QGuiApplication.primaryScreen()

    def _place(self, windows, positions=()):
        screens = QGuiApplication.screens()
        preferred = self._screen()
        rect = preferred.availableGeometry()
        unit = 294 if any(w.role.small for w in windows) else 238
        spacing = min(round(unit * sum(w.scale for w in windows) / 2), round(rect.width() * 0.45))
        margin = round(144 * max(w.scale for w in windows)) + 6
        left = rect.right() - margin - spacing
        origin = self.runtime.host_rect()
        if origin and not self.options.replace_pet:
            target = QRect(*origin)
            if target.intersects(QRect(left - margin, rect.bottom() - 280, 2 * margin + spacing, 281)):
                left = rect.left() + margin
        for i, w in enumerate(windows):
            current = rect
            foot = QPoint(left + spacing * i, rect.bottom() - max(12, round(8 * w.scale)))
            if len(positions) == 2 and isinstance(positions[i], dict):
                pos = positions[i]
                screen = next((s for s in screens if s.name() == pos.get("screen")), None)
                if screen and pos.get("name") == w.role.name:
                    current = screen.availableGeometry()
                    foot = QPoint(
                        current.left()
                        + round(bounded(pos.get("x"), 0.0, 1.0, 0.4 + 0.2 * i) * current.width()),
                        current.top() + round(bounded(pos.get("y"), 0.0, 1.0, 0.97) * current.height()),
                    )
                    w.direction = "right" if pos.get("right") else "left"
            w.gravity.stop()
            if self.options.gravity and len(positions) != 2:
                foot.setY(current.bottom() + 1)
            w.plant(foot, current)
            w.play("idle", self.now())

    def _show(self):
        self.active = True
        self._reset_activity()
        self.refresh_clocks(True)
        for w in self.windows:
            w.pressed, w.dragging = None, False
            w.play("idle", self.now())
            w.show()
            w.gravity.check()
        for overlay in (*self.accents, self.letter):
            overlay.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.options.on_top)
        self.runtime.sync_host(True)
        self.timer.start(33)
        self.refresh("")

    def save(self):
        if not self.pair or self.pair.warning or not self.windows:
            return
        positions = []
        for w in self.windows:
            screen = w.screen_at_foot()
            area = screen.availableGeometry()
            positions.append(
                {
                    "name": w.role.name,
                    "screen": screen.name(),
                    "x": (w.foot.x() - area.left()) / max(1, area.width()),
                    "y": (w.foot.y() - area.top()) / max(1, area.height()),
                    "right": w.direction == "right",
                }
            )
        self.runtime.store_positions(self.pair.source, positions)

    def _reset_activity(self):
        if self.scene and self.last == "pocky":
            aim_offer(self.windows[1].role.model)
        self.scene = self.social = self.response = None
        self.follow = self.reply_facing = None
        for accent in self.accents:
            accent.hide()
        self.letter.hide()
        self.timer.setInterval(33)

    def interrupt(self, index=None, *, keep_rest=False):
        together = self.busy
        if together:
            self.routine.record(self.now(), self.last)
        self._reset_activity()
        if together or index is None:
            self.refresh_clocks()
        else:
            self.routine.postpone(index, self.now(), 4.0)
            self.next_auto = max(self.next_auto, self.now() + 5)
        for w in self.windows:
            if keep_rest and index == w.index and w.rest_pose is not None:
                continue
            if not w.dragging and not w.gravity.busy and (together or index is None or w.index == index):
                w.play("idle", self.now())
                if together:
                    w.gravity.check()
        self.refresh("")

    def arrange(self):
        if not self.active:
            return
        self.interrupt()
        for i, w in enumerate(self.windows):
            w.direction = "right" if i == 0 else "left"
        self._place(self.windows)
        self.refresh_clocks(True)
        self.save()

    def apply(self, previous):
        if not self.windows or self.closed:
            return
        if previous != self.options:
            self.interrupt()
            for w in self.windows:
                foot = w.foot
                area = w.screen_at_foot().availableGeometry()
                w.gravity.stop()
                w.apply()
                w.plant(foot, area)
                w.play("idle", self.now())
                if self.active:
                    w.show()
                    w.gravity.check()
            for overlay in (*self.accents, self.letter):
                overlay.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.options.on_top)
            self.runtime.sync_host(self.active)
            self.save()
            self.refresh()

    def change_one(self, key, index, value):
        values = list(getattr(self.options, key))
        values[index] = value
        self.runtime.apply(**{key: values})

    def same_screen(self):
        return self.active and self.windows[0].screen_at_foot() == self.windows[1].screen_at_foot()

    def begin(self, kind, index=None, *, automatic=False):
        if not self.active or any(w.pressed is not None or w.gravity.busy for w in self.windows):
            return False
        selected = self.index
        if index is not None:
            self.index = index
        try:
            if not self.same_screen():
                raise ValueError("请先点「两只并排」，让搭档回到同一屏幕")
            if kind in (*SCENES, "stroll") and any(w.locked for w in self.windows):
                raise ValueError("请先在两只的右键菜单取消「固定位置」")
            area = self.windows[0].screen_at_foot().availableGeometry()
            scene = None
            if kind in SCENES:
                if kind == "watch" and not all(w.role.model.groups["sit"] for w in self.windows):
                    raise ValueError("这对角色缺少坐姿")
                scene = Scene(
                    kind,
                    area,
                    [w.foot for w in self.windows],
                    [w.scale for w in self.windows],
                    self.index,
                    spacing=294 if self.windows[0].role.small else 222,
                    placed=True,
                    platforms=platform_pair(self.windows),
                    facings=tuple(w.direction for w in self.windows)
                    if all(w.role.model.renderer.can_turn for w in self.windows)
                    else (),
                )
            elif kind not in SOCIAL:
                raise ValueError("未知互动")
            self.interrupt()
            self.area = area
            self.rate = min(w.speed for w in self.windows)
            self.started = self.now()
            if scene:
                self.scene = scene
                if kind == "pocky":
                    aim_offer(self.windows[1].role.model, scene.scales)
            else:
                self._social(kind)
            self.timer.setInterval(16)
            self.last = kind
            if automatic:
                self.index = selected
            self.refresh("")
            self.tick()
            return True
        except ValueError as exc:
            if automatic:
                self.index = selected
            if not automatic:
                self.controls()
                self.refresh(str(exc))
            return False

    def _social(self, kind):
        a, b = self.windows[self.index], self.windows[1 - self.index]
        facing = 1 if a.foot.x() < b.foot.x() else -1
        if kind == "stroll":
            length = round(min(w.role.model.stride * w.scale for w in self.windows))
            dx = next(
                (
                    d
                    for d in (length, -length)
                    if all(
                        self.area.contains(w.body().translated(d, 0)) and w.gravity.allows_step(d)
                        for w in self.windows
                    )
                ),
                0,
            )
            if not dx or not all(w.role.model.groups["move"] for w in self.windows):
                raise ValueError("请先让两只并排，给散步留出空间")
            front, follower = sorted(self.windows, key=lambda w: -w.foot.x() if dx > 0 else w.foot.x())
            front.play("walk", self.started, dx)
            from .ground import GroundMove

            common = GroundMove.plan(abs(dx), min(w.scale for w in self.windows), False)
            front.motion.walk = common
            delay = min(0.76, common.duration * 0.48)
            # The delay is measured between actual foot starts, including
            # the time each participant needs to face along the path.
            launch = front.motion.turn.end + delay
            follower_turn = follower.turn_to("right" if dx > 0 else "left").end
            self.follow = self.started + (launch - follower_turn) / self.rate, follower, dx, common
            self.social_duration = common.duration + launch
        else:
            if kind == "nap" and not all(
                w.role.model.groups["sleep"] or w.role.model.groups["sit"] for w in self.windows
            ):
                raise ValueError("这对角色缺少卧姿和坐姿")
            face = "right" if facing > 0 else "left"
            self.reply_facing = "left" if facing > 0 else "right"
            action, response, delay = {
                "mail": ("wave", "echo", 1.02),
                "cheer": ("cheer", "cheer", 0.85),
                "nap": ("sleep", "sleep", 1.37),
            }[kind]
            a.play(action, self.started, facing=face)
            self.social_lead = a.motion.turn.end
            delay += self.social_lead
            reply_at = delay - b.turn_to(self.reply_facing).end
            self.response = (self.started + reply_at / self.rate, b, response)
            self.social_duration = max(
                self.social_lead + a.role.duration(action), delay + b.role.duration(response)
            )
            self.mail_path = (
                a.body().center() + QPoint(facing * a.body().width() // 4, 0),
                b.body().center() - QPoint(facing * b.body().width() // 4, 0),
            )
        self.social = kind

    def play_scene(self, elapsed):
        elapsed = min(self.scene.duration, elapsed)
        poses, beat, phase = self.scene.sample(elapsed)
        self.scene.stack(self.windows, beat)
        for actor, pose in zip(self.windows, poses):
            actor.pose(pose, beat.duration)
            if not self.area.contains(actor.body()):
                actor.plant(actor.foot, self.area)
        for cue in self.accents:
            cue.cue(beat, phase, poses, self.scene.scales, self.area, [w.role.model for w in self.windows])
        if elapsed >= self.scene.duration:
            self.interrupt()
            self.save()

    def click(self, index):
        self.interrupt(index)
        self.index = index
        now = self.now()
        self.windows[index].play("click", now)
        other = self.windows[1 - index]
        if (
            self.same_screen()
            and self.options.automatic
            and now >= self.next_echo
            and not self.runtime.quiet()
            and other.action == "idle"
            and nearby(self.windows[index].body(), other.body())
        ):
            self.reply_facing = "left" if other.foot.x() >= self.windows[index].foot.x() else "right"
            lead = other.turn_to(self.reply_facing).end / other.speed
            self.response = now + max(0.12, 0.62 - lead), other, "echo"
            self.next_echo = now + 5
        self.refresh()

    def _walk(self, i, run=False):
        w, other = self.windows[i], self.windows[1 - i]
        if w.gravity.busy or w.locked or not w.role.model.groups["move"]:
            return False
        key = "run" if run else "walk"
        stride = w.role.model.distances.get(w.role.actions[key], w.role.model.stride)
        step = round(stride * w.scale)
        area = w.screen_at_foot().availableGeometry()
        for d in random.sample((-step, step), 2):
            path = w.body().united(w.body().translated(d, 0)).adjusted(-8, 0, 8, 0)
            if area.adjusted(0, 0, 0, 8).contains(path) and not path.intersects(other.body()):
                w.play(key, self.now(), d)
                return True
        return False

    def _wander(self, i, now, close):
        w, other = self.windows[i], self.windows[1 - i]
        if w.gravity.busy or not self.options.roam or w.action != "idle" or w.pressed is not None:
            return
        gentle = ["look", "listen", "stretch", "yawn", "sky"]
        if w.role.role == "partner" and w.role.dedicated:
            gentle.append("taste")
        gentle += [key for key in ("sit", "sleep") if w.role.model.groups[key]]
        key = self.routine.propose(
            i,
            now,
            can_walk=not w.locked and bool(w.role.model.groups["move"]),
            together=close,
            lively=w.role.role == "instigator",
            choices=gentle,
        )
        if key is None:
            return
        if key == "walk":
            obstacle = other.body() if self.same_screen() else None
            if obstacle is not None and other.motion and other.motion.walk:
                distance = other.motion.origin.x() + other.motion.delta - other.foot.x()
                obstacle = obstacle.united(obstacle.translated(distance, 0))
            model = w.role.model
            stride = model.distances.get(w.role.actions["walk"], model.stride)
            dx = self.routine.destination(
                i,
                now,
                w.body(),
                w.screen_at_foot().availableGeometry(),
                obstacle,
                stride * w.scale,
                precise=w.role.actions["walk"] in model.distances,
                envelopes=(w.envelope(), other.envelope() if obstacle is not None else None),
            )
            if dx:
                w.play("walk", now, dx)
                w.motion.tempo = 1.06 if w.role.role == "instigator" else 0.94
                return
            key = random.choice(gentle)
        w.play(key, now)

    def _auto(self, now):
        if (
            self.pending
            or self.response
            or QApplication.activePopupWidget() is not None
            or self.runtime.quiet()
        ):
            return
        free = self.same_screen() and all(w.pressed is None and not w.gravity.busy for w in self.windows)
        close = free and self.routine.contact(now, *(w.body() for w in self.windows))
        stationary = not self.options.roam or all(
            w.locked or not w.role.model.groups["move"] for w in self.windows
        )
        if self.options.automatic and close and now >= self.next_auto:
            idle = all(w.action == "idle" for w in self.windows)
            if idle and self.routine.due(now, self.next_auto, stationary=stationary):
                quiet = ["mail", "cheer"]
                if all(w.role.model.groups["sleep"] or w.role.model.groups["sit"] for w in self.windows):
                    quiet.append("nap")
                lively = []
                if not any(w.locked for w in self.windows):
                    quiet.extend(DAILY)
                    if all(w.role.model.groups["sit"] for w in self.windows):
                        quiet.append("watch")
                    if all(w.role.model.groups["move"] for w in self.windows):
                        quiet.append("stroll")
                        if self.options.active_games:
                            lively = PLAYFUL
                kind = self.routine.choose(now, quiet, lively)
                if not self.begin(kind, self.routine.initiator(kind), automatic=True):
                    self.begin("mail", automatic=True)
                return
            if not self.routine.spent:
                return
        for i in (0, 1):
            self._wander(i, now, close)

    def tick(self):
        if not self.active or self.closed:
            return
        try:
            now = self.now()
            if self.busy:
                if (
                    not self.same_screen()
                    or self.windows[0].screen_at_foot().availableGeometry() != self.area
                ):
                    self.interrupt()
                    return
                elapsed = (now - self.started) * self.rate
                if not keep_on_stage(self.windows, self.scene, elapsed, self.windows[0].screen_at_foot()):
                    self.interrupt()
                    return
                if self.scene:
                    self.play_scene(elapsed)
                    return
                if self.social == "mail":
                    phase = (elapsed - self.social_lead - 0.19) / 0.83
                    if 0 < phase < 1:
                        self.letter.fly(*self.mail_path, self.area, phase)
                    else:
                        self.letter.hide()
            if self.follow and now >= self.follow[0]:
                when, actor, dx, path = self.follow
                self.follow = None
                actor.play("walk", when, dx)
                actor.motion.walk = path
            if self.response and now >= self.response[0]:
                when, actor, name = self.response
                self.response = None
                actor.play(name, when, facing=self.reply_facing)
                self.reply_facing = None
            for w in self.windows:
                if w.gravity.busy:
                    continue
                if not w.dragging or w.action == "drag":
                    at = now
                    if self.social:
                        at = w.motion.started + (now - w.motion.started) * self.rate / w.speed
                    w.update_solo(at)
            if self.social and elapsed >= self.social_duration:
                self.interrupt()
                self.save()
            elif not self.busy:
                self._auto(now)
        except Exception as exc:  # noqa: BLE001 - never escape a Qt timer callback
            self.runtime.context.log("互动已停止 " + type(exc).__name__, level="warning")
            self.hide()
            self.controls()
            self.refresh("动画播放失败。请重新选择角色，或切换到内置搭档。")

    def hide(self):
        self.active = False
        self.timer.stop()
        self.poll.stop()
        if self.pending:
            self.pending.cancel()
            self.pending = None
        self._reset_activity()
        self._close_menu()
        self.save()
        for w in self.windows:
            w.gravity.stop()
            w.hide()
        if self.panel is not None:
            self.panel.hide()
        self.runtime.sync_host(False)

    def shutdown(self):
        if self.closed:
            return
        self.closed = True
        self.hide()
        self.work.shutdown(wait=False, cancel_futures=True)
        for widget in (*self.windows, self.letter, *self.accents, self.panel):
            if widget is not None:
                widget.close()
                widget.deleteLater()
        self.windows = ()
        self.pair = self.panel = None
        self.deleteLater()

    def _close_menu(self):
        if self.popup is not None:
            menu, self.popup = self.popup, None
            menu.close()
            menu.deleteLater()

    def menu(self, index, point):
        from .menus import populate

        self.interrupt(index)
        self._close_menu()
        self.index = index
        self.popup = QMenu(self.windows[index])
        populate(self.popup, self, index)
        self.popup.popup(point)
