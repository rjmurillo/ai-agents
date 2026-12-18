"""Build the jailed launch of one run. A paired run and a probe share it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from . import wv_arms, wv_fixture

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

    `settings` is the protocol entry of the harness. The order is fixed: launcher,
    ssh command, launch, jail with the binds of the arm.

    Returns:
        The launch, wrapped in the jail of the sandbox.
    """
    wv_arms.write_gh_launcher(sandbox.root, assets.python)
    ssh = wv_fixture.ssh_command(sandbox.root)
    spec = wv_arms.RunSpec(target.arm, settings["model"], settings["effort"], prompt, ssh)
    launch = wv_arms.launch(target.harness, spec, sandbox.root, assets)
    return wv_arms.jail(launch, sandbox.root, wv_arms.jail_binds(assets, target.arm))
