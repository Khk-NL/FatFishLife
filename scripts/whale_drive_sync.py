"""One-shot sync of the private WhaleDrive exchange folder via pinned SSH."""
import os
import pathlib
import socket
import subprocess
import sys
import uuid

ROOT = pathlib.Path("D:/WhaleDrive")
TOOLS = pathlib.Path(__file__).resolve().parents[1] / "outputs/vps-migration-20261125"
CLIENT = "C:/Program Files/Nextcloud/nextcloudcmd.exe"
REMOTE = """set -eu
occ(){ docker exec -u www-data nextcloud-app-1 php occ "$@"; }
name=whale-local-UNIQUE
cleanup(){
 id=$(occ user:auth-tokens:list cloudadmin --output=json | python3 -c 'import json,sys;print(next(x["id"] for x in json.load(sys.stdin) if x["name"]==sys.argv[1]))' "$name")
 occ user:auth-tokens:delete cloudadmin "$id" --no-interaction >/dev/null
}
trap cleanup EXIT
occ user:auth-tokens:add --name="$name" cloudadmin </dev/null | tail -n 1
read -r done || true
"""


def sync():
    ROOT.mkdir(exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    args = ["ssh", "-o", "StrictHostKeyChecking=yes", "-o", "BatchMode=yes",
            "-o", "ExitOnForwardFailure=yes", "-o", "ConnectTimeout=10",
            "-o", "UserKnownHostsFile=" + str(TOOLS / "racknerd-pinned-host"),
            "-o", "IdentitiesOnly=yes", "-i", str(pathlib.Path.home()/".ssh/fatfish-vps-bootstrap-20261125")]
    index = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command",
        "(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' -and $_.Name -match 'WLAN|Wi-Fi' } | Select-Object -First 1).ifIndex"]).strip()
    if index.isdigit():
        args += ["-o", f'ProxyCommand="{sys.executable}" "{TOOLS / "ssh-wlan-relay.py"}" %h %p {int(index)}']
    args += ["-L", f"127.0.0.1:{port}:127.0.0.1:18093", "root@198.84.105.138",
             REMOTE.replace("UNIQUE", uuid.uuid4().hex)]
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as tunnel:
        try:
            fields = tunnel.stdout.readline().split()
            if not fields or len(fields[-1]) < 32:
                raise RuntimeError("SSH or Nextcloud login failed")
            result = subprocess.run([CLIENT, "--non-interactive", "--path", "/WhaleDrive", str(ROOT),
                f"http://localhost:{port}"], env=dict(os.environ, NC_USER="cloudadmin", NC_PASSWORD=fields[-1].decode()),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        finally:
            tunnel.stdin.close()
            if tunnel.wait(timeout=30):
                raise RuntimeError("Check SSH and temporary account authorization")
    return result.returncode


if __name__ == "__main__":
    sys.exit(sync())
