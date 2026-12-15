# 鲸鲸的微信任务与 Hermes 记忆

2026-12-15 在 VPS Web 的 DSH 0.3.0-rc.1 上切换。桌面、QQ 和 B 站没有接收微信私有记忆。回滚资料为服务器 upgrade-0314/beforeplus。切换前先正常停止服务，保留最新 state 和独立数据，再恢复旧 profile。

## 记忆和任务

仅认证主人微信会话挂载 whale-work。原生 Hermes Agent v1.0.4，提交 3158e0779add50282a6fa69e16e4eb2a26a9a623，使用原版 tools.memory_tool_store.MemoryStore。运行固定在 /opt/fatfishlife/hermes-v104，保留 [Nous Research MIT 许可证](https://github.com/NousResearch/hermes-agent/blob/v1.0.4/LICENSE)。没有运行第二个 Agent 网关。

hermes_memory 的 user 存偏好，memory 存长期经验。新会话挂载时按 Hermes 原生过滤结果注入快照。当前会话可主动 read。add、replace 和 remove 经 MCP 适配调用原版存储方法。写入仅按老大要求，修改和删除要提供原文。旧记录保留，没有整库导入。任务用 work_checkpoint 和 work_search，SQLite 保存修订和完成证据。whale-activity.path 监听数据库变化，在私人工作区生成 whale-activity.html。页面是生成时的快照。

每日沿用 hermes-upstream-refresh.timer 拉取稳定标签。成功后启动 whale-hermes-check.service，动态低权限用户、独立临时目录、无外网，运行 scripts/check_hermes_store.py。固定版写样本，新版读改删，固定版读回。依赖目录 hermes-deps 仅包含 ruamel.yaml 和对应扩展。生产源码独立固定，切换需确认。检查结果用 systemctl show whale-hermes-check -p Result 和 journalctl -u whale-hermes-check 查看。

## 微信桥

scripts/prepare_whale_plus.py 以指定哈希的已适配微信发行包生成覆盖包，保留上游许可。此次使用 wechat-plus-2bf90089832a.tgz。原生目标默认最多 3 轮，子代理深度 1、最多同时 2 个。仅当前绑定的认证主人会话可转发原生 schedule 回合。普通桌面回合、失败回合和工具标记不转发。需有可用微信上下文，平台拒绝不会重试。没有新建付费唤醒任务。

附件正文走受限预览，最多 4 份，单份 6000 字，PDF 前 4 页。Office 读取 XML 文本，不保留版式或公式关系。图片沿用 DSH 原生附件存储，每条最多 4 张 JPEG 或 PNG，每张 4 MiB。语音依赖微信自带转写，视频接收文件，不声称理解画面。附件不授予执行权，操作指令另发纯文字。

写作提示保留两处短原文，出处为 [PaperForge](https://github.com/FeijiangHan/PaperForge/blob/HEAD/.agents/skills/paper-reading-zh/SKILL.md) 和 [academic-skills](https://github.com/chtc66/academic-skills/blob/HEAD/paper-deep-note/SKILL.md)。未搬运整份技能或论文模板。

## 验收边界

服务器测试通过两类记忆增查改删、敏感内容拦截和文档预览。隔离 DSH 调用 schedule_list、work_search、hermes_memory 成功。合成加密样本两图两文件均读入。模拟调度只有绑定的成功任务触发一次发送请求。上线后服务 active、微信 ready、进度关闭、鉴权入口 401，记忆快照读取成功。没有发出真人消息或调用收费模型。真实送达、模型识图和语气仍需日常对话验证。
