"""Generate a private, offline snapshot of the owner's task ledger."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import subprocess
from tempfile import NamedTemporaryFile


STATES = {"running": "进行中", "waiting": "等待条件", "blocked": "受阻",
          "planned": "待执行", "done": "已完成", "cancelled": "已取消"}


def counts(db: Path, scope: str) -> dict[str, int] | None:
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='whale_work_events'").fetchone():
            return None
        rows = dict(conn.execute("""
            WITH latest AS (
              SELECT task_id, max(revision) AS revision
              FROM whale_work_events WHERE scope = ? GROUP BY task_id
            )
            SELECT status, count(*) FROM whale_work_events
            JOIN latest USING (task_id, revision)
            WHERE scope = ? GROUP BY status
        """, (scope, scope)))
    if rows.keys() - STATES.keys():
        raise ValueError("无法识别任务状态")
    return rows


def system_state(unit: str) -> str:
    try:
        state = subprocess.run(
            ["systemctl", "is-active", unit], capture_output=True, text=True, timeout=3
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return "未知"
    return {"active": "运行中", "inactive": "已停止", "failed": "启动或运行失败",
            "activating": "启动中", "deactivating": "停止中"}.get(state, "未知")


def snapshot(db: Path, scope: str, output: Path) -> None:
    if output.suffix.lower() != ".html" or output.resolve() == db.resolve():
        raise ValueError("请指定独立的 HTML 文件")
    tasks = counts(db, scope)
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
    if tasks is None:
        cards = '<section style="grid-column:1/-1">任务表尚未初始化，暂无统计。</section>'
    else:
        cards = "".join(f'<section class="{key}">{label}<strong>{tasks.get(key, 0)}</strong></section>'
                        for key, label in STATES.items())
    html = f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>鲸鲸的任务记录</title>
<style>
body{{background:#f2f6f8;color:#19394a;font:16px/1.65 system-ui,sans-serif;margin:0}}
main{{max-width:750px;margin:7vh auto;padding:0 5%}}
h1{{font-size:32px;margin:0}}small,footer{{color:#536977}}
article{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:30px 0}}
section{{padding:20px;background:white;border-radius:14px}}
strong{{font-size:36px;display:block;font-variant-numeric:tabular-nums}}
.running{{background:#115c69;color:white}}.blocked strong{{color:#a44b17}}
p{{display:flex;justify-content:space-between;border-bottom:1px solid #d3dee4;padding-bottom:8px}}
footer{{font-size:14px;margin-top:30px}}
@media(max-width:510px){{article{{grid-template-columns:1fr 1fr}}}}
</style>
<main><h1>鲸鲸的任务记录</h1><small>快照生成于北京时间 {now}</small>
<article>{cards}</article>
<h2>服务器进程</h2>
<p>DSH <b>{system_state('fatfishlife-dsh')}</b></p>
<p>Nextcloud 挂载服务 <b>{system_state('fatfish-drive')}</b></p>
<footer>仅统计主人任务库里每项任务的最新记录。定时计划请在 DSH 查看。进程状态无法证明消息送达或文件已同步。</footer>
</main></html>"""
    with NamedTemporaryFile(dir=output.parent, delete=False, mode="w", encoding="utf-8") as tmp:
        staged = Path(tmp.name)
        try:
            tmp.write(html)
            tmp.close()
            staged.replace(output)
        finally:
            staged.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--scope", default="wechat-owner-v1")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    snapshot(args.db, args.scope, args.output)
