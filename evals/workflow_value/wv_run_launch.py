"""Build the jailed launch of one run. A paired run and a probe share it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from . import wv_arms, wv_fixture, wv_forge_server, wv_relay

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from .wv_types import Doc


class Target(Protocol):
    """What picks one run: a slot or a probe. Both name a harness and an arm."""

    @property
    def harness(self) -> str: ...

    @property
    def arm(self) -> str: ...


def jail_with_egress(
    endpoint: str,
    sandbox: wv_fixture.Sandbox,
    assets: wv_arms.Assets,
    build: Callable[[str], tuple[wv_arms.Launch, list[Path]]],
) -> wv_arms.Launch:
    """Write the `gh` launcher, plan the relay and the forge server, and jail the launch.

    This is the one path from a sandbox to a jailed launch. A paired run and the isolation
    probe both take it, so the probe tests what a scored run gets. `build` receives the
    in-jail relay URL and returns the bare launch and the read-only binds of its jail. The
    order is fixed: launcher, relay plan, `build`, forge plan, jail. `wv_run_exec.execute`
    starts the relay and the forge server and deletes their folders, so a caller runs the
    result through `execute`. When the endpoint is not plain `http`, the relay plan raises
    `HarnessError` and the error passes up.

    Returns:
        The launch, wrapped in the jail of the sandbox.
    """
    wv_arms.write_gh_launcher(sandbox.root, assets.python)
    relay = wv_relay.plan(endpoint, assets.python)
    forge: wv_forge_server.ForgePlan | None = None
    try:
        launch, binds = build(relay.url)
        forge = wv_forge_server.plan(
            sandbox.root, assets.python, wv_arms.jail_binds(assets, "base")
        )
        return wv_arms.jail(launch._replace(relay=relay, forge=forge), sandbox.root, binds)
    except BaseException:
        wv_relay.discard(relay)
        if forge is not None:
            wv_forge_server.discard(forge)
        raise


def jailed_launch(
    target: Target,
    settings: Doc,
    prompt: str,
    sandbox: wv_fixture.Sandbox,
    assets: wv_arms.Assets,
) -> wv_arms.Launch:
    """Build the jailed launch of one run (see `jail_with_egress`).

    `settings` is the protocol entry of the harness. The arm receives the in-jail relay URL,
    never the registered endpoint. When the registered endpoint is not plain `http`,
    `HarnessError` passes up from `jail_with_egress`.

    Returns:
        The launch, wrapped in the jail of the sandbox.
    """
    endpoint, _key = wv_arms.provider()

    def build(relay_url: str) -> tuple[wv_arms.Launch, list[Path]]:
        ssh = wv_fixture.ssh_command(sandbox.root)
        spec = wv_arms.RunSpec(
            target.arm, settings["model"], settings["effort"], prompt, ssh, relay_url
        )
        launch = wv_arms.launch(target.harness, spec, sandbox.root, assets)
        return launch, wv_arms.jail_binds(assets, target.arm)

    return jail_with_egress(endpoint, sandbox, assets, build)
