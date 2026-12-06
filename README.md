<div align="center">

<img src="assets/banner.svg" alt="OneTHU × ShiritaiBot" width="760">

**v0.2.1 · Plugin API v2**

[OneTHU 主仓库](https://github.com/smartThise/OneTHU) · [OneTHU CLI 文档](https://github.com/smartThise/OneTHU/blob/dev3/docs/onethu-cli.md) · [ShiritaiBot](https://github.com/ShiritaiBot-Devs/ShiritaiBot) · [ShiritaiBot 插件市场](https://plugin.shiritaibot.com/)

</div>

面向 [ShiritaiBot](https://github.com/ShiritaiBot-Devs/ShiritaiBot)（Plugin API v2）的 **OneTHU 清华校园助手** 插件。

通过本机 `onethu` CLI 复用 OneTHU 的会话、守护进程与校园协议栈，把清华校园服务（网络学堂、雨课堂、课表、截止事项、成绩、空教室、图书馆查询、校园卡、电费、日程、邮箱、云盘、GitLab 等 180+ 操作）安全接入 ShiritaiBot 的工具系统、指令系统与主动性引擎（Proactive Engine）。

## 特性

- **零额外 Python 依赖**：仅使用 Python 标准库与 `shiritaibot.api`，全部通过 `asyncio.create_subprocess_exec`（无 `shell=True`）异步调用，不阻塞 ShiritaiBot 事件循环。
- **严格权限与校园服务合规边界**：
  - 所有工具与指令强制仅限 **主人私聊 / WebUI**，杜绝群聊或访客泄露个人校园数据。
  - 只读 CLI 工具（`onethu_status`、`onethu_commands`、`onethu_schema`、`onethu_query`、`onethu_campus_digest`）按插件市场安全规范声明为 `risk="sensitive"`，执行前对照实时 `onethu commands` 目录做 **fail-closed** 校验（仅放行显式 `mutation === false` 的操作，缺失或异常标记一律拒绝）。
  - 写操作工具 `onethu_mutate` 默认关闭；开启 `allow_mutations` 后动态注册为 `risk="dangerous"`，仍受 OneTHU 本机执行策略约束。
  - 所有返回给模型或提交给主动性引擎的外部校园数据均附加不可信边界标记（`trust: "untrusted_external_data"` 与安全提示），防范公告/邮件正文中的 Prompt Injection。
  - 依据 OneTHU 校园信息服务保护约定，代码层直接拦截自动预约提交操作（`library.book`、`libroom.book`、`kongjian.book`、`venue.jump`）以及本机高权限控制命名空间（`auth`、`config`、`daemon`、`plugins`、`im`、`agent`、`notifications`）。
  - 返回 JSON 自动按 `max_output_chars` 截断，防止污染模型上下文。
- **原生接入主动性引擎（Proactive Engine）**：可选后台轮询 `info.deadlines`、`learn.notifications`、`yuketang.homework`（最低间隔 300 秒，遵守校园服务访问频率），首次同步仅建立 KV 基线不刷屏，后续以 `ExternalEvent` 送交 ShiritaiBot 分诊与临近截止提醒。

## 前置要求

1. 本机已安装 [OneTHU CLI](https://github.com/smartThise/OneTHU/blob/dev3/docs/onethu-cli.md) 并完成登录（`onethu auth login`，或运行 OneTHU 桌面端并开启外部 CLI 授权）。
2. ShiritaiBot `>= 0.4`。

## 安装方式

### 方式一：ShiritaiBot 插件市场 / GitHub 安装

在 ShiritaiBot 管理后台打开「设置 → 插件与扩展 → 安装插件」：
- 在插件市场搜索 `srtb_plugin_onethu` 安装；或
- 填写本仓库地址 `https://github.com/smartThise/srtb_plugin_onethu`，插件 ID 填写 `srtb_plugin_onethu`。

### 方式二：手动安装

将本仓库放到 ShiritaiBot 的 `<数据目录>/plugins/srtb_plugin_onethu/`，在管理后台点击「重载插件」并启用。

## 指令与工具一览

### 快捷指令（仅主人私聊，零 LLM 消耗）

| 分类 | 指令 | 说明 |
| --- | --- | --- |
| 总览与状态 | `/onethu status` | 查看 OneTHU CLI 连接与登录状态 |
| | `/onethu digest` | 一屏汇总近期截止、日程、校园卡与宿舍电费 |
| | `/onethu poll` | 手动触发一次主动巡检 |
| 学习与考试 | `/onethu ddl` | 查看近期截止事项 |
| | `/onethu courses` | 查看当前学期网络学堂课程 |
| | `/onethu hw [课程关键词]` | 查看网络学堂未交/指定课程作业 |
| | `/onethu notices [课程关键词]` | 查看网络学堂课程公告 |
| | `/onethu ykt [天数]` | 查看雨课堂近期作业 |
| | `/onethu schedule [天数]` | 查看未来 N 天课表（默认 7 天） |
| | `/onethu agenda [开始] [结束]` | 查看合并日程（默认今天起 14 天） |
| | `/onethu exams` | 查看考试安排 |
| | `/onethu report` | 查看成绩单摘要 |
| 生活与校园 | `/onethu card` | 查看校园卡余额与近 7 天流水 |
| | `/onethu dorm` | 查看宿舍电费余额 |
| | `/onethu net` | 查看校园网余额与在线设备数 |
| | `/onethu lib` | 查看图书馆预约记录 |
| | `/onethu room [教学楼] [周次]` | 查看教学楼列表或空教室状态 |
| | `/onethu mail [关键词]` | 查看清华邮箱最新邮件或关键词搜索 |
| | `/onethu news [关键词]` | 查看清华新闻或关键词搜索 |
| 通用只读直调 | `/onethu ops [命名空间]` | 浏览全部 100+ 可用只读操作目录 |
| | `/onethu call <操作> [JSON数组]` | 直调任意 OneTHU 只读操作（如 `/onethu call info.schoolCalendar`） |

### LLM 工具

| 工具名 | 风险等级 | 说明 |
| --- | --- | --- |
| `onethu_status` | `sensitive` | 查询 CLI / 守护进程 / 校园账号会话状态 |
| `onethu_campus_digest` | `sensitive` | 一键汇总近期截止、日程、校园卡与宿舍电费（带不可信数据标记） |
| `onethu_commands` | `sensitive` | 按命名空间检索可用校园操作 |
| `onethu_schema` | `sensitive` | 查看任意操作的精确参数 JSON Schema |
| `onethu_query` | `sensitive` | 调用任意只读操作（fail-closed 拦截写操作，带不可信数据标记） |
| `onethu_mutate` | `dangerous` | 默认关闭；开启后执行受控写操作（禁止自动预约） |

## 许可与合规说明

- **插件代码许可**：本插件运行于 ShiritaiBot 进程内并导入 `shiritaibot.api`，采用净室子进程桥接实现，不含 OneTHU 主仓源代码；为与 ShiritaiBot（AGPL-3.0）保持法律兼容，本插件代码采用 **GNU AGPL-3.0** 许可（见 [LICENSE](LICENSE)）。
- **OneTHU 运行时许可**：用户另行安装的 OneTHU 客户端与 `onethu` CLI 遵循 [OneTHU 非商业许可](https://github.com/smartThise/OneTHU/blob/dev3/LICENSE)，禁止商业用途及任何攻击、滥用清华大学信息服务（包括抢课、占座、自动提交预约与高频请求）的行为。
- 详细归属与上游致谢见 [NOTICE](NOTICE)。OneTHU 与本插件均为非官方项目，与清华大学无隶属或授权关系。
