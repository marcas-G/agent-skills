#!/usr/bin/env python3
"""OptLoop command-line entrypoint."""
from __future__ import annotations

import argparse
import sys

from supervisor_support import SupervisorBusy
from optloop_adapters import PLATFORMS

from optloop_config import (
    OptLoopError,
    find_repo_root,
)
from optloop_observation import (
    cmd_status,
    cmd_doctor,
    cmd_logs,
)
from optloop_supervisor import (
    cmd_init,
    cmd_start,
    cmd_goal,
    cmd_agent,
    cmd_resume,
    cmd_stop,
    cmd_launch,
    cmd_reset,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="optloop")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    sub.add_parser("start")
    sub.add_parser("launch")
    agent = sub.add_parser("agent", help="Show or select agent runtime while stopped")
    agent.add_argument("name", nargs="?", choices=tuple(PLATFORMS))
    goal = sub.add_parser("goal", help="Show or set the research objective while stopped")
    goal.add_argument("objective", nargs="?", help="User-defined objective and constraints")
    sub.add_parser("resume", help="Clear durable research pause while stopped")
    sub.add_parser("stop")
    status = sub.add_parser("status")
    status.add_argument("--json", action="store_true", help="print status as json")
    sub.add_parser("doctor")
    logs = sub.add_parser("logs")
    logs.add_argument("mode", nargs="?", default="latest", choices=["latest", "tail"])
    sub.add_parser("reset")
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        repo = find_repo_root()
        if args.cmd == "init":
            cmd_init(repo)
        elif args.cmd == "start":
            cmd_start(repo)
        elif args.cmd == "launch":
            cmd_launch(repo)
        elif args.cmd == "agent":
            cmd_agent(repo, args.name)
        elif args.cmd == "goal":
            cmd_goal(repo, args.objective)
        elif args.cmd == "resume":
            cmd_resume(repo)
        elif args.cmd == "stop":
            cmd_stop(repo)
        elif args.cmd == "status":
            cmd_status(repo, as_json=bool(getattr(args, "json", False)))
        elif args.cmd == "doctor":
            cmd_doctor(repo)
        elif args.cmd == "logs":
            cmd_logs(repo, args.mode)
        elif args.cmd == "reset":
            cmd_reset(repo)
        else:
            parser.error(f"Unknown command: {args.cmd}")
        return 0
    except (OptLoopError, SupervisorBusy) as exc:
        print(f"optloop error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"optloop fatal: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
