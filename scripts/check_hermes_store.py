"""Exercise unmodified Hermes with disposable entries, including pinned-format readback."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import subprocess
import sys


def check(version, action, home):
    source = Path(version)
    if not (source / "tools/memory_tool_store.py").is_file():
        raise RuntimeError("missing upstream store")
    subprocess.run([sys.executable, "-B", __file__, action], check=True, timeout=15,
                   env={"HERMES_HOME": home, "HOME": home, "PATH": "/usr/bin:/bin",
                        "PYTHONPATH": str(source) + ":/opt/fatfishlife/hermes-deps"})


def fixture(action):
    from tools.memory_tool_store import MemoryStore
    for target in ("user", "memory"):
        store = MemoryStore()
        store.load_from_disk()
        if action == "seed":
            assert store.add(target, "fixture " + target)["success"]
            continue
        expected = "fixture " + target
        if action == "candidate":
            assert expected in store.format_for_system_prompt(target)
            assert store.replace(target, expected, "changed " + target)["success"]
            assert store.add(target, "ephemeral")["success"]
            assert store.remove(target, "ephemeral")["success"]
        else:
            saved = store.format_for_system_prompt(target)
            assert "changed " + target in saved and "ephemeral" not in saved


if __name__ == "__main__":
    if len(sys.argv) == 2:
        fixture(sys.argv[1])
    else:
        with TemporaryDirectory() as home:
            pinned = "/opt/fatfishlife/hermes-v104"
            check(pinned, "seed", home)
            check("/run/whale-hermes-source", "candidate", home)
            check(pinned, "rollback", home)
            print("Hermes memory format, write and rollback OK")
