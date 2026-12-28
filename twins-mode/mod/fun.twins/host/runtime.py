"""PetCore command/lifetime adapter. Every GUI object belongs to a lazily created session."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .preferences import KEY, OWNER, Options, clear_local, write_local


class TwinRuntime:
    def __init__(self, context, session_factory):
        self.context = context
        self.ports = context.ports
        self.session_factory = session_factory
        self.commands = {"open": self.open}
        self.options = Options()
        self.session = None
        self.slot = None
        self.hidden_slot = None
        self.stopped = False
        self._writer = None
        self._startup = None
        self.skip_record = False

    def start(self):
        if self.ports.config is not None:
            self.options = Options.read(self.ports.config.get(KEY, {}))
        if self.options.launch and self.ports.scheduler is not None:
            self._startup = self.ports.scheduler.call_later(950, self._launch)

    def _launch(self):
        self._startup = None
        if not self.stopped and self.options.launch and self.session is None:
            self.open(automatic=True)

    def open(self, slot=None, *, automatic=False):
        if self.stopped:
            return False
        if self.session is None:
            self.session = self.session_factory(self)
        if self.hidden_slot is None:
            self.slot = slot
        self.session.present(automatic)
        return True

    def pet(self, slot):
        registry = self.ports.pets
        if registry is None:
            return None
        if slot is None:
            return registry.active() or registry.primary()
        return next((pet for pet in registry.pets() if pet.slot == slot), None)

    def host_rect(self):
        pet = self.pet(self.slot)
        return pet.body_rect() if pet is not None else None

    def sync_host(self, active):
        """Only restore a pet that this session actually hid."""
        show_twins_only = active and self.options.replace_pet and not self.stopped
        if self.hidden_slot is not None:
            if not show_twins_only:
                target = self.pet(self.hidden_slot)
                self.hidden_slot = None
                if target is not None:
                    target.show()
            return
        presentation = self.ports.presentation
        if show_twins_only and presentation is not None:
            pet = self.pet(self.slot)
            if pet is not None:
                view = presentation.for_slot(pet.slot)
                if view is not None and view.visible():
                    self.hidden_slot = pet.slot
                    pet.hide()

    def on_pet_removed(self, window):
        if self.hidden_slot == getattr(window, "slot", None):
            self.hidden_slot = None

    def quiet(self):
        return self.ports.quiet is not None and self.ports.quiet.quiet_active()

    def _write(self, fn, *args):
        if self._writer is None:
            self._writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="twins-save")

        def save():
            try:
                fn(*args)
            except Exception as exc:  # noqa: BLE001 - a host port must not tear down the writer
                self.context.log("双生无法保存本机偏好 " + type(exc).__name__, level="warning")

        self._writer.submit(save)

    def forget_pair(self):
        if self.stopped or self.ports.storage is None:
            return
        if self._startup and self.ports.scheduler is not None:
            self.ports.scheduler.cancel(self._startup)
            self._startup = None
        # Shutdown can queue one final position update. Queue the clear on
        # the same writer afterwards so an older update cannot restore it.
        if self.session is not None:
            self.session.shutdown()
            self.session = None
        self.slot = None
        self.skip_record = True
        self._write(clear_local, self.ports.storage)

    def store_positions(self, source, positions):
        if self.ports.storage is not None and source:
            self.skip_record = False
            self._write(write_local, self.ports.storage, source, positions)

    def apply(self, **changes):
        if self.stopped:
            return
        previous = self.options
        self.options = Options.read({**previous.dump(), **changes})
        if previous == self.options:
            return
        if self.ports.config is not None:
            self._write(self.ports.config.set, KEY, self.options.dump())
        if self.session is not None:
            self.session.apply(previous)

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        try:
            if self.ports.scheduler is not None:
                self.ports.scheduler.cancel_owner(OWNER)
            if self.session is not None:
                self.session.shutdown()
        finally:
            self.session = None
            try:
                self.sync_host(False)
            finally:
                if self._writer is not None:
                    self._writer.shutdown(wait=True)
                    self._writer = None

    close = stop
