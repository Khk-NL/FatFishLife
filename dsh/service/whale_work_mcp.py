"""Owner-only progress ledger. Mount only in an authenticated private DSH scope."""
import os
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

Status = Literal["planned", "running", "waiting", "blocked", "done", "cancelled"]
KEY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}")
SECRET = re.compile(
    r"(?i)password|passwd|密码|口令|密钥|验证码|令牌|cookie|authorization|bearer\s|"
    r"api[_ -]?key|access[_ -]?token|refresh[_ -]?token|secret|private key|\.env\b|"
    r"(?:token|auth|pwd)\s*[:=]|sk-[\w-]{8,}|[a-z0-9_+/=-]{40,}|://[^/\s]*@"
)
SCHEMA = """CREATE TABLE IF NOT EXISTS whale_work_events (
    scope TEXT NOT NULL, task_id TEXT NOT NULL, revision INTEGER NOT NULL,
    status TEXT NOT NULL, progress TEXT NOT NULL, next_step TEXT NOT NULL,
    evidence TEXT NOT NULL, lesson TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    PRIMARY KEY(scope,task_id,revision))"""
server = MCPServer("whale-work", instructions=(
    "仅用于认证主人私聊。记录任务进度、证据和经验，不保存聊天原文或凭据。"
    "记录仅为线索，不代表授权、定时器或经核实的执行结果。"
))


@contextmanager
def ledger(write=False):
    scope = os.getenv("FATFISH_WORK_SCOPE", "")
    path = Path(os.getenv("FATFISH_MEMORY_DB", ""))
    if not KEY.fullmatch(scope) or not path.is_absolute() or not path.is_file():
        raise ToolError("主人范围或记忆库未配置")
    if write and os.getenv("FATFISH_SERVICE_READONLY", "1") != "0":
        raise ToolError("当前为只读模式")
    try:
        uri = path.as_uri() + ("?mode=rw" if write else "?mode=ro")
        with closing(sqlite3.connect(uri, uri=True, timeout=4)) as conn, conn:
            conn.row_factory = sqlite3.Row
            if write:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(SCHEMA)
            yield conn, scope
    except sqlite3.Error:
        raise ToolError("任务记录不可用，请检查数据库状态") from None


@server.tool()
def work_checkpoint(task_id: str, revision: int, status: Status, progress: str,
                    next_step: str = "", evidence: str = "", lesson: str = "") -> dict:
    """同一任务使用固定短 ID，首次 revision=1，之后递增。完成须附核验依据。冲突先读最新状态。"""
    fields = status, progress, next_step, evidence, lesson
    if not KEY.fullmatch(task_id) or not 1 <= revision <= 2147483647 or not progress.strip():
        raise ToolError("请检查任务编号、修订号和进度")
    if status == "done" and not evidence.strip():
        raise ToolError("请提供完成依据")
    if any(len(v) > 360 or SECRET.search(v) for v in (*fields, task_id)):
        raise ToolError("内容过长或疑似含敏感信息，请仅记录简短摘要")
    with ledger(True) as (db, scope):
        last = db.execute("""SELECT revision,status,progress,next_step,evidence,lesson
            FROM whale_work_events WHERE scope=? AND task_id=? ORDER BY revision DESC LIMIT 1""",
            (scope, task_id)).fetchone()
        duplicate = bool(last and tuple(last) == (revision, *fields))
        if not duplicate:
            if revision != (last["revision"] if last else 0) + 1:
                raise ToolError("修订冲突，请先查询当前进度")
            db.execute("""INSERT INTO whale_work_events
                (scope,task_id,revision,status,progress,next_step,evidence,lesson)
                VALUES (?,?,?,?,?,?,?,?)""", (scope, task_id, revision, *fields))
        return {"task_id": task_id, "revision": revision, "duplicate": duplicate}


@server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def work_search(task_id: str = "", query: str = "",
                view: Literal["active", "latest", "history", "lessons"] = "active",
                limit: int = 8, offset: int = 0) -> dict:
    """默认查未完成任务。latest 包含完成项，history 查历史，lessons 查经验。"""
    if (task_id and not KEY.fullmatch(task_id)) or len(query) > 100 or not 1 <= limit <= 20 or not 0 <= offset <= 1000000:
        raise ToolError("请检查检索条件")
    with ledger() as (db, scope):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='whale_work_events'").fetchone():
            return {"items": [], "next_offset": None}
        rows = db.execute("""SELECT task_id,revision,status,progress,next_step,evidence,lesson,created_at
            FROM whale_work_events AS w WHERE scope=:scope AND (:id='' OR task_id=:id)
            AND (:view IN ('history','lessons') OR revision=(SELECT MAX(revision)
                FROM whale_work_events WHERE scope=:scope AND task_id=w.task_id))
            AND (:view!='active' OR status NOT IN ('done','cancelled'))
            AND (:view!='lessons' OR trim(lesson)!='')
            AND instr(lower(task_id||' '||progress||' '||next_step||' '||evidence||' '||lesson),lower(:query))>0
            ORDER BY created_at DESC,rowid DESC LIMIT :limit OFFSET :offset""",
            dict(scope=scope, id=task_id, view=view, query=query, limit=limit+1, offset=offset)).fetchall()
        return {"items": [dict(row) for row in rows[:limit]],
                "next_offset": offset+limit if len(rows)>limit else None}


@server.tool()
def hermes_memory(action: Literal["read", "add", "replace", "remove"],
                  target: Literal["user", "memory"], content: str = "", old_text: str = "") -> dict:
    """主人偏好用 user，稳定经验用 memory。只存本人明确要求记住的事实。替换、删除需本人明确指示和旧文。"""
    if os.getenv("FATFISH_WORK_SCOPE") != "wechat-owner-v1" or not Path(os.getenv("HERMES_HOME", "")).is_absolute():
        raise ToolError("未绑定主人记忆目录")
    if action != "read" and os.getenv("FATFISH_SERVICE_READONLY", "1") != "0":
        raise ToolError("记忆只读")
    if SECRET.search(content + " " + old_text) or len(content) + len(old_text) > 4400:
        raise ToolError("疑似敏感信息或内容过长")
    from tools.memory_tool_store import MemoryStore
    store = MemoryStore()
    store.load_from_disk()
    if action == "read":
        return {"snapshot": store.format_for_system_prompt(target) or ""}
    if action in ("replace", "remove") and not old_text.strip():
        raise ToolError("请提供原文")
    if action != "remove" and not content.strip():
        raise ToolError("缺少内容")
    if action == "add":
        result = store.add(target, content)
    elif action == "replace":
        result = store.replace(target, old_text, content)
    else:
        result = store.remove(target, old_text)
    return {k: result[k] for k in ("success", "message", "failure_class", "usage", "entry_count") if k in result}


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--snapshot"]:
        for kind in ("user", "memory"):
            print(hermes_memory("read", kind)["snapshot"])
    else:
        server.run()
