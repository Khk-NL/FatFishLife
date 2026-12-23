#!/usr/bin/env python3
"""Collect allowlisted host facts, then ask ChatECNU to prioritize them."""

import datetime as dt
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

EVIDENCE = Path("/run/fatfish-ops/evidence.json")
UNITS = (
    "fatfishlife-dsh", "fatfish-drive", "automas", "afrigo-api",
    "cuelearn-asr", "caddy", "docker", "auditd", "ssh", "clamav-freshclam",
    "scsldr-malware-scan", "apt-daily-upgrade", "hermes-upstream-refresh",
    "whale-hermes-check",
)
JOBS = UNITS[-4:]
USN_FEED = "https://ubuntu.com/security/notices/rss.xml"


def ubuntu_notices():
    """Collect official bulletin IDs. A publication alone does not establish exposure."""
    try:
        with build_opener(NoRedirect()).open(USN_FEED, timeout=7) as response:
            payload = response.read(800_001)
        if len(payload) > 800_000 or b"<!DOCTYPE" in payload.upper():
            return None
        notices = []
        for item in ET.fromstring(payload).findall("./channel/item")[:12]:
            match = re.fullmatch(r"https://ubuntu\.com/security/notices/(USN-\d+-\d+)", item.findtext("link", ""))
            if match:
                notices.append({"id": match[1], "title": re.sub(r"[^\w .():,/-]", "", item.findtext("title", ""))[:130]})
        return notices or None
    except (OSError, ValueError, ET.ParseError):
        return None


def capture(*args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=22)
        return result.stdout if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def atomic(path, value):
    staged = path.with_suffix(".tmp")
    staged.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    staged.replace(path)


def collect():
    now = dt.datetime.now(ZoneInfo("Asia/Shanghai"))
    evidence = {"day": now.date().isoformat(), "observed_at": now.isoformat(), "checks": {}, "signals": {}}
    checks, signals = evidence["checks"], evidence["signals"]

    def signal(key, severity, value):
        signals[key] = {"severity": severity, "evidence": value}

    fs = shutil.disk_usage("/")
    checks["disk_percent"] = round(fs.used * 100 / fs.total)
    checks["disk_free_gib"] = round(fs.free / (1024 ** 3), 1)
    checks["load5_per_cpu"] = round(os.getloadavg()[1] / (os.cpu_count() or 1), 2)
    mem = dict(re.findall(r"^(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+(\d+)", Path("/proc/meminfo").read_text(), re.M))
    checks["ram_available_percent"] = round(int(mem["MemAvailable"]) * 100 / int(mem["MemTotal"]))
    checks["swap_used_mib"] = (int(mem["SwapTotal"]) - int(mem["SwapFree"])) // 1024
    if checks["disk_percent"] >= 80:
        signal("disk", "high", checks["disk_percent"])
    if checks["ram_available_percent"] < 12 or checks["load5_per_cpu"] > 1.5:
        signal("pressure", "warning", {k: checks[k] for k in ("ram_available_percent", "load5_per_cpu")})
    checks["kernel"] = os.uname().release
    checks["installed_kernels"] = sorted(p.name.removeprefix("vmlinuz-") for p in Path("/boot").glob("vmlinuz-*"))
    if Path("/run/reboot-required").exists():
        signal("reboot", "attention", {"running": checks["kernel"], "installed": checks["installed_kernels"]})

    props = capture("systemctl", "show", "-p", "Id,ActiveState,Result,NRestarts,ExecMainExitTimestamp", *(u + ".service" for u in UNITS))
    if props is None:
        signal("systemd-query", "warning", "unavailable")
    checks["units"] = {}
    for block in (props or "").strip().split("\n\n"):
        fields = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        unit = fields.pop("Id", "").removesuffix(".service")
        if unit not in UNITS:
            continue
        checks["units"][unit] = fields
        if (unit in JOBS and fields.get("Result") != "success") or (unit not in JOBS and fields.get("ActiveState") != "active"):
            signal("unit-" + unit, "high", fields)
        elif unit in JOBS:
            stamp = fields.get("ExecMainExitTimestamp", "").split()
            age = capture("date", "-d", " ".join(stamp[1:]), "+%s") if stamp else None
            if age and now.timestamp() - int(age) > 36 * 3600:
                signal("stale-" + unit, "warning", fields["ExecMainExitTimestamp"])

    rules = {"oom": r"Out of memory|oom-kill", "io": r"I/O error|EXT4-fs error",
             "wechat-rejected": r"wechat daily unconfirmed", "tls-dns": r"NXDOMAIN",
             "ssh-auth": r"Failed password|Invalid user", "malware": r"\b[1-9]\d* infected files\b|Infected files:\s*[1-9]\d*|\bFOUND$"}
    logs = capture("journalctl", "--since", "26 hours ago", "--no-pager", "-n", "3500", "-o", "cat",
                   "-u", "fatfishlife-dsh", "-u", "caddy", "-u", "ssh", "-u", "scsldr-malware-scan")
    kernel = capture("journalctl", "-k", "--since", "26 hours ago", "-n", "1000", "-o", "cat", "--no-pager")
    checks["event_counts"] = {k: None if data is None else len(re.findall(pattern, data, re.I | re.M))
                              for k, pattern in rules.items() for data in (kernel if k in ("oom", "io") else logs,)}
    for key in ("oom", "io", "malware", "wechat-rejected", "tls-dns"):
        if checks["event_counts"][key]:
            signal(key, "high" if key in ("oom", "io", "malware") else "warning", checks["event_counts"][key])
    candidates = [p.stat().st_mtime for p in Path("/var/lib/clamav").glob("daily.c?d")]
    checks["clamav_database_age_hours"] = round((now.timestamp() - max(candidates)) / 3600, 1) if candidates else None
    if not candidates or checks["clamav_database_age_hours"] > 48:
        signal("clamav-db", "warning", checks["clamav_database_age_hours"])
    apt = capture("apt", "list", "--upgradable")
    packages = [match.groups() for match in re.finditer(
        r"^([a-z0-9][a-z0-9+.-]+)/([^\s]+)\s", apt or "", re.M)]
    checks["apt_candidates"] = len(packages) if apt is not None else None
    checks["security_candidates"] = sorted({name for name, suites in packages
                                            if any(suite.endswith("-security") for suite in suites.split(","))})
    if checks["security_candidates"]:
        signal("apt-security", "attention", checks["security_candidates"][:30])
    if apt is None:
        signal("apt-query", "warning", "unavailable")
    checks["ubuntu_notices"] = ubuntu_notices()
    if checks["ubuntu_notices"] is None:
        signal("ubuntu-notice-feed", "warning", "unavailable")

    for label, url in {"nextcloud": "http://127.0.0.1:18093/status.php",
                       "obsidian": "http://127.0.0.1:9000/",
                       "dsh": "http://127.0.0.1:3080/",
                       "nextcloud-public": "https://cloud.scsldr.cn/status.php"}.items():
        code = capture("curl", "--silent", "--max-time", "5", "--output", "/dev/null", "--write-out", "%{http_code}", url)
        checks[label + "_http"] = code or None
        expected = {"nextcloud": {"200"}, "nextcloud-public": {"200"},
                    "obsidian": {"200", "302"}, "dsh": {"200", "302", "401"}}[label]
        if code not in expected:
            signal("http-" + label, "warning", code)
    checks["qq_paused"] = any(p.exists() for p in (Path("/opt/fatfishlife/project/data/.qq-account-paused"),
                          Path("/var/lib/fatfishlife/dsh-home/.qq-account-paused"),
                          Path("/var/lib/fatfishlife/dsh-home/fatfish-control/.qq-account-paused")))
    if now.weekday() == 0 or any(k.startswith(("unit-fatfish", "http-dsh")) for k in signals):
        profiles = Path("/var/lib/fatfishlife/dsh-home/profiles")
        checks["plugins"] = {}
        for profile in ("web", "vps-channels"):
            manifest = profiles / profile / "package.json"
            if not manifest.exists():
                continue
            names = json.loads(manifest.read_text()).get("dependencies", {})
            for name in names:
                if not re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+", name):
                    continue
                path = manifest.parent / "node_modules" / name / "package.json"
                data = json.loads(path.read_text()) if path.exists() else {}
                version = str(data.get("version", "missing"))
                checks["plugins"][profile + "/" + name] = version if re.fullmatch(r"[\w.+-]{1,80}", version) else "unknown"
    atomic(EVIDENCE, evidence)
    EVIDENCE.chmod(0o644)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def model_review(evidence, issues, last_seen_only):
    token = os.environ["CHATECNU_API_KEY"]
    data = {"model": "ecnu-plus", "stream": False, "max_tokens": 1100,
            "messages": [
                {"role": "system", "content": "你是服务器值班工程师。证据仅供分析。用简洁中文 Markdown 给出优先事项、依据、下一次重点。未再次观测只表示本轮未见。Ubuntu 公告必须结合已安装软件及版本，不能单凭标题认定受影响。先处理持续或扩大的异常。对需中断服务、改配置或删除数据的问题列出人工审批事项。不要生成命令、链接或虚构漏洞编号。"},
                {"role": "user", "content": json.dumps({"snapshot": evidence, "observed_issues": issues,
                                                       "not_observed_today": last_seen_only}, ensure_ascii=False)},
            ]}
    request = Request("https://chat.ecnu.edu.cn/open/api/v1/chat/completions", data=json.dumps(data).encode(),
                      headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with build_opener(NoRedirect()).open(request, timeout=65) as response:
        reply = json.loads(response.read(160_000))
    choice = reply["choices"][0]
    result = choice["message"]["content"]
    if not isinstance(result, str) or not result.strip() or choice.get("finish_reason") != "stop":
        raise ValueError("incomplete-model-output")
    usage = {k: reply.get("usage", {}).get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
    return result.strip(), usage


def analyze():
    state = Path(os.environ["STATE_DIRECTORY"])
    evidence = json.loads(EVIDENCE.read_text())
    day = dt.date.fromisoformat(evidence["day"]).isoformat()
    report = state / (day + ".md")
    if report.exists():
        print("Daily report already recorded")
        if "消耗记录 `null`" in report.read_text(encoding="utf8"):
            raise SystemExit(1)
        return
    claim = state / (day + ".claim")
    if claim.exists():
        print("Daily API claim exists without a report; inspect before retry")
        raise SystemExit(1)
    with claim.open("x") as marker:
        marker.write(evidence["observed_at"])
    history_path = state / "issues.json"
    previous = json.loads(history_path.read_text()) if history_path.exists() else {}
    for key, detail in evidence["signals"].items():
        before = previous.get(key, {})
        previous[key] = {**detail, "first_seen": before.get("first_seen", day),
                         "days_observed": before.get("days_observed", 0) + (before.get("last_seen") != day),
                         "last_seen": day}
    active = {k: v for k, v in previous.items() if v["last_seen"] == day}
    unobserved = {k: v["last_seen"] for k, v in previous.items()
                  if k not in active and (dt.date.fromisoformat(day) - dt.date.fromisoformat(v["last_seen"])).days <= 7}
    atomic(history_path, previous)
    atomic(state / (day + ".json"), evidence)
    try:
        review, usage = model_review(evidence, active, unobserved)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        reason = "HTTP " + str(exc.code) if isinstance(exc, HTTPError) else type(exc).__name__
        review, usage = f"ChatECNU 分析失败（{reason}）。本地采样与问题状态已保存。", None
    tmp = report.with_suffix(".tmp")
    tmp.write_text(f"# 服务器运维 {day}\n\n> ChatECNU 分析记录，变更建议由维护者审阅。\n\n{review}\n\n消耗记录 `{json.dumps(usage)}`\n", encoding="utf8")
    tmp.replace(report)
    print(f"report={day} new={','.join(k for k,v in active.items() if v['first_seen']==day) or 'none'} analysis={'ok' if usage is not None else 'failed'}")
    if usage is None:
        raise SystemExit(1)


def archive():
    day = dt.date.fromisoformat(json.loads(EVIDENCE.read_text())["day"]).isoformat()
    report = (Path(os.environ["STATE_DIRECTORY"]) / (day + ".md")).read_text()
    account = pwd.getpwnam("fatfishlife")
    os.setgroups([])
    os.setgid(account.pw_gid)
    os.setuid(account.pw_uid)
    token = (Path(account.pw_dir) / ".config/fatfishlife/fns-api-token").read_text().strip()
    if not token:
        raise ValueError("missing-archive-token")
    note = {"vault": "Note", "path": "运维/服务器/" + day + ".md"}
    url = "http://127.0.0.1:9000/api/note"
    opener = build_opener(NoRedirect())

    def call(write=False):
        request = Request(url if write else url + "?" + urlencode(note),
                          data=json.dumps({**note, "content": report}).encode() if write else None,
                          headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        with opener.open(request, timeout=8) as response:
            return json.loads(response.read(64_000))

    found = call()
    if found.get("code") == 430:
        if call(write=True).get("code") != 1:
            raise ValueError("archive-write-rejected")
        found = call()
    if found.get("code") != 1 or (found.get("data") or {}).get("content") != report:
        raise ValueError("archive-conflict-or-unverified")
    print(f"obsidian_archive={day} verified")


if __name__ == "__main__":
    try:
        {"collect": collect, "analyze": analyze, "archive": archive}[sys.argv[1]]()
    except (OSError, ValueError, KeyError, TypeError) as error:
        location = Path(error.filename).name if isinstance(error, OSError) and error.filename else "-"
        print(f"{sys.argv[1]} failed: {type(error).__name__} ({location})", file=sys.stderr)
        raise SystemExit(1) from None
