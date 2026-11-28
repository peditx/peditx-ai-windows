"""Command-line entry point: web UI by default, terminal chat with ``--cli``."""
from __future__ import annotations

import argparse
import sys

from .cli import CliApp
from .services import Services
from .web.server import run_web_server

_MODE_ALIASES = {"restricted": "observe", "limited": "observe", "unrestricted": "full"}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PeDitX-AI OS assistant with web UI and CLI")
    parser.add_argument("--cli", action="store_true", help="Start an interactive AI session in this terminal")
    parser.add_argument("--models", action="store_true", help="Discover and list models from the configured API")
    parser.add_argument("--choose-model", action="store_true", help="Discover models and select one interactively")
    parser.add_argument("--configure", action="store_true", help="Configure API endpoint, model, and key interactively")
    parser.add_argument(
        "--mode",
        choices=["observe", "restricted", "limited", "plan", "ask", "full", "unrestricted"],
        help="Set the saved access mode",
    )
    parser.add_argument("prompt", nargs="*", help="Optional one-shot prompt used with --cli")
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    services = Services.create()
    services.workspace.initialize()
    cli = CliApp(services)

    if args.configure:
        try:
            cli.configure()
        except (OSError, ValueError) as exc:
            print("Configuration failed: " + str(exc), file=sys.stderr)
            raise SystemExit(2)
        if not (args.cli or args.models or args.choose_model):
            return

    if args.mode:
        mode = _MODE_ALIASES.get(args.mode, args.mode)
        if not cli.set_mode(mode) or not (args.cli or args.models):
            return

    if args.models:
        try:
            cli.list_models()
        except Exception as exc:
            print("Model discovery failed: " + str(exc), file=sys.stderr)
            raise SystemExit(1)
        if not args.cli:
            return

    if args.choose_model:
        try:
            cli.choose_model()
        except Exception as exc:
            print("Model selection failed: " + str(exc), file=sys.stderr)
            raise SystemExit(1)
        if not args.cli:
            return

    if args.cli:
        raise SystemExit(cli.run(" ".join(args.prompt) if args.prompt else None))
    run_web_server(services)
