#!/usr/bin/env python3
# op_helper.py - run once, keep it alive
import json, socket, os, subprocess

SOCK = os.path.expanduser("~/.cache/op_helper.sock")

def run_op(args):
    r = subprocess.run(["op", *args], capture_output=True, text=True, timeout=60)
    return {"rc": r.returncode, "stdout": r.stdout, "stderr": r.stderr}

if os.path.exists(SOCK):
    os.unlink(SOCK)
srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
srv.bind(SOCK)
srv.listen()

while True:
    conn, _ = srv.accept()
    with conn:
        req = json.loads(conn.recv(65536).decode())
        conn.sendall(json.dumps(run_op(req["args"])).encode())
