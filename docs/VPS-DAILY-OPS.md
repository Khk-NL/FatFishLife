# VPS 每日运维

服务器运行 Ubuntu 24.04 LTS。现有 Ubuntu 更新任务、ClamAV 病毒库、每日恶意文件扫描、Hermes 上游同步与隔离验证继续独立运行。FatFishLife 使用 systemd 每天在北京时间 09:35 后五分钟内汇总证据。关机错过时，开机后补跑一次。

## 检查范围

| 时机 | 检查 |
| --- | --- |
| 每日 | 内核与待重启标志、APT 更新候选、Ubuntu 安全公告、系统任务结果和时效、CPU 负载与磁盘内存压力、恶意文件扫描及病毒库时效、已知服务的 HTTP 响应、近期日志的异常计数 |
| 每周一或 DSH 异常 | 读取 VPS 上两个 DSH profile 的实际插件版本 |
| 发现异常时 | 根据结构化证据及问题持续天数排序。模型输出诊断方向和下一次优先观察项，变更由维护者按授权执行 |

EduWork 未被识别为当前 VPS 上的已部署服务。QQ 当前不作为在线业务运行。DSH 的 401 和 Obsidian 服务的 302 仅表明入口响应，不能证明账号或 MCP 调用可用。第三方插件的兼容性、发版和上游安全公告留给现有每周审计及按需调查。

## 报告与权限

- 采集进程读取本机证据，外发输入只含版本、指标、计数和固定服务状态。模型使用 ChatECNU 的 `ecnu-plus`，通常每天一条请求，有耗用记录和单日领取标记。额度或请求失败会留记录。
- 模型以独立低权限账号运行。模型没有 Shell、安装、重启、删除或编辑配置的接口。现有 Ubuntu 和 ClamAV 时间表由原维护任务负责。
- `/var/lib/fatfish-ops/` 保存按日快照、Markdown 报告、API 请求标记及 `issues.json`。问题按固定标识追踪首次和最近出现的日期。报告通过本机 Fast Note Sync 写入私有 Note 库的 `运维/服务器/`。同名内容冲突会停止已有笔记的覆盖。
- 模型会结合近七天的问题记录区分持续异常和本轮未再次观测的问题。Ubuntu 公告用于筛查，须结合实际已安装版本判断影响范围。
- `journalctl -u fatfish-daily-ops.service` 可查新问题、分析失败和归档验证。外部聊天推送未启用。

## 验证与停用

使用 `systemctl list-timers fatfish-daily-ops.timer` 核对下次执行。使用 `systemctl start fatfish-daily-ops.service` 发起检查。同一天报告存在时只走核对和归档，同一天只有请求标记时须先核对 API 结果，避免重复计费。

用 `systemctl disable --now fatfish-daily-ops.timer` 暂停后续运行，现有系统维护任务及历史报告保留。更新前检查 `/opt/fatfish-ops/` 内的备份。

2026-12-23 已验证首次分析与 Obsidian 归档。当天再次启动服务只刷新采样和核对归档，沿用同一份模型报告。运行中的内核仍为 `6.8.0-31-generic`，已安装 `6.8.0-155-generic`，系统要求重启。安排维护窗口前须确认并备份。

同日经用户同意完成重启，内核切换至 `6.8.0-155-generic`，待重启标志清除。原运行容器已全部恢复。旧 Chat 后端在重启前已退出，迁移反代对该路由改用 Docker DNS 在收到请求时解析，避免 Chat 离线影响其他站点。note 返回 302，aimake、todo、sppet 返回 200，chat 仍返回 502。网盘、DSH、Obsidian 和当日运维归档复核通过。配置快照和迁移反代原配置见 VPS `/var/backups/fatfish-reboot-20261223T053100Z/`。
