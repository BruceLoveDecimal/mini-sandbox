import argparse
import json
from pathlib import Path

from core.models import SandboxConfig
from core.sandbox import Sandbox


def build_sandbox(args: argparse.Namespace) -> Sandbox:
    base_dir = Path(__file__).resolve().parents[1]
    workspace_root = base_dir / "workspace"
    config = SandboxConfig(
        workspace_root=workspace_root,
        runtime_backend=args.runtime,
        docker_image=args.docker_image,
        android_device_serial=getattr(args, "android_serial", "") or "",
    )
    return Sandbox(config)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="mini-sandbox CLI")
    parser.add_argument(
        "--runtime",
        choices=["local", "docker", "gvisor", "firecracker", "android"],
        default="local",
    )
    parser.add_argument("--docker-image", default="python:3.11-slim")
    parser.add_argument(
        "--android-serial",
        default="",
        help="ADB device serial (e.g. emulator-5554). Leave empty to use the default/only device.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    fs_parser = subparsers.add_parser("fs", help="filesystem operations")
    fs_subparsers = fs_parser.add_subparsers(dest="fs_command", required=True)

    fs_list = fs_subparsers.add_parser("list", help="list directory contents")
    fs_list.add_argument("path", nargs="?", default=".")

    fs_read = fs_subparsers.add_parser("read", help="read a file")
    fs_read.add_argument("path")

    fs_write = fs_subparsers.add_parser("write", help="write a file")
    fs_write.add_argument("path")
    fs_write.add_argument("content")

    run_parser = subparsers.add_parser("run", help="run a command")
    run_parser.add_argument("--cwd", default=".")
    run_parser.add_argument("--timeout", type=int, default=30)
    run_parser.add_argument("--network-disabled", action="store_true")
    run_parser.add_argument("cmd", nargs=argparse.REMAINDER)

    task_parser = subparsers.add_parser("task-status", help="show task metadata")
    task_parser.add_argument("task_id")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    sandbox = build_sandbox(args)

    if args.command == "fs":
        if args.fs_command == "list":
            result = sandbox.list_dir(args.path)
        elif args.fs_command == "read":
            result = sandbox.read_file(args.path)
        elif args.fs_command == "write":
            result = sandbox.write_file(args.path, args.content)
        else:
            parser.error("unknown fs command")
            return
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.command == "run":
        command = args.cmd
        if command and command[0] == "--":
            command = command[1:]
        if not command:
            parser.error("run requires a command after --")
            return
        result = sandbox.run_command(
            command=command,
            cwd=args.cwd,
            timeout_seconds=args.timeout,
            network_disabled=args.network_disabled,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.command == "task-status":
        result = sandbox.get_task_status(args.task_id)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return


if __name__ == "__main__":
    main()
