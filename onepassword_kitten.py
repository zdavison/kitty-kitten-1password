#!/usr/bin/env python3

import os
import shutil
import socket
import subprocess
import json
from typing import Optional, List, Dict
import logging

log = logging.getLogger(__name__)

try:
    from kitty.boss import Boss
    RUNNING_AS_KITTEN = True
except ImportError:
    Boss = None
    RUNNING_AS_KITTEN = False

FZF_BINARY_PATH = "/opt/homebrew/bin/fzf"

OP_SEARCH_PATHS = [
    "/opt/homebrew/bin",
    "/usr/local/bin",
    "/usr/bin",
    "/home/linuxbrew/.linuxbrew/bin",
    os.path.expanduser("~/.local/bin"),
]
OP_SOCK = os.path.expanduser("~/.cache/op_helper.sock")

def run_op_via_helper(args, timeout=60):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect(OP_SOCK)
        s.sendall(json.dumps({"args": args}).encode())
        s.shutdown(socket.SHUT_WR)  # tells the helper the request is complete
        chunks = []
        while True:
            data = s.recv(65536)
            if not data:
                break
            chunks.append(data)
    return json.loads(b"".join(chunks).decode())

def get_1password_items(vault: Optional[str] = None) -> List[Dict]:
    try:
        args = ["item", "list", "--format=json"]
        if vault:
            args.extend(["--vault", vault])
        resp = run_op_via_helper(args)
    except (OSError, socket.timeout) as e:
        log.error("could not reach op helper: %s", e)
        return []

    if resp["rc"] != 0:
        log.error("op item list failed (%d): %s", resp["rc"], resp["stderr"].strip())
        return []

    try:
        return json.loads(resp["stdout"])
    except json.JSONDecodeError as e:
        log.error("could not parse op output: %s", e)
        return []   

def get_password_from_1password(item_id: str) -> Optional[str]:
    try:
        cmd = ["item", "get", item_id, "--fields=password", "--reveal"]
        resp = run_op_via_helper(cmd)
    except (OSError, socket.timeout) as e:
        log.error("could not reach op helper: %s", e)
        return []
    if resp["rc"] != 0:
        log.error("op item get failed (%d): %s", resp["rc"], resp["stderr"].strip())
        return []

    return resp["stdout"]

def fuzzy_select_with_fzf(items: List[Dict]) -> Optional[Dict]:
    fzf_input = []
    for i, item in enumerate(items):
        title = item.get("title", "Untitled")
        category = item.get("category", "Unknown")
        url = item.get("urls", [{}])[0].get("href", "") if item.get("urls") else ""

        display_line = f"{title} ({category})"
        if url:
            display_line += f" - {url}"

        fzf_input.append(f"{i}:{display_line}")

    try:
        fzf_cmd = FZF_BINARY_PATH if FZF_BINARY_PATH else "fzf"
        fzf_process = subprocess.Popen(
            [fzf_cmd, "--prompt=Select 1Password item: ", "--height=40%", "--reverse"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=None,
            text=True
        )
        stdout, _ = fzf_process.communicate("\n".join(fzf_input))

        if fzf_process.returncode == 0 and stdout.strip():
            index = int(stdout.strip().split(":", 1)[0])
            return items[index]
    except (subprocess.CalledProcessError, ValueError, IndexError):
        pass

    return None


def main(args: List[str]) -> str:
    vault = args[1] if len(args) > 1 else "Service Now"
    items = get_1password_items(vault)

    if not items:
        return "ERROR: No items found in 1Password"

    selected_item = fuzzy_select_with_fzf(items)
    if not selected_item:
        return "CANCELLED"

    password = get_password_from_1password(selected_item["id"])
    return password if password else "ERROR: Could not retrieve password"


def handle_result(args: List[str], answer: str, target_window_id: int, boss: Boss) -> None:
    if answer.startswith("ERROR:") or answer == "CANCELLED":
        print(f"\n{answer}")
    else:
        w = boss.window_id_map.get(target_window_id)
        if w is not None:
            w.paste_text(answer)
            w.paste_text("\r")


if __name__ == "__main__":
    print(main([]))
