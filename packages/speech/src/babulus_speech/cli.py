"""Babulus command-line interface."""

from __future__ import annotations

import typer

from babulus_speech.commands import config_cmd, worker_cmd
from babulus_speech.commands import cost as cost_cmd
from babulus_speech.commands import deploy as deploy_cmd
from babulus_speech.commands import job as job_cmd
from babulus_speech.commands import killswitch as killswitch_cmd
from babulus_speech.commands import login as login_cmd
from babulus_speech.commands import player as player_cmd
from babulus_speech.commands import site as site_cmd
from babulus_speech.commands import video as video_cmd
from babulus_speech.commands import voice as voice_cmd
from babulus_speech.commands.login import logout_cmd, whoami_cmd

app = typer.Typer(
    name="babulus",
    help="Babulus: speech, narration and video from the command line.",
    no_args_is_help=True,
)

app.command(
    name="login",
    help="Sign in to a Babulus Studio with Google; the session is kept in your machine's secure store.",
)(login_cmd.login)
app.command(
    name="logout",
    help="Revoke the session where reachable and remove it from the secure store.",
)(logout_cmd)
app.command(name="whoami", help="Show who this machine is signed in as.")(whoami_cmd)
app.add_typer(config_cmd.app, name="config")
app.add_typer(deploy_cmd.app, name="deploy")
app.add_typer(site_cmd.app, name="site")
app.add_typer(job_cmd.app, name="job")
app.add_typer(cost_cmd.app, name="cost")
app.add_typer(video_cmd.app, name="video")
app.add_typer(voice_cmd.app, name="voice")
app.add_typer(player_cmd.app, name="player")
worker_cmd.register(app)
app.add_typer(killswitch_cmd.app, name="killswitch")


@app.callback()
def main() -> None:
    """Auritus CLI entrypoint."""


if __name__ == "__main__":
    app()
