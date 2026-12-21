# 深层界面、插件多帧注入与性能调度参考手册

本手册是 [Chinesizing/SKILL.md](../SKILL.md) 中教训十一至十三的按需查阅细则，覆盖插件/MCP 多帧注入白名单、深层 UI 状态与 Shadow DOM 穿透、双通道热重载、Sidecar 防污染及漏翻采样实操。

---

## 1. 多帧与 SSH 远程窗口注入白名单矩阵

在主进程注入链路中使用 `isAllowedI18nUrl(url, wc)` 精确判定，避免漏注插件/MCP 子帧或误注宿主沙箱、认证回调与外部页面：

| 协议 / 来源 | 判定 | 说明 |
| :--- | :--- | :--- |
| `plugin:` | 允许 | 内置与第三方插件页面 / sidecar 视图 |
| `agy-mcp-app:` 且主机名以 `a-` 开头 | 允许 | MCP App 应用层 iframe（`agy-mcp-app://a-...`） |
| `agy-mcp-app:` 且主机名以 `h-` 开头 | 拒绝 | 宿主沙箱隔离帧，禁止注入 |
| `http://127.0.0.1:<port>` / `localhost:<port>`（本地 Hub） | 允许 | 仅匹配本地活跃服务端口（或 `DEV_URL` 同源） |
| `http://127.0.0.1:<port>` / `localhost:<port>`（SSH 远程窗口） | 仅同源允许 | `_isRemoteWc(wc)` 为真时，必须有端口且与 `wc.getURL()` 同源 |
| `/auth/callback` 路径 | 拒绝 | 登录回调页，避免干扰认证流程 |
| `about:` / `devtools:` / `chrome:` / `chrome-extension:` / `data:` / `blob:` / `javascript:` | 拒绝 | 浏览器/系统内置及临时协议 |
| 非回环 `http:` / `https:`、Splash 页、`scriptJail`、`captureWindow`、浏览器标签页 | 拒绝 | 防止污染用户浏览内容或后台沙箱 |

### 子帧生命周期协同要点
- 在 `bindWebContentsI18n` 中同时监听 `did-frame-finish-load`（通过 `webFrameMain.fromId` 精准注入）、`did-frame-navigate`（清理帧级缓存）与 `did-navigate-in-page`（轻量刷新）。
- 使用 `_boundWebContents`（`WeakSet`）防止重复绑定，`_injectedFrameState`（`WeakMap`）避免同帧重复全量注入。
- `broadcastNewData` 必须遍历 `framesInSubtree`，确保更新词库后所有嵌套 `plugin://` 与 `agy-mcp-app://a-` 子帧同步生效。
- 注意：`DevToolsActivePort` 仅在显式携带 `--remote-debugging-port` 启动时生成，正常模式下 `broadcast_cdp()` 可能返回 `0`，不可依赖 CDP 作为子帧注入主通道。

---

## 2. 深层 UI 状态、Shadow DOM 与上下文防串味清单

### 2.1 状态属性与容器观察
`OBSERVED_ATTRIBUTES` 须由以下集合并集构成：
- `LABEL_ATTRIBUTES`：`placeholder`、`data-placeholder`、`title`、`aria-label`、`aria-description`、`data-tooltip-content`、`data-tooltip`、`data-title`、`label`、`alt`、`aria-placeholder`、`aria-roledescription`、`aria-valuetext`、`value`（其中 `value` 仅限按钮类 `input[type=button|submit|reset]`）。
- `PURE_LABEL_PRESENCE`：`title`、`data-tooltip-content`、`data-tooltip`。
- `CONTEXT_PRESENCE`：`aria-describedby`、`data-message-id`、`data-radix-popper-content-wrapper`、`data-floating-ui-portal`、`data-side`、`data-no-translate`。
- `CONTEXT_STATE_PRESENCE`：`open`、`hidden`、`inert`、`disabled`。
- `CONTEXT_VALUE_SET`：`role`、`contenteditable`、`data-state`、`aria-expanded`、`aria-hidden`、`aria-selected`、`aria-checked`（配合 `class`、`data-slot`、`data-testid`）。
- 对懒加载弹窗/折叠/Tab/手风琴容器补齐 `data-slot$="-content"` 检测与 `isPrepaintElement` 浮层选择器；避免把整段 `<article>` 误当作零闪现预刷浮层。

### 2.2 Shadow DOM 穿透
- 全部祖先链遍历函数统一改用 `parentOrHost(node)`，禁止残余裸 `parentNode` 判断导致 open Shadow DOM 内节点丢失上下文守卫或排除规则。
- 对遇到的 open Shadow Root 使用 `WeakSet` 懒挂载共享 `MutationObserver`，避免重复观察与泄漏。

### 2.3 词边界正则与上下文位掩码
- `RE_EXCLUDED_CLS`、`RE_UI_CONTEXT_CLS`、`RE_PROSE_CLS` 必须使用词边界匹配（如 `(?:^|\s)...`），防止粗粒度子串排除误伤 `token-usage`、`api-token-card`、`oauth-token-input`、`access-token`、`auth-token`、`terminal-permission-row`、`design-tokens` 等合法设置界面。
- `RE_TECH_URL` 仅跳过整串纯 URL，`RE_TECH_CLI` 不应误吞普通英文报错句子。
- 使用 1 字节上下文位掩码区分节点语义并隔离缓存：
  - `CTX_EXCLUDED = 1`
  - `CTX_PROSE = 2`
  - `CTX_UI = 4`
- 避免直接读取已被翻译改写的 DOM 属性做二次逻辑判定（例如 `Usage` 相关检查），原值一律经由 `getOriginalAttribute()` 从 `attributeSources` 读取。

---

## 3. 双通道热重载、正则分桶与调度公平性

### 3.1 拆分 mtime 与语法预校验
- 拆分 `_lastDataMtime` 与 `_lastRunnerMtime`：
  - 仅词典变化：下发轻量 `__antigravity_reload_i18n(dict)`，免重传/重执行整份 `i18n_runner.js`。
  - 执行器脚本变化：主进程先用 `vm.Script` 做语法预校验，通过后再替换缓存与广播下发。
- `refreshMenuDictCache` 使用 `Object.create(null)`，防止原型链属性污染（如 `toString`/`constructor`）。

### 3.2 正则索引与调度防饥饿
- `_onDictionaryLoaded` 统一完成单次正则编译，避免热加载重复编译。
- 使用 `extractLiteralPrefix2(pattern)` 构建 2 字符字面量前缀分桶索引，配合单键 LRU 缓存（`RULE_CACHE_LIMIT = 512`）。
- 仅允许可选 `flags: "i"`（回退至不区分大小写扫描池），严禁 `g` / `y` flag 引发 `lastIndex` 串扰。
- `drainBudget` 设置 `MUTATION_BURST_LIMIT = 8` 突发让步上限；`hasUrgentMutation` 过滤自回声/排除区/正文并早停；`refresh()` 期间不得清空在途 `urgentWalks`。

---

## 4. Sidecar / 原生补丁与词库质量红线

- **静态 + 运行时双查**：对 Swarm 看板及类似 sidecar（如 `index.html`、`app.js`、`hive.js`、`main.mjs`、`sidecar.json`、`plugin.json`），不仅替换 HTML 静态标签，还必须检查 JS 运行时重新写入英文的分支，并谨防正则替换误删数字占位符。
- **备份防污染**：Sidecar 补丁备份统一携带 `sentinel_zh` 检查，严禁用“已汉化文件”覆盖原始 `.bak`。
- **严禁翻译协议错误前缀**：类似 `APP_DENIED:`、`APP_NEEDS_PERMISSION:`、`NO_STREAMS:`、`SIDECAR_MISSING:` 的机器解析前缀必须原样保留，仅可在其后面向用户展示的说明中谨慎本地化。
- **词库清洗卫生**：
  - 清理混入的调试工具摘要（`toolSummary`）与截断的 Markdown 片段（避免丢失否定词 `not` 等关键语义）。
  - 避免规则出现嵌套量词回溯风险（例如将冗余嵌套量词简化为 `[\s\S]*$`）。
  - 变更核心术语译名时同步检查 `exact`、`reverse_map`、`regex_rules`、`deploy_chinese.py` 及相关插件/市场元数据。

---

## 5. 默认关闭漏翻采样器使用步骤

仅在排查深层动态页面漏翻时于开发者控制台按需开启（`SAMPLER_LIMIT = 2000`，默认关闭，零日常开销）：

```javascript
window.__antigravity_enable_miss_sampler(true);
// 在客户端中展开目标弹窗、Tab、插件详情、子页面等深层交互
const missed = window.__antigravity_dump_missed();
console.log(JSON.stringify(missed, null, 2));
window.__antigravity_clear_missed();
window.__antigravity_enable_miss_sampler(false);
```

- 采样器会自动过滤排除区、正文区、已含中文、纯数字、URL、技术实体及过长文本（`>180` 字符）。
- 若在 `broadcast_cdp` 降级注入链路中复用运行时逻辑，需确保同步挂载这三个钩子函数。
- 导出结果用于补词库前须人工脱敏检查，剔除账号邮箱、项目私有路径与动态令牌。

---

## 6. 测试与提交门禁提示

- `tests/test_rule_parity.js` 不得硬编码个人本地路径；默认回归通过 `python scripts/sync_to_github.py --dry-run` 串联执行。
- 任何对 `scripts/i18n_runner.js` 的改动，除语法与规则等价检查外，还应运行 `python tests/i18n_offline_test.py` 验证 `4x CPU` 降速下长任务为 `0` 且无监听器泄漏。
- 推送 GitHub 前先留意远端是否有新增 PR 提交，必要时先 `rebase` 再跑全量门禁。
