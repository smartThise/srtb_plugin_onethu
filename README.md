<div align="center">

<img src="assets/banner.svg" alt="OneTHU × ShiritaiBot" width="760">

**v0.2.4 · Plugin API v2**

[OneTHU](https://github.com/smartThise/OneTHU) · [下载 OneTHU / CLI](https://github.com/smartThise/OneTHU/releases/latest) · [CLI 文档](https://github.com/smartThise/OneTHU/blob/dev3/docs/onethu-cli.md) · [ShiritaiBot](https://github.com/ShiritaiBot-Devs/ShiritaiBot)

</div>

[ShiritaiBot](https://github.com/ShiritaiBot-Devs/ShiritaiBot) 的 [OneTHU](https://github.com/smartThise/OneTHU) 校园服务插件（Plugin API v2）。

本插件作为本机 `onethu` CLI 的异步桥接层，直接复用 OneTHU 桌面端或常驻守护进程的校园登录态、雨课堂会话与协议栈，不在插件侧保存任何校园密码或 Cookie。接入后可在 ShiritaiBot 中使用 22 个零模型消耗的 `/onethu` 快捷指令、180+ 校园服务的自然语言工具调用，以及基于主动性引擎（Proactive Engine）的截止与公告巡检。

## 安装与准备

运行环境要求：ShiritaiBot `>= 0.4` 与本机已安装的 **OneTHU CLI**（无需额外 Python 依赖）。

### 1. 准备 OneTHU CLI

按本机环境三选一：

- **已安装 OneTHU 桌面端（0.11.4+）**：在应用内「我的 → OH / OneTHU Harness → OneTHU CLI」一键安装并开启外部 CLI 授权，自动共享现有桌面登录态。
- **本机已有 Node.js（20.19+ / 22+）**：从 [OneTHU Releases](https://github.com/smartThise/OneTHU/releases/latest) 下载轻量 `onethu-cli-*.tgz`（约 5 MB），全局安装即可：
  ```bash
  npm install -g ./onethu-cli-*.tgz
  onethu auth login
  onethu daemon start
  ```
- **无桌面端且无 Node.js**：从 [OneTHU Releases](https://github.com/smartThise/OneTHU/releases/latest)（或[清华云盘镜像](https://cloud.tsinghua.edu.cn/d/56f78a2a0b144a6ab737/)）下载对应平台的 `OneTHU-CLI_*.zip`（约 37–40 MB，内置 Node 运行时），解压后执行：
  ```bash
  ./onethu auth login      # Windows 使用 .\onethu.cmd
  ./onethu daemon start
  ```

插件默认会依次查找 `PATH`、macOS 的 `~/.local/bin/onethu` 及 Windows 的 `%LOCALAPPDATA%\OneTHU\bin\onethu.cmd`；若放在自定义目录，在插件配置的 `cli_path` 中填写绝对路径即可。

### 2. 安装插件

在 ShiritaiBot 管理后台打开「设置 → 插件与扩展」，从插件市场安装 `srtb_plugin_onethu`，或填写仓库地址 `https://github.com/smartThise/srtb_plugin_onethu` 安装并启用。

启用后，在主人私聊或 WebUI 发送 `/onethu doctor` 即可核对 CLI 路径、连接模式与校园账号状态。

## 快捷指令

全部指令仅限主人私聊 / WebUI 使用，直接查询本机 OneTHU，不消耗模型 Token。

| 分类 | 指令 | 说明 |
| --- | --- | --- |
| 状态与自检 | `/onethu doctor` | 检查 CLI 路径、连接与登录态 |
| | `/onethu status` | 查看当前连接与会话信息 |
| | `/onethu digest` | 汇总近期截止、日程、校园卡与电费 |
| | `/onethu poll` | 手动触发一次主动巡检 |
| 学习与考试 | `/onethu ddl` | 近期截止事项 |
| | `/onethu courses` | 当前学期网络学堂课程 |
| | `/onethu hw [课程关键词]` | 网络学堂未交或指定课程作业 |
| | `/onethu notices [课程关键词]` | 网络学堂课程公告 |
| | `/onethu ykt [天数]` | 雨课堂近期作业 |
| | `/onethu schedule [天数]` | 未来 N 天课表（默认 7 天） |
| | `/onethu agenda [开始] [结束]` | 合并日程（默认今天起 14 天） |
| | `/onethu exams` | 考试安排 |
| | `/onethu report` | 成绩单摘要 |
| 生活与校园 | `/onethu card` | 校园卡余额与近 7 天流水 |
| | `/onethu dorm` | 宿舍电费余额 |
| | `/onethu net` | 校园网余额与在线设备数 |
| | `/onethu lib` | 图书馆预约记录 |
| | `/onethu room [教学楼] [周次]` | 教学楼列表或空教室状态 |
| | `/onethu mail [关键词]` | 清华邮箱最新邮件或搜索 |
| | `/onethu news [关键词]` | 清华新闻或搜索 |
| 通用只读 | `/onethu ops [命名空间]` | 浏览可用只读操作目录 |
| | `/onethu call <操作> [JSON数组]` | 直调任意只读操作（如 `/onethu call info.schoolCalendar`） |

## LLM 工具与权限

| 工具名 | 风险等级 | 说明 |
| --- | --- | --- |
| `onethu_status` | `sensitive` | 查询 CLI 与校园账号状态 |
| `onethu_campus_digest` | `sensitive` | 汇总近期截止、日程、校园卡与电费 |
| `onethu_commands` | `sensitive` | 按命名空间列出可用校园操作 |
| `onethu_schema` | `sensitive` | 查看操作的参数 JSON Schema |
| `onethu_query` | `sensitive` | 调用只读操作（严格校验 `mutation === false`） |
| `onethu_mutate` | `dangerous` | 默认关闭；配置 `allow_mutations` 后启用受控写操作 |

按 ShiritaiBot 插件规范，调用外部 CLI 的工具至少声明为 `sensitive`；在默认「平衡」预设下由自动审批模型处理，也可通过 `/tools onethu_query allow` 或管理后台按需设为免问。

## 安全边界与许可

- **安全边界**：所有工具与指令仅限主人私聊 / WebUI；只读校验采用 fail-closed（仅放行显式 `mutation === false`）；返回给模型及主动性引擎的外部校园内容均附带 `trust: "untrusted_external_data"` 边界标记；代码层拦截 `library.book`、`libroom.book`、`kongjian.book`、`venue.jump` 等自动预约操作及 `auth/config/daemon/plugins/im/agent` 本机控制命名空间；后台巡检间隔下限 300 秒。
- **开源许可**：本插件不含 OneTHU 源代码，采用 **GNU AGPL-3.0**（见 [LICENSE](LICENSE)）以兼容 ShiritaiBot；本机另行安装的 OneTHU 客户端与 CLI 遵循 [OneTHU 非商业许可](https://github.com/smartThise/OneTHU/blob/dev3/LICENSE)，禁止商业用途及滥用清华大学信息服务。上游致谢与声明见 [NOTICE](NOTICE)。
