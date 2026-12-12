---
name: Chinesizing
description: Electron 桌面端软件深度汉化、解包逆向、防崩溃与防卡死全流程工程规范。用于对 Electron / React 桌面应用进行界面国际化、安全打包部署、DOM 监听死循环规避、UI 组件键值反向透传与自动化门禁自检。
---

# Electron 桌面端软件深度汉化与防卡死工程规范

本技能整合了在 Electron 架构客户端（尤其是基于 React、Base UI、Monaco Editor 构建的现代复杂桌面应用）中进行**解包逆向、动态 DOM 汉化、架构解耦、防主进程崩溃、防渲染层死循环卡死与受控组件键值透传**的完整规章制度与生产级教训总结。

---

## 核心设计哲学 (Core Principles)

1. **数据与执行逻辑绝对解耦**：
   - 严禁将翻译字典以 JS 字符串字面量（特别是 ES6 反引号模板字符串 `` `...` ``）硬编码在执行逻辑中；
   - 翻译文本必须独立存储为标准的 `i18n_data.json`；
   - 渲染层脚本（`i18n_runner.js`）与主进程挂载脚本（`utils.js`）必须是独立的、零反引号嵌套冲突的静态文件。
2. **主进程全局生命周期守卫（Full Lifecycle Hook）**：
   - 严禁仅在初始窗口的 `dom-ready` 单点挂载注入逻辑；
   - 必须通过 `app.on('web-contents-created')` 建立全生命周期拦截网，对所有现有窗口、新建窗口、子窗口、F5 刷新、页面重载进行 100% 自动派发注入；
   - 即使渲染层脚本出错，主进程也绝不抛错，保证客户端始终能够稳定拉起。
3. **严格门禁（Gatekeeper）先行**：
   - 任何修改在写入生产封包（`app.asar`）前，必须 100% 自动通过 `node --check` 语法分析；
   - 必须在沙箱临时目录中执行“打包 ➔ 解包 ➔ 再次校验”闭环，验证通过后才执行原子替换。
4. **受控组件状态生命线保护**：
   - 汉化不能只停留在“把英文改成中文”，必须深入组件库（Base UI、Radix UI 等）的受控机制，保障数据流与事件流的双向一致性。
5. **SPA 响应式文本自愈机制**：
   - 现代 SPA 单页应用中组件和文本多为异步加载与路由复用，执行器必须具备动态值比对与渐进式重译能力，绝不采用永久性阻断标记。

---

## 惨痛教训与避坑红线 (Lessons Learned & Anti-Patterns)

### 🔴 教训一：反引号嵌套导致主进程 SyntaxError 启动崩溃
- **故障现象**：客户端启动弹窗报错 `SyntaxError: Unexpected identifier`，主进程树崩溃退出。
- **根本原因**：
  在拼接注入脚本时，外层使用了反引号模板字符串 `` `...` ``，而内层在处理动态文本（如 `` `查看 ${num} 项明细` ``）时同样使用了未转义的反引号。内层反引号导致外层字符串提前闭合，其后的中文关键字暴露为非法裸 Token，造成 JS 引擎语法解析致命错误。
- **规章死线**：
  1. **严禁在代码生成脚本中多层嵌套反引号**；
  2. 字符串拼接一律退回安全的 ES5 单引号/双引号加号拼接（`"查看 " + num + " 项明细"`）；
  3. 所有打包流水线必须强插 `node --check` 门禁，语法报错即刻终止打包。

---

### 🔴 教训二：无节制的同步全树扫描与未加回声过滤的 `characterData` 监听导致渲染卡死
- **故障现象**：用户在系统设置中点击下拉选项或悬停浮层时，主线程产生大量长任务，CPU 占用率飙升甚至无响应。
- **根本原因**：
  1. 悬停/点击触发全页 `document.querySelectorAll` + `createTreeWalker` 同步遍历，单帧阻塞超过 `50 ms`；
  2. `MutationObserver` 开启 `characterData: true` 后，修改 `textNode.nodeValue` 产生的新变更加重微任务回调，若未识别“自身写入回声”且未加时限分片，极易造成无限自我触发或主线程长时间锁死。
- **v5.0 架构规范**：
  1. **采用祖先合并队列 + `requestAnimationFrame` 时间片分批排水**：限制每帧预算（如 `4 ms / 512 步`），并区分高/低优先级队列（交互控件优先，长文档流延后）；
  2. **监听范围严格克制，杜绝悬停全页扫描**：观察器仅监听 `{ childList: true, characterData: true, attributes: true, attributeFilter: [...], subtree: true }`，结合 `WeakMap` 记录源文/译文/字典版本来过滤自身写回回声，彻底消除自我递归；
  3. **代码与正文隔离区整棵剪枝**：在 `TreeWalker` 中对 `PRE`、`CODE`、`KBD`、`SCRIPT`、`STYLE`、`[data-no-translate]`、`contenteditable`、Monaco 及终端区直接返回 `FILTER_REJECT` 剪枝跳过。

---

### 🔴 教训三：有害的 `WeakSet` 导致 SPA 路由切换与异步文本永久变回英文（重大反模式！）
- **故障现象**：界面初次打开部分文本未翻译，或者在单页路由（SPA）切换页面、展开二级列表后，原本应该汉化的文本依然保持英文，刷新后又失效。
- **根本原因**：
  原执行器盲目使用 `translatedNodes = new WeakSet()`，在初次扫描时将未完成异步数据绑定的节点（或占位符节点）直接标记为“已处理”。当 React 异步填充真实数据、或者在 SPA 内部复用该 DOM TextNode 时，由于 `translatedNodes.has(node)` 返回 `true`，后续所有的重译请求被直接静默拦截！
- **规章死线**：
  1. **严禁使用节点引用级的 `WeakSet` 永久黑名单**！
  2. **采用“纯值比对法”（Value Matching）**：
     ```javascript
     function translateTextNode(textNode) {
         if (!textNode || textNode.nodeType !== 3) return;
         var val = textNode.nodeValue;
         if (!val || !val.trim()) return;
         if (isInsideExcluded(textNode)) return;

         var translated = getTranslatedText(val);
         // 仅当查找到翻译且值不相同时才赋值
         if (translated !== null && translated !== val) {
             textNode.nodeValue = translated;
         }
     }
     ```
     - 当文本是英文时，精准命中并替换为中文；
     - 当文本已被替换为中文后，`getTranslatedText(val)` 查不到对应英文键，返回 `null`，**绝不发生二次修改，0% 递归风险**；
     - 当 React 在路由切换时赋上新的英文文本，由于没有 `WeakSet` 阻断，系统能**毫秒级自愈并重新汉化**！

---

### 🔴 教训四：组件库“英文键值映射”受控状态失配（Key Mismatch）
- **故障现象**：点击特定下拉选项（如“安全预设模式”、“成果审查策略”）后，选项不会被选中，弹窗无法关闭，背景遮罩阻断所有鼠标点击，界面呈现假死。
- **根本原因**：
  前端组件（如 Base UI `Select` 或自定义受控组件）在内部使用原生英文构建了选项查找表：
  ```javascript
  // 内部注册的原版 Map
  var p = new Map([
      ["Always Ask", "always"],
      ["Always Proceed", "turbo"]
  ]);
  // 选项变更回调
  onValueChange: r => { p.has(r) && e(p.get(r)) }
  ```
  当 DOM 文本被翻译为 `"自动继续"` 后，Base UI 会将展示文本作为值回传给 `onValueChange(r)`。由于 `p.has("自动继续")` 为 `false`，核心回调 `e(...)` 被静默拒绝，导致 React 状态未能提交，受控浮层陷入无法关闭的死锁。
- **规章死线**：
  1. **构建双向映射字典（`reverse_map`）**：
     必须同时收集所有受控选项的中文到英文映射关系；
  2. **在渲染层全局拦截 `Map.prototype.has` 与 `Map.prototype.get`（双向映射桥）**：
     ```javascript
     (function () {
         var REVERSE_MAP = data.reverse_map || {};
         if (!window.__antigravity_map_hooked) {
             window.__antigravity_map_hooked = true;
             var origHas = Map.prototype.has;
             var origGet = Map.prototype.get;

             Map.prototype.has = function (key) {
                 if (origHas.call(this, key)) return true;
                 var rev = window.__ANTIGRAVITY_REVERSE_MAP__ || REVERSE_MAP;
                 if (typeof key === "string" && rev[key]) {
                     return origHas.call(this, rev[key]);
                 }
                 return false;
             };

             Map.prototype.get = function (key) {
                 var val = origGet.call(this, key);
                 if (val !== undefined) return val;
                 var rev = window.__ANTIGRAVITY_REVERSE_MAP__ || REVERSE_MAP;
                 if (typeof key === "string" && rev[key]) {
                     return origGet.call(this, rev[key]);
                 }
                 return undefined;
             };
         }
     })();
     ```

---

### 🔴 教训五：系统托盘/后台守护导致主进程“假退出与旧内存锁死”（退出重开变回英文的元凶）
- **故障现象**：汉化并替换 `app.asar` 后，用户点击窗口右上角“X”关闭并重新从桌面打开，界面依然是旧版英文。
- **根本原因**：
  现代桌面应用普遍配置了“常驻托盘 / 后台运行”（如 `RUN_IN_BACKGROUND`）。
  当用户点击窗口右上角“X”时，Electron 仅仅销毁或隐藏了 BrowserWindow，主进程并未真正退出，常驻在系统托盘中。用户从桌面再次双击快捷方式时，触发了 `second-instance` 事件，新进程把信号传给旧主进程后退出。常驻的旧主进程从内存中拉起窗口，由于 Node.js 的 `require.cache` 依然保留在内存中，根本没有重新加载磁盘上新打入的 `app.asar`！
- **规章死线**：
  1. **部署时必须彻底清理后台残留进程**：
     必须指导用户通过托盘右键彻底选择“退出”，或结束所有残留进程后重新拉起；
  2. **支持外部双物理热更新与一键恢复**：
     日常词库与渲染脚本更新优先通过 `resources/i18n_live.json` & `i18n_runner_live.js`（`--hot`）秒级生效；若需回退官方原版英文，统一使用 `python scripts/deploy_chinese.py --restore` 成对还原 `app.asar.bak` 与 `app.asar.bak.unpacked`；
  3. **唤醒链路防御性补救**：
     在主进程的 `second-instance` 事件和 `showOrCreateWindow` 唤醒逻辑中，强制对唤醒的窗口执行一次补救式动态注入。

---

### 🔴 教训六：单点 `dom-ready` 注入脆弱性与全生命周期守卫缺失
- **故障现象**：用户在客户端内按 F5 刷新、窗口重载、或打开新窗口时，汉化完全失效变回英文。
- **根本原因**：
  注入脚本只在 `createWindow` 内部对 `win.webContents.on('dom-ready')` 单点绑定。在 SPA 架构中，初次 `dom-ready` 时 HTML 可能只是空白骨架屏，组件异步渲染；一旦用户刷新页面或客户端跳转，单点钩子无法覆盖新的生命周期。
- **规章死线**：
  1. **注册全局 WebContents 拦截器**：
     必须在 `app.whenReady()` 中注册：
     ```javascript
     app.on('web-contents-created', (_event, wc) => {
         wc.on('dom-ready', () => injectI18n(wc));
         wc.on('did-finish-load', () => injectI18n(wc));
         wc.on('did-navigate-in-page', () => injectI18n(wc));
     });
     ```
  2. **局部显式绑定双保险**：
     在 `createWindow` 内部依然保留对 `win.webContents` 的显式绑定，形成“全局守卫 + 局部显式”双保险，彻底覆盖新建、刷新、重载与子窗口。

---

### 🔴 教训七：嵌套内联标签（`<a>` / `<span>`）导致的文本节点切片（TextNode Fragmentation）失配
- **故障现象**：某句说明文本已录入词库，但界面上呈现半中半英（如 `Configure the browser subagent. It requires Google Chrome to be installed.`）。
- **根本原因**：
  当一个英文句子中间嵌套了超链接（如 `<a>Google Chrome</a>`）或 Badge 徽标时，浏览器 DOM 解析器会将该句子拆分为多个独立的 TextNode：
  - TextNode 1: `"Configure the browser subagent. It requires "`
  - Element: `<a>Google Chrome</a>`
  - TextNode 2: `" to be installed."`
  字典中的整句匹配规则永远无法匹配任何一个被截断的片段。
- **规章死线**：
  必须深入探查 DOM 树，将切片后的前后独立 TextNode 分别提取为精准词条进行配对翻译：
  - `"Configure the browser subagent. It requires"` ➔ `"配置浏览器子智能体。此功能依赖于"`
  - `"to be installed."` ➔ `" 浏览器支持。"`
  拼装后语意自然流畅，彻底杜绝中英混杂。

---

### 🔴 教训八：执行器闭包隔离导致在线热重载（Hot Reloading）失效
- **故障现象**：通过 CDP 或控制台注入更新后的词典数据后，页面文本未发生变化。
- **根本原因**：
  执行器采用了 IIFE 闭包，并在头部判断 `if (window.__antigravity_i18n_runner_active) return;`。当再次热注入新代码时，新闭包直接 return，旧闭包中的局部变量 `EXACT` 依然指向第一次注入时的旧对象。
- **规章死线**：
  1. 必须在热注入时动态将最新数据挂载到全局变量（如 `window.__ANTIGRAVITY_EXACT__ = Object.assign(...)`）；
  2. 在 `getTranslatedText` 和 `reverse_map` 中优先读取全局挂载的最新对象；
  3. 若检测到执行器已激活，主动触发一次 `translateWholePage()` 执行全量增量重译。

---

### 🔴 教训九：`.unpacked` 目录与 `app.asar` 解耦失步
- **故障现象**：修改或重构 `app.asar` 后，软件启动时报模块加载失败或原生二进制缺失（如 `chrome-devtools-mcp`）。
- **根本原因**：
  Electron 会将包含 C/C++ 动态链接库（`.node` / `.exe`）的依赖解压存放于 `app.asar.unpacked` 目录中。若重打包时未加 `--unpack-dir` 声明，或替换生产包时未同步替换配套的 `.unpacked` 文件夹，会导致底层依赖寻址 404。
- **规章死线**：
  打包时必须指明包含原生模块与桌面图标在内的解包白名单（如 `icon.ico`、`.node`、`.dll`、`.exe` 及 `node_modules/chrome-devtools-mcp`），备份与部署时均需成对处理 `.unpacked` 目录：
  ```bash
  npx @electron/asar pack "<src>" "<out.asar>" --unpack "{*.node,*.dll,*.exe,icon.ico}" --unpack-dir "node_modules/chrome-devtools-mcp"
  # 备份与部署时必须保持同名配套
  copy out.asar app.asar
  copy out.asar.unpacked app.asar.unpacked
  ```

---

## 自动化深度探测技术 (Automated Probing Tooling)

在面对含有几十个 Tab、嵌套弹窗、复杂受控组件的现代 SPA 时，仅靠人工肉眼极易发生缺漏。**必须建立基于 Chrome DevTools Protocol (CDP) 的全自动巡检体系**：

1. **自动遍历 Tab 树**：
   编写轻量 Node.js 脚本连接活跃调试端口（如 `1096`），模拟点击设置弹窗的左侧所有 Tab、项目列表、二级分类；
2. **全树未汉化文本提取器**：
   使用 `document.createTreeWalker(root, NodeFilter.SHOW_TEXT)` 结合正则 `/[a-zA-Z]/ && !/[\u4e00-\u9fa5]/`，自动过滤代码块、Token、邮箱与 URL，将所有可见英文字符串一键导出；
3. **属性深度覆盖**：
   同步探测 `[placeholder]`, `[title]`, `[aria-label]`, `[alt]` 等属性，确保无死角汉化。

---

## 汉化实施标准作业程序 (Standard Operating Procedure - SOP)

```mermaid
flowchart TD
    A["步骤 1: 资产备份与环境探测 (保留 app.asar.bak)"] --> B["步骤 2: 数据解耦设计 (i18n_data.json + reverse_map)"]
    B --> C["步骤 3: 编写高可用执行器 (值比对自愈 + Map Hook + 全生命周期守卫)"]
    C --> D["步骤 4: 静态语法门禁 (node --check)"]
    D -->|失败| C
    D -->|通过| E["步骤 5: 沙箱打包与二次解包验证"]
    E -->|验证失败| C
    E -->|验证通过| F["步骤 6: 成对原子替换 app.asar 与 .unpacked"]
    F --> G["步骤 7: CDP 活跃窗口热更新与实机交互自检"]
    G --> H["步骤 8: 彻底释放后台驻留进程 (托盘退出或一键重启批处理)"]
```

### 步骤清单与自检卡点

| 阶段 | 核心任务 | 自检标准与安全红线 |
| :--- | :--- | :--- |
| **1. 备份** | 复制官方原始包 | 必须确保 `app.asar.bak` 完整存在于资源目录 |
| **2. 字典** | 构建正反双向词典 | `i18n_data.json` 纯合法 JSON；收集受控组件 `reverse_map`；拆解嵌套标签切片文本 |
| **3. 逻辑** | 编写 `i18n_runner.js` | 限时分批调度 + 子树剪枝；`WeakMap` 源文/版本追踪与纯值比对自愈（禁用 `WeakSet` 阻断）；`LiveI18n.start` 隔离接口与宿主键桥双模式 |
| **4. 主进程** | 挂载全生命周期 | 在 `main.js` 注册 `app.on('web-contents-created')`，并在 `utils.js` 显式绑定；监听 `resources/i18n_live.*` |
| **5. 门禁** | 语法与等价检查 | 执行 `python scripts/sync_to_github.py --dry-run`（涵盖 `node --check`、`vm.Script`、`test_rule_parity.js`、`--offline --dry-run`），退出码必须为 0 |
| **6. 沙箱** | 模拟打包解包 | 使用 `--offline --dry-run` 或沙箱复制验证，绝不污染正式环境 `app.asar.bak` |
| **7. 部署** | 原子替换 | `app.asar` 与 `app.asar.unpacked`（含 `icon.ico`）必须同时且同名替换；卸载使用 `--restore` |
| **8. 压测** | 离线 Playwright 回归 | 运行 `tests/i18n_offline_test.py`，确保泄漏数为 0、`4x CPU` 降速下长任务为 0 |
| **9. 释放** | 释放托盘后台进程 | 客户端大版本升级覆盖原包重新部署后，从系统托盘彻底退出并重启以加载最新 `app.asar` |

---

## 总结

对现代化复杂桌面软件（Electron + React）进行本地化改造，**绝不仅仅是文本替换，而是一项兼顾运行态生命周期、进程树常驻机制、底层微任务调度与组件库受控特性的系统工程**。恪守“数据解耦、双向映射、单向监听、值比自愈、全生命周期守卫、彻底释放驻留”核心准则，方能交付出工业级、零崩溃、如原生般流畅持久的本地化体验。
