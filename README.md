<div align="center">

<img src="assets/banner.svg" alt="OneTHU × ShiritaiBot" width="760">

**v0.2.2 · Plugin API v2**

[OneTHU 主仓库](https://github.com/smartThise/OneTHU) · [下载 OneTHU / CLI](https://github.com/smartThise/OneTHU/releases/latest) · [OneTHU CLI 文档](https://github.com/smartThise/OneTHU/blob/dev3/docs/onethu-cli.md) · [ShiritaiBot](https://github.com/ShiritaiBot-Devs/ShiritaiBot)

</div>

面向 [ShiritaiBot](https://github.com/ShiritaiBot-Devs/ShiritaiBot)（Plugin API v2）的 **OneTHU 清华校园助手** 插件：把清华网络学堂、雨课堂、课表、截止事项、成绩、空教室、图书馆查询、校园卡、电费、日程、邮箱、云盘、GitLab 等 **180+ 校园服务** 接入你的 ShiritaiBot，支持自然语言工具调用、22 个零 Token 快捷指令与主动性引擎（Proactive Engine）定时巡检。

---

## 为什么需要配合 OneTHU CLI？（而不是把协议塞进插件里）

很多同学第一次装会问：「为什么不能只装这一个 Python 插件，还要装 OneTHU CLI？」原因有三点：

1. **免在机器人里存清华账号密码，直接复用桌面端登录态**：OneTHU 桌面端已经完成了统一认证 2FA、雨课堂扫码与云盘授权；装好 OneTHU CLI 后，本插件直接复用本机已登录会话，**ShiritaiBot 与插件全程不接触、不保存你的校园密码或原始 Cookie**。
2. **一次更新，全校园 180+ 接口同步可用**：清华各系统接口与防风控设备指纹由 OneTHU 统一维护；你只需要保持 OneTHU 更新，本插件无需改代码就能自动发现新接口。
3. **跨平台免环境折腾 + 许可合规**：OneTHU CLI 独立发布包**内置 Node 运行时**（无需单独装 Node），同时让本插件可以保持纯 Python、零第三方依赖、完全符合 ShiritaiBot 的 AGPL-3.0 规范。

> 插件会自动扫描 `PATH` 以及 macOS（`~/.local/bin/onethu`）/ Windows（`%LOCALAPPDATA%\OneTHU\bin\onethu.cmd`）默认安装路径，装完即可识别，装完后在私聊发送 **`/onethu doctor`** 即可一键自检。

---

## 快速上手（2 选 1）

### 路线 A：你已经装了 OneTHU 桌面端（推荐，30 秒搞定）

1. 打开 **OneTHU 桌面端**（0.11.4+），进入 **「我的 → OH / OneTHU Harness → OneTHU CLI」**，点击 **一键安装** 并开启 **外部 CLI 服务授权**。
2. 在 ShiritaiBot 管理后台「设置 → 插件与扩展 → 插件市场」安装并启用 **`srtb_plugin_onethu`**（保持默认配置 `cli_path = onethu`、`connection_mode = auto` 即可）。
3. 在主人私聊或 WebUI 发送 **`/onethu doctor`**，看到 `🎉 已就绪` 就能直接用了！

### 路线 B：无桌面端 / 纯命令行服务器（2 分钟搞定）

1. 前往 [OneTHU Releases](https://github.com/smartThise/OneTHU/releases/latest)（或 [清华云盘镜像](https://cloud.tsinghua.edu.cn/d/56f78a2a0b144a6ab737/)）下载对应平台的独立压缩包：
   - macOS：`OneTHU-CLI_*_darwin_arm64.zip`
   - Windows：`OneTHU-CLI_*_win32_x64.zip`
   > 压缩包已自带校验过的 Node 运行时，**不需要预先安装 Node.js**。
2. 解压后在终端执行一次登录并启动常驻进程：
   ```bash
   # macOS（Windows 请用 .\onethu.cmd）
   ./onethu auth login
   ./onethu daemon start
   ```
3. 在 ShiritaiBot 插件配置里：
   - 若已放到 `~/.local/bin/onethu`（macOS）或 `%LOCALAPPDATA%\OneTHU\bin\onethu.cmd`（Windows），保持默认 `cli_path = onethu` 即可；
   - 否则把 `cli_path` 填成解压后 `onethu` / `onethu.cmd` 的绝对路径。
4. 在主人私聊发送 **`/onethu doctor`** 验证通过即可使用。

---

## 快捷指令与 LLM 工具一览

### 1. 快捷指令（22 个，仅主人私聊，零 LLM Token 消耗）

| 分类 | 指令 | 说明 |
| --- | --- | --- |
| 自检与总览 | `/onethu doctor` | 一键自检 CLI 路径、连接与登录态并给出排障指引 |
| | `/onethu status` | 查看 OneTHU CLI 连接与登录状态 |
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
| 万能只读直调 | `/onethu ops [命名空间]` | 浏览全部 100+ 可用只读操作目录 |
| | `/onethu call <操作> [JSON数组]` | 直调任意 OneTHU 只读操作（如 `/onethu call info.schoolCalendar`） |

### 2. LLM 工具（自然语言对话自动调用）

直接跟机器人说「帮我看看这周有哪些快截止的作业」「查一下六教空教室」「总结一下最近两封老师发的邮件」即可触发：

| 工具名 | 风险等级 | 说明 |
| --- | --- | --- |
| `onethu_status` | `sensitive` | 查询 CLI / 守护进程 / 校园账号会话状态 |
| `onethu_campus_digest` | `sensitive` | 一键汇总近期截止、日程、校园卡与宿舍电费（带不可信数据标记） |
| `onethu_commands` | `sensitive` | 按命名空间检索可用校园操作 |
| `onethu_schema` | `sensitive` | 查看任意操作的精确参数 JSON Schema |
| `onethu_query` | `sensitive` | 调用任意只读操作（fail-closed 拦截写操作，带不可信数据标记） |
| `onethu_mutate` | `dangerous` | 默认关闭；开启后执行受控写操作（禁止自动预约） |

---

## 常见问题（FAQ）

**Q：为什么自然语言查课表/作业时机器人提示要审批？怎么改成免确认？**
因为本插件通过本机子进程调用 `onethu` CLI，按 ShiritaiBot 插件市场安全规范，只读 CLI 工具须声明为 `sensitive`。在 ShiritaiBot 默认「平衡」预设下它会由自动审批模型放行；如果你希望彻底免问，只需在私聊执行一次 `/tools onethu_query allow`（或在管理后台「设置 → 工具与权限 → 工具权限」将 `onethu_*` 只读工具设为「无需审批」）。

**Q：安装了 OneTHU CLI，但 `/onethu doctor` 提示找不到？**
先确认 OneTHU 桌面端里已点过一键安装；如果安装在自定义目录，在插件设置里的 `cli_path` 填入完整绝对路径（如 `/Users/你的用户名/.local/bin/onethu` 或 `C:\Users\你的用户名\AppData\Local\OneTHU\bin\onethu.cmd`）并保存重载即可。

**Q：怎么开启作业/公告自动主动提醒？**
在插件设置中展开「主动事件轮询（Proactive Engine）」，勾选开启并选择要监控的来源（默认监控 `info.deadlines`，轮询间隔最低 300 秒）。首次运行仅建立基线不会刷屏，之后有新作业、新公告或临近截止时会自动送入 ShiritaiBot 主动性引擎分诊提醒。

---

## 安全与许可说明

- **隐私与安全边界**：所有工具与指令仅限主人私聊 / WebUI；只读校验采用 fail-closed（仅放行显式 `mutation === false`）；返回给模型与主动性引擎的外部校园数据均附加 `trust: "untrusted_external_data"` 边界提示；代码层禁止调用 `library.book`、`libroom.book`、`kongjian.book`、`venue.jump` 等自动预约操作及 `auth/config/daemon/plugins/im/agent` 本机控制命名空间。
- **插件代码许可**：本插件运行于 ShiritaiBot 进程内并导入 `shiritaibot.api`，采用净室子进程桥接实现，不含 OneTHU 主仓源代码，采用 **GNU AGPL-3.0** 许可（见 [LICENSE](LICENSE)）。
- **OneTHU 运行时许可**：用户另行安装的 OneTHU 客户端与 `onethu` CLI 遵循 [OneTHU 非商业许可](https://github.com/smartThise/OneTHU/blob/dev3/LICENSE)，禁止商业用途及任何攻击、滥用清华大学信息服务的行为。
- 详细归属与上游致谢见 [NOTICE](NOTICE)。OneTHU 与本插件均为非官方项目，与清华大学无隶属或授权关系。
