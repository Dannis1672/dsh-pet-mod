"""The single PetCore registration point. No widget imports during validation."""

from petcore.contracts.contributions import Contribution
from petcore.contracts.feature import FeatureDefinition

from .runtime import OWNER, TwinRuntime


def _session(runtime):
    from .view.session import Session

    return Session(runtime)


def create_host(_context):
    holder = {}

    def runtime_factory(context):
        runtime = TwinRuntime(context, _session)
        holder["runtime"] = runtime
        return runtime

    def settings_factory(host):
        from .settings_page import TwinsPage

        return TwinsPage(host, holder.get("runtime"))

    return FeatureDefinition(
        owner=OWNER,
        contributions=(
            Contribution(
                kind="menu",
                id="open",
                data={"label": "双生", "command": "open", "order": 87, "icon": "pet"},
            ),
            Contribution(
                kind="settings_page", id="twins", data={"title": "双生", "order": 685, "icon": "pet"}
            ),
        ),
        runtime_factory=runtime_factory,
        settings_factory=settings_factory,
    )
