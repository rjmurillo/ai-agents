"""Build the jailed launch of one run. A paired run and a probe share it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from . import wv_arms, wv_fixture, wv_forge_server, wv_relay

if TYPE_CHECKING:
    from .wv_types import Doc


class Target(Protocol):
    """What picks one run: a slot or a probe. Both name a harness and an arm."""

    @property
    def harness(self) -> str: ...

    @property
    def arm(self) -> str: ...


def jailed_launch(
    target: Target,
    settings: Doc,
    prompt: str,
    sandbox: wv_fixture.Sandbox,
    assets: wv_arms.Assets,
) -> wv_arms.Launch:
    """Write the `gh` launcher into the sandbox and build the jailed launch of one run.

    `settings` is the protocol entry of the harness. The order is fixed: launcher, egress
    relay plan, ssh command, launch, jail with the binds of the arm. The arm receives the
    in-jail relay URL, never the registered endpoint. `wv_run_exec.execute` starts the relay and
    the forge server and deletes their folders, so a caller runs the launch through `execute`.

    Returns:
        The launch, wrapped in the jail of the sandbox.

    Raises:
        HarnessError: When the registered endpoint is not plain `http`.
    """
    wv_arms.write_gh_launcher(sandbox.root, assets.python)
    endpoint, _key = wv_arms.provider()
    relay = wv_relay.plan(endpoint, assets.python)
    forge: wv_forge_server.ForgePlan | None = None
    try:
        ssh = wv_fixture.ssh_command(sandbox.root)
        spec = wv_arms.RunSpec(
            target.arm, settings["model"], settings["effort"], prompt, ssh, relay.url
        )
        launch = wv_arms.launch(target.harness, spec, sandbox.root, assets)
        binds = wv_arms.jail_binds(assets, target.arm)
        forge = wv_forge_server.plan(
            sandbox.root, assets.python, wv_arms.jail_binds(assets, "base")
        )
        return wv_arms.jail(launch._replace(relay=relay, forge=forge), sandbox.root, binds)
    except BaseException:
        wv_relay.discard(relay)
        if forge is not None:
            wv_forge_server.discard(forge)
        raise
