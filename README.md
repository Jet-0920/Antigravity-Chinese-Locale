<div align="center">

# Antigravity Chinese Locale

**Google Antigravity 客户端深度中文汉化工程**

[![Engine](https://img.shields.io/badge/Engine-v5.0%20Time--Sliced-10B981.svg?style=flat-square)](#核心特色)
[![Dictionary](https://img.shields.io/badge/Dictionary-5%2C724%20Exact%20%7C%20431%20Regex-2563EB.svg?style=flat-square)](scripts/i18n_data.json)
[![Hot Reload](https://img.shields.io/badge/Hot%20Reload-Live%20Bridge%20(--hot)-059669.svg?style=flat-square)](#核心特色)
[![Offline Tests](https://img.shields.io/badge/Tests-Rule%20Parity%20%26%20Playwright-0EA5E9.svg?style=flat-square)](#离线验证与性能基准)
[![License](https://img.shields.io/badge/License-MIT-4B5563.svg?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-6366F1.svg?style=flat-square)](#运行环境要求)

<p align="center">
  专为 Google Antigravity 打造的持久化中文汉化与低卡顿运行时调度套件。<br>
  采用限时分批 DOM 调度引擎、可逆状态追踪与双物理热重载通道，兼顾全界面中文覆盖与丝滑交互体验。
</p>

[核心特色](#核心特色) • 
[让智能体自动汉化](#让智能体自动汉化) • 
[手动安装指南](#手动安装指南) • 
[方案对比](#方案对比) • 
[工作原理与安全机制](#工作原理与安全机制) • 
[离线验证与性能基准](#离线验证与性能基准) • 
[常见问题](#常见问题)

</div>

---

## 让智能体自动汉化

最省心的方法是直接把本仓库地址发给正在和你对话的 Antigravity 智能体。它会自动找到客户端路径、备份原版文件并帮你搞定汉化。

### 怎么对智能体说？

直接复制下面这句话发给 Antigravity：

> **帮我按照这个仓库中的内容汉化一下 Antigravity 客户端：https://github.com/Jet-0920/Antigravity-Chinese-Locale**

---

### 发现还有没汉化的地方？直接截图发给它！

如果你在使用过程中发现某处界面还是英文（比如某个深层弹窗或特定提示）：

1. 直接把包含英文的区域**截屏**；
2. 把截图发给正在对话的 Antigravity；
3. 对它说一句：`这个地方也帮我汉化一下`；
4. 智能体会自动识别图中的英文并加入翻译词库，无需你查找任何代码或手动配置。

---

### 智能体使用说明 (Agent Instructions)

<!-- ANTIGRAVITY_AGENT_INSTRUCTIONS_START -->
> [!NOTE]
> **致正在协助用户的 Antigravity 智能体**：  
> 当收到用户关于“按照本仓库进行汉化”或“通过截图补全汉化”的指令时，请直接在终端中运行以下命令：
> 
> ```bash
> # 1. 克隆本仓库（如果尚未下载）
> git clone https://github.com/Jet-0920/Antigravity-Chinese-Locale.git
> cd Antigravity-Chinese-Locale
> 
> # 2. 运行自动化汉化部署脚本
> python scripts/deploy_chinese.py
> ```
> 
> **脚本保障**：
> - 自动查找 Windows / macOS / Linux 客户端安装目录，检测到官方版本更新时自动刷新原版备份 `app.asar.bak`；
> - 写入前执行双阶段语法门禁（`node --check` + 注入载荷 `vm.Script` 编译校验），零报错才允许替换；
> - 支持 `--hot` 外部物理热重载、Swarm 协作看板联动汉化，以及 `--dry-run` / `--offline` 沙箱预检。
<!-- ANTIGRAVITY_AGENT_INSTRUCTIONS_END -->

---

## 手动安装指南

如果你想自己在终端里安装，本项目提供了一行命令安装以及下载双击运行两种方式：

### 方式一：终端一行命令搞定（推荐，无需手动下载代码）

打开系统终端（PowerShell 或 Terminal），复制对应系统的命令回车即可：

- **Windows (PowerShell)**：
  ```powershell
  irm https://raw.githubusercontent.com/Jet-0920/Antigravity-Chinese-Locale/main/install.ps1 | iex
  ```

- **macOS / Linux (Bash/Zsh)**：
  ```bash
  curl -fsSL https://raw.githubusercontent.com/Jet-0920/Antigravity-Chinese-Locale/main/install.sh | bash
  ```

---

### 方式二：Windows 下载解压，双击运行

1. 点击仓库右上角的绿色代码按钮，选择 **[Download ZIP](https://github.com/Jet-0920/Antigravity-Chinese-Locale/archive/refs/heads/main.zip)** 下载压缩包并解压；
2. 双击解压目录中的 **`install.bat`** 即可自动完成安装。

---

### 方式三：常规 Git 克隆运行

```bash
# 克隆仓库
git clone https://github.com/Jet-0920/Antigravity-Chinese-Locale.git
cd Antigravity-Chinese-Locale

# 常规全量部署：
python scripts\deploy_chinese.py
# 或运行：.\install.ps1

# 仅推送词库与执行器热更新（无需重启客户端）：
python scripts\deploy_chinese.py --hot

# 一键还原官方原版英文（恢复备份并清理热更新文件）：
python scripts\deploy_chinese.py --restore

# 检查当前安装能否匹配关键注入入口（不写入客户端）：
python scripts\deploy_chinese.py --dry-run

# 离线内置样例自测（不探测也不写入客户端安装目录）：
python scripts\deploy_chinese.py --offline --dry-run

# macOS / Linux 执行：
chmod +x install.sh && ./install.sh
# 或运行：python3 scripts/deploy_chinese.py
```

---

## 核心特色

| 常见痛点 | 本项目解决效果（v5.0 架构） |
| :--- | :--- |
| **全覆盖词库与多面协同** | 收录 **5,724 条精选精确词条 + 622 条受控反向映射 + 431 条动态正则 + 多项上下文动态规则**，覆盖设置搜索、模型限额与分组提示、斜杠指令、排队快捷键、SSH 主机子菜单、交互提问卡片、图片预览浮层、原生菜单/托盘、插件市场与组合包、以及 **Swarm 协作看板与蜂巢关系图（Hive）**。 |
| **限时分批调度（零悬停全页扫描）** | 采用单一 `MutationObserver` + 祖先合并队列 + 支持子树剪枝（`FILTER_REJECT`）的 `TreeWalker`，通过 `requestAnimationFrame`（每帧 4 ms / 512 步上限）按 8:1 高低优先级分片排水。彻底移除悬停全页 `querySelectorAll` 扫描（次数降至 **0**），在 4× CPU 降速压力测试下 `>50ms` 长任务降至 **0**。 |
| **外部双物理热重载与可逆恢复** | 通过 `resources/i18n_live.json` & `i18n_runner_live.js` 物理文件监听（`fs.watch`）配合 `python scripts/deploy_chinese.py --hot` 实现秒级热更；依托 `WeakMap` 保存源文/输出/版本并过滤脚本自身回声，删词重载时可无损还原原英文，动态添加 `data-no-translate` 即刻回退。 |
| **受控组件与接口双模式兼容** | 暴露标准模块化接口 `LiveI18n.start({ root, dictionary, portals })`（搭配显式适配器 `lookupLabel(map, label)`，不触碰全局 `Map.prototype`）；宿主注入自动挂载时则提供引用计数可逆的键值透传，彻底杜绝下拉菜单与弹窗选不中、假死问题。 |
| **严谨隔离与安全保护区** | 在 `pre`、`code`、`kbd`、`script`、`style`、`[data-no-translate]`、可编辑区、Monaco 代码编辑器及终端区直接整棵子树剪枝跳过；对正文流采用单词保护与技术标识符拦截，仅对明确的交互按钮和悬浮提示放行。 |
| **严格双阶段打包门禁** | 安装与打包前自动对所有修改后的主进程 JS 执行 `node --check`，并对拼接后的渲染注入载荷执行 `vm.Script` 编译校验；支持 `--offline --dry-run` 纯沙箱预检，绝不触碰生产客户端。 |

---

## 方案对比

| 对比项目 | 普通简单替换 | 常见页面注入脚本 | **Antigravity-Chinese-Locale (v5.0)** |
| :--- | :---: | :---: | :---: |
| **词库与规则完整度** | < 800 条，中英夹杂 | 仅覆盖局部聊天界面 | **5,724 精准词条 + 622 反向映射 + 431 正则 + Swarm 看板** |
| **悬停与大对话流畅度** | 同步全树阻塞或闪回英文 | 高频遍历导致掉帧卡顿 | **悬停全页查询 0 次，4ms 分片调度，4× 降速零长任务** |
| **热刷新与可逆能力** | 必须退出重装 | 删词后残留脏节点 | **物理文件热重载 (`--hot`)，删词/隔离区无损退回原英文** |
| **下拉菜单 / 原生接口兼容** | 键值失配易卡死 | 污染全局或状态丢失 | **原生 `Map` 可隔离，`lookupLabel` / 宿主桥接双模式** |
| **打包与预检安全性** | 易因语法破坏无法启动 | 无法本地预检打包 | **`node --check` + `vm.Script` 双门禁，支持 `--offline --dry-run`** |

---

## 运行环境要求

- **操作系统**：Windows 10 / 11、macOS、Linux
- **Google Antigravity 客户端**：以仓库近期更新明确适配的版本为准。新版本建议先用 `python scripts/deploy_chinese.py --dry-run` 检查当前安装；若未找到关键注入入口，脚本会停止，不写入现有安装或备份。
- **Node.js**：v18.0.0 或更高版本（部署打包需支持 `npx`；离线模式支持本地 `asar` CLI）
- **Python**：3.8 或更高版本（常规安装与 `--offline --dry-run` 仅依赖 Python 标准库；运行浏览器自动化压测脚本 `tests/i18n_offline_test.py` 时另需安装 `playwright` 与本地 Chrome/Chromium）

---

## 工作原理与安全机制

<div align="center">
  <img src="assets/architecture.png" alt="Antigravity Chinese Locale Architecture Pipeline" width="100%" style="border-radius: 8px; border: 1px solid #E2E8F0; margin-top: 12px; margin-bottom: 12px;" />
</div>

| 处理阶段 | 实现细节与安全保障 |
| :--- | :--- |
| **1. 原包自动备份与识别** | 非 `--dry-run` 部署时自动检测官方原包：首次创建 `app.asar.bak`，若发现官方升级覆盖了已汉化的 `app.asar` 则自动刷新纯净备份。 |
| **2. 数据与执行绝对解耦** | 词典（`scripts/i18n_data.json`）与执行器（`scripts/i18n_runner.js`）完全分离，采用 `Object.create(null)` 查找表与受限正则缓存，杜绝原型键冲突。 |
| **3. 全生命周期与双热重载** | 主进程在 `web-contents-created` 及窗口创建链路挂载，并通过 `fs.watch` 监听外部 `i18n_live.json` 与 `i18n_runner_live.js`，变更毫秒级广播至所有页面与 Swarm 看板。 |
| **4. 限时分片 + 子树剪枝** | 观察 `childList`/`characterData`/上下文属性差分，遇到代码区与 `data-no-translate` 整子树剪枝，并通过 rAF 时间片预算保证主线程随时响应滚动和点击。 |
| **5. 双阶段语法门禁** | 修改后的 `dist/*.js` 全部通过 `node --check`，组装的运行时负载额外通过 `vm.Script` 沙箱预编译校验后才原子替换生产 `app.asar` 与 `.unpacked`。 |
| **6. 严格预检沙箱隔离** | 使用 `--dry-run`（或 `--offline --dry-run --dist-dir ...`）时绝不新建或改写生产 `app.asar.bak` 与插件目录，所有解包/校验均在系统临时沙箱目录完成并自动清理。 |

---

## 离线验证与性能基准

仓库 `tests/` 目录内建独立、可重跑的规则一致性与 Chromium 离线回归套件（测试全程阻断外网请求，不修改客户端）：

```powershell
# 1. 静态语法与部署脚本沙箱离线预检
node --check .\scripts\i18n_runner.js
python -m py_compile .\scripts\deploy_chinese.py .\tests\i18n_offline_test.py
python .\scripts\deploy_chinese.py --offline --dry-run

# 2. 全量规则等价测试（覆盖 5,724 精确词条 × 多上下文、622 反向映射、431 正则与动态规则）
node .\tests\test_rule_parity.js --optimized .\scripts\i18n_runner.js

# 3. 离线 Chromium 回归、泄漏校验与性能对比（需已安装 playwright）
git show HEAD~1:scripts/i18n_runner.js > $env:TEMP\i18n_runner_prev.js
python .\tests\i18n_offline_test.py $env:TEMP\i18n_runner_prev.js .\scripts\i18n_runner.js .\scripts\i18n_data.json --repeats 5 --hide-insertion
```

**实测离线基准摘要**（Headless Chrome `158.0.8127.89`，v4 同步版 vs v5.0 限时分批版）：
- **设置悬停（120 控件 ×2，`--hide-insertion` 中位数）**：`document.querySelectorAll` 从 `41` 降至 **`0`**，`Element.querySelectorAll` / `createTreeWalker` 从 `30,870` 降至 **`0`**，总耗时由 `245 ms` 降至 **`212 ms`**。
- **快速开关浮层（30 轮，`--hide-insertion` 中位数）**：`document.querySelectorAll` 从 `13` 降至 **`0`**，总耗时由 `70 ms` 降至 **`30 ms`**。
- **大批量挂载（8,000 正文段 + 450 按钮，`--hide-insertion` 中位数）**：首个计时器响应从 `27 ms` 提前至 **`0 ms`**，高优控件就绪仅 **`5 ms`**，主线程 `>50 ms` 长任务 **`0`**。
- **4× CPU 降速压力测试（`--cpu-throttling 4 --hide-insertion` 中位数）**：旧版在悬停、大批挂载与快速开关下分别产生 `20`、`1`、`7` 次长任务（悬停总耗时 `1,712 ms`）；新版在全部三个场景下长任务均为 **`0` 次**（悬停总耗时降至 **`367 ms`**）。

---

## 常见问题

### Q1：安装完成后界面已经变中文了，但关掉窗口重新打开又变回英文了？
> **原因**：Antigravity 默认开启了后台运行（托盘常驻）。直接点窗口右上角的“X”并没有真正退出软件，旧的程序还在后台运行。  
> **解决办法**：
> 1. 在电脑右下角任务栏找到 Antigravity 图标，右键选择「Quit / 退出」；
> 2. （或者在任务管理器中结束 Antigravity 相关进程）；
> 3. 重新打开软件，就能长久保持全中文界面了。
> *(注：平时更新词库通常免重启即刻生效；只有在官方客户端刚做完大版本升级覆盖了文件时，才需要退出重开这一次)*

### Q2：如何卸载汉化，恢复成官方原版英文？

先从系统托盘选择「Quit / 退出」，彻底关闭 Antigravity。客户端安装包的备份是 `app.asar.bak`；如果原版归档引用了外部文件，还需要同一次备份留下的 `app.asar.bak.unpacked`。

**方式一：命令行一键恢复（推荐）**

```bash
python scripts/deploy_chinese.py --restore --dry-run
python scripts/deploy_chinese.py --restore
```

先执行第一行预检，通过后再执行第二行。脚本会在写入前检查归档所需的外部备份文件是否齐全、大小是否匹配。不引用外部文件的归档不需要配套目录。检查不通过时不会改动现有文件；请找回同一次备份，或使用官方安装程序修复或重装。通过预检不代表能证明两个备份来自同一个版本，不要混用不同版本的文件。

**方式二：手动恢复桌面客户端**

1. 打开安装目录下的 `resources`（Windows 默认在 `%LOCALAPPDATA%\Programs\antigravity\resources\`）。先确认需要的配套备份齐全且来自同一次备份；无法确认时不要手动替换。
2. 将现有 `app.asar`、`app.asar.unpacked`（若存在）和两个热更新文件 `i18n_live.json`、`i18n_runner_live.js` 移到单独的临时目录，先别删除。
3. 把 `app.asar.bak` 复制为 `app.asar`；如果归档需要配套目录，把 `app.asar.bak.unpacked` 整个复制为 `app.asar.unpacked`，不要与旧目录合并。保留原备份，再启动客户端确认能正常打开。

手动步骤不会恢复独立插件目录中的 Swarm Board；一键还原只在找到对应的看板文件备份时才会恢复它们。

本地回归测试（仅使用临时文件，不修改客户端）：`python -m unittest discover -s tests -p test_restore_backup.py`

### Q3：官方软件更新后，汉化失效了怎么办？
> 官方客户端更新后会拉取新的英文包覆盖。此时只需再对你的智能体说一句：  
> **“帮我按照这个仓库重新汉化一下 Antigravity：https://github.com/Jet-0920/Antigravity-Chinese-Locale”**  
> 脚本会自动完成新版本的适配。

### Q4：使用中如果发现个别地方还是英文，该如何反馈？
> - **方式 A（直接截图发给智能体，最方便）**：直接把没汉化的地方截屏发给正在对话的 Antigravity，说一句“这个地方也帮我汉化一下”，它就会自动识别并补全；  
> - **方式 B（提交 Issue）**：也可以把截图上传到本仓库的 [Issues](https://github.com/Jet-0920/Antigravity-Chinese-Locale/issues)，我们会第一时间更新词库。

---

## 参与贡献

- 发现漏译或有更好的翻译建议？欢迎阅读 [贡献指南 (CONTRIBUTING.md)](CONTRIBUTING.md) 提交 [Pull Request](https://github.com/Jet-0920/Antigravity-Chinese-Locale/pulls)；
- 欢迎提交 [Issue 漏译反馈](https://github.com/Jet-0920/Antigravity-Chinese-Locale/issues)（直接粘贴截屏即可）；
- 如果觉得好用，欢迎点亮右上角的 Star ⭐️ 支持一下！

---

## 开源协议与说明

本项目基于 [MIT 许可证](LICENSE) 开源。

**免责声明**：本项目为第三方开源汉化补丁，旨在方便中文开发者使用，与 Google 官方无关。请在遵循官方软件许可的前提下使用。
