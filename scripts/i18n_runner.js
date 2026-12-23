// Live DOM localization engine for Antigravity and standalone LiveI18n consumers.
// Exports globalThis.LiveI18n = Object.freeze({ start }) and only auto-starts when
// window.__ANTIGRAVITY_I18N_DATA__ is already defined (unless disabled).
(function (global) {
    "use strict";

    const RUNNER_VERSION = 5.0;

    const LABEL_ATTRIBUTES = [
        "placeholder", "data-placeholder", "title", "aria-label",
        "aria-description", "data-tooltip-content", "data-tooltip", "data-title",
        "label", "alt", "aria-placeholder", "aria-roledescription", "aria-valuetext", "value"
    ];
    const LABEL_NAMES = new Set(LABEL_ATTRIBUTES);
    const PURE_LABEL_PRESENCE = new Set(["title", "data-tooltip-content", "data-tooltip"]);
    const CONTEXT_PRESENCE = new Set([
        "aria-describedby", "data-message-id", "data-radix-popper-content-wrapper",
        "data-floating-ui-portal", "data-side", "data-no-translate"
    ]);
    const CONTEXT_STATE_PRESENCE = new Set(["open", "hidden", "inert", "disabled"]);
    const CONTEXT_VALUE_SET = new Set([
        "role", "contenteditable", "data-state", "aria-expanded",
        "aria-hidden", "aria-selected", "aria-checked"
    ]);
    const CONTEXT_VALUES = [
        "class", "role", "contenteditable", "data-slot", "data-testid",
        "open", "data-state", "aria-expanded", "hidden", "aria-hidden",
        "inert", "disabled", "aria-selected", "aria-checked"
    ];
    const OBSERVED_ATTRIBUTES = [...new Set([...LABEL_ATTRIBUTES, ...CONTEXT_PRESENCE, ...PURE_LABEL_PRESENCE, ...CONTEXT_VALUES])];

    const FRAME_BUDGET_MS = 4;
    const FRAME_WORK_LIMIT = 512;
    const PREPAINT_BUDGET_MS = 8;
    const PREPAINT_WORK_LIMIT = 640;
    const INTERRUPT_BUDGET_MS = 2;
    const INTERRUPT_WORK_LIMIT = 128;
    const RULE_CACHE_LIMIT = 512;
    const URGENT_BURST_LIMIT = 16;
    const MUTATION_BURST_LIMIT = 8;
    const WALK_QUANTUM = 32;
    const SAMPLER_LIMIT = 2000;

    // Context bitmask for cache invalidation across DOM moves/reparenting
    const CTX_EXCLUDED = 1;
    const CTX_PROSE = 2;
    const CTX_UI = 4;

    function nullMap(entries) {
        return Object.assign(Object.create(null), entries);
    }

    // Tiered exclusion & context matchers (precompiled at module scope)
    const EXCLUDED_TAGS = nullMap({
        SCRIPT: true, STYLE: true, CODE: true, PRE: true,
        TEXTAREA: true, INPUT: true, KBD: true
    });
    const EXCLUDED_UI_ROLES = nullMap({
        button: true, menuitem: true, tooltip: true, menu: true, tab: true, option: true
    });
    const RE_EXCLUDED_CLS = /(?:^|\s)(?:view-line|lines-content|overflow-guard|mtk\d*|xterm(?:[-_][\w-]+)?|terminal(?:-(?:output|screen|viewport|container|line|buffer|body|cursor|row|wrapper|panel|content|xterm))?|syntax(?:-(?:highlight|error|code|token|block))?|token|code-token|syntax-token|monaco-token)(?=\s|$)/;
    const RE_EXCLUDED_UI_CLS = /monaco-hover|overlayWidgets|agy-overlay|viewing-diff-badge|viewing-diff-title|copy-code-button/;
    const RE_EDITOR_CLS = /monaco-editor|monaco-diff-editor|chat-code-block/;

    // Technical entity guard matchers
    const RE_TECH_URL = /^[a-zA-Z][a-zA-Z0-9+.-]*:\/\/\S+$/;
    const RE_TECH_PATH = /^(?:[A-Za-z]:[\\\/]|\/[a-zA-Z0-9_\-\.]+\/[a-zA-Z0-9_\-\.]+)/;
    const RE_TECH_EXT = /^[a-zA-Z0-9_\-\.\/\\]+\.(py|js|ts|tsx|jsx|json|ya?ml|md|sh|ps1|sql|html?|css|rs|go|cpp?|c|h|txt|log|lock|toml|env|gitignore)$/i;
    const RE_TECH_SEMVER = /^v?\d+\.\d+(\.\d+)?(-[a-zA-Z0-9\.]+)?$/i;
    const RE_TECH_CLI = /^(?:git|npm|npx|docker|python3?|node|yarn|pnpm|cargo|kubectl|agy)\s+[a-zA-Z0-9\-_\.]+(?:\s+\S+)*$|^go\s+(?:run|build|test|mod|get|install|fmt|vet|env|version|clean|doc|generate|list|work)\b/;
    const RE_TECH_CLI_FLAG_OR_PATH = /(?:^|\s)--?[a-zA-Z]|[/\\]/;
    const RE_TECH_CLI_PROSE = /\b(?:is|are|was|were|be|been|has|have|had|failed|cannot|can't|couldn't|not|missing|required|must|should|error|unable|denied|timed|stopped|found)\b/i;
    const RE_TECH_IDENT = /^(?:[a-zA-Z0-9]+_[a-zA-Z0-9_]+|[a-z]+[A-Z][a-zA-Z0-9]*)$/;

    // Prose & UI control context matchers
    const PROSE_EXEMPT_ROLES = nullMap({ button: true, tooltip: true, tab: true, menuitem: true });
    const RE_PROSE_EXEMPT_CLS = /copy-code-button|monaco-hover|badge/;
    const RE_CURSOR_POINTER = /\bcursor-pointer\b/;
    const RE_PROSE_CLS = /(?:^|\s)(?:markdown-body|prose|chat-message-content|conversation-turn)(?=\s|$)/;
    const RE_CHAT_PROSE_CLS = /(?:^|\s)(?:chat-message-content|conversation-turn)(?=\s|$)/;
    const INLINE_TEMPLATE_TAGS = nullMap({ P: true, TD: true, TH: true, LI: true, DD: true, EM: true, A: true });
    const INLINE_TEMPLATE_CHILD_TAGS = nullMap({
        A: true, CODE: true, STRONG: true, EM: true, B: true, I: true, SPAN: true, BR: true
    });
    const RE_CTX_FEEDBACK_DESC = /Feedback\s+Type|反馈类型|Bug\s+Report|错误报告|Steps\s+to\s+reproduce|复现步骤|Submit\s+Feedback|提交反馈/i;
    const RE_LEADING_CJK_NO_SPACE = /^[，。；：！？、）】》”’（【《“‘]/;
    const RE_TRAILING_CJK_NO_SPACE = /[（【《“‘，。；：！？、）】》”’]$/;

    const UI_CONTEXT_TAGS = nullMap({ BUTTON: true, NAV: true, LABEL: true, LEGEND: true });
    const UI_CONTEXT_ROLES = nullMap({
        button: true, menuitem: true, menu: true, tab: true,
        tooltip: true, "switch": true, status: true, option: true,
        dialog: true, navigation: true
    });
    const URGENT_ROLES = nullMap({
        button: true, menuitem: true, menu: true, tab: true, tabpanel: true,
        tooltip: true, "switch": true, status: true, option: true,
        dialog: true, alertdialog: true, listbox: true, combobox: true,
        navigation: true
    });
    const RE_UI_CONTEXT_CLS = /(?:^|[\s\-_])(?:tooltip|menu|submenu|badge|setting|settings|dialog|modal|header|sidebar|toolbar|status-bar|nav|navbar|plugin|plugins|marketplace|extension|extensions|card|panel|mcp|permission|permissions|account|accounts|auth|tab|tabs|tabpanel|drawer|popover|sheet|accordion)(?=$|[\s\-_])/;
    const RE_USAGE_CONTEXT_CLS = /\bmarkdown\b|quota|metric|usage-card/;
    const RE_USAGE_SETTINGS_CONTEXT = /Manage\s+your\s+(?:plan,\s*)?model\s+quota|model\s+quota,?\s+and\s+credits|Refresh\s+plan\s+and\s+quota|管理您的订阅计划、模型配额|查看与管理您的模型调用额度|模型配额与积分|刷新套餐与配额/i;
    const RE_PREPAINT_TESTID = /(?:setting|dialog|modal|plugin|marketplace|extension|mcp|sidecar|permission|account|auth|automation|keybinding|environment|remote|ssh|browser|review|diff|popover|sheet|drawer)/i;
    const PREPAINT_CLOSEST_SEL = '[role="dialog"], [role="alertdialog"], [role="tabpanel"], [role="menu"], [role="tooltip"], [role="listbox"], [role="combobox"], [data-slot$="-content"], [data-radix-popper-content-wrapper], [data-floating-ui-portal]';
    const RE_HAS_ASCII_LETTER = /[A-Za-z]/;
    const RE_ONLY_PUNCT_NUM = /^[\d\s\p{P}\p{S}]+$/u;
    const INPUT_BUTTON_TYPES = nullMap({ button: true, submit: true, reset: true });

    const CONTEXT_CLASS_PATTERNS = [
        RE_EXCLUDED_CLS, RE_EXCLUDED_UI_CLS, RE_EDITOR_CLS,
        RE_PROSE_EXEMPT_CLS, RE_CURSOR_POINTER, RE_PROSE_CLS,
        RE_UI_CONTEXT_CLS, RE_USAGE_CONTEXT_CLS
    ];

    const HIGH_AMBIGUITY_SINGLE_WORDS = nullMap({
        "width": true, "height": true, "file": true, "changes": true,
        "open": true, "close": true, "default": true, "run": true, "new": true,
        "none": true, "preview": true, "repo": true
    });

    // Dynamic duration, time, and date helpers
    const DURATION_REPLACEMENTS = [
        [/(\d+)\s*days?,?\s*(\d+)\s*hours?/gi, "$1 天 $2 小时"],
        [/(\d+)\s*hours?,?\s*(\d+)\s*minutes?/gi, "$1 小时 $2 分钟"],
        [/(\d+)\s*minutes?,?\s*(\d+)\s*seconds?/gi, "$1 分钟 $2 秒"],
        [/(\d+)\s*days?/gi, "$1 天"],
        [/(\d+)\s*hours?/gi, "$1 小时"],
        [/(\d+)\s*minutes?/gi, "$1 分钟"],
        [/(\d+)\s*seconds?/gi, "$1 秒"],
        [/(\d+)\s*d(?![a-zA-Z])/gi, "$1 天"],
        [/(\d+)\s*h(?![a-zA-Z])/gi, "$1 小时"],
        [/(\d+)\s*m(?![a-zA-Z])/gi, "$1 分钟"],
        [/(\d+)\s*s(?![a-zA-Z])/gi, "$1 秒"],
        [/,\s*/g, " "]
    ];
    const MONTH_MAP = nullMap({
        january: 1, jan: 1, february: 2, feb: 2, march: 3, mar: 3, april: 4, apr: 4,
        may: 5, june: 6, jun: 6, july: 7, jul: 7, august: 8, aug: 8,
        september: 9, sep: 9, sept: 9, october: 10, oct: 10, november: 11, nov: 11, december: 12, dec: 12
    });
    const RE_ENG_DATE = /^([A-Za-z]+)\.?\s+(\d{1,2})(?:,?\s+(\d{4}))?$/;
    const RE_TIME_REV = /^(凌晨|上午|中午|下午)\s*(\d{1,2}:\d{2})$/;
    const RE_ZH_CHAR = /[\u4e00-\u9fa5]/;

    // Core rule regexes & lookup tables (exact precedence order A..E)
    const RE_HEADING_TAG = /^H[1-6]$/i;
    const RE_QUOTA_REFRESH = /^You have (used some of|reached) your (weekly|5-hour) limit, it will fully refresh in (.+?)\.?$/i;
    const RE_PCT_LEFT = /^(\d+(?:\.\d+)?)%\s*left$/i;
    const RE_PCT_USED = /^(\d+(?:\.\d+)?)%\s*used$/i;
    const RE_PCT_USED_SPLIT_CTX = /\d+(?:\.\d+)?%\s*used/i;
    const RE_CTX_USED_RATIO = /^(\d[\d,.]*[KMBkmb]?)\s+of\s+(\d[\d,.]*[KMBkmb]?)(?:\s+(tokens?))?$/i;
    const RE_CTX_OF_SPLIT_CTX = /\d[\d,.]*[KMBkmb]?\s+of\s+\d[\d,.]*[KMBkmb]?(?:\s*(?:tokens?|Token))?/i;
    const RE_HAS_UNIT_SUFFIX = /[KMB]$/i;
    const RE_HAS_UNIT_ANY = /\d+(?:\.\d+)?[KMB]|\btokens?\b|\bToken\b/i;
    const RE_CTX_FREE_CONTEXT = /Context\s+Window|上下文窗口|Instructions\s+and\s+tools|指令与工具|%\s*used|%\s*已用/i;
    const RE_SMALL_HOLIDAY = /^Small\s+holiday\s+details\s+through\s+(.+?)\.?$/i;
    const RE_HIDE_SNOW_BTN = /^(?:Hide\s+snow|Hide\s+seasonal\s+touches|隐藏飘雪|隐藏节日(?:氛围)?装饰)(?:\s*[×✕x\u00d7\u2715])?$/i;
    const RE_HIDE_SNOW_BTN_MAX_LEN = 36;
    const RE_HIDE_SNOW_CLOSE_ONLY = /^[×✕x\u00d7\u2715]?$/;
    const RE_SAFE_DOM_ID = /^[a-zA-Z0-9_:-]+$/;
    const RE_NUM_LEFT = /^(\d+)\s*left$/i;
    const RE_RESETS_IN = /^Resets in\s+(.+)$/i;
    const RE_RESET_DH_TAIL = /^(\d+)d\s+(\d+)h$/i;
    const RE_RESET_HM_TAIL = /^(\d+)h\s+(\d+)m$/i;
    const RE_LESS_THAN_MIN = /^<\s*1\s*(?:m|min|mins|minute|minutes)\s+ago$/i;
    const RE_COMPACT_TIME = /^(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|wk|wks|week|weeks|mo|mon|mons|month|months|y|yr|yrs|year|years)(?:\s+ago)?$/i;
    const RE_VOICE_CHAT = /^(Started|Stopped|Ended)\s+voice\s+chat(?:\s*([·\.\u00b7\-–—])\s*(.+))?$/i;
    const RE_VOICE_SPEED = /^Voice\s+speed,?\s*([\d\.]+)x$/i;
    const RE_MUTE_MIC = /^(Mute|Unmute)\s+mic(?:\s*(\([^)]+\)))?$/i;
    const RE_ICON_ACTION = /^([✕×x\u2715\u00d7]\s*)(End|Stop|Cancel|Close|Install|Uninstall|Enable|Disable|Disconnect|Remove|Retry)$/i;
    const ACTION_ZH_MAP = nullMap({
        end: "结束", stop: "停止", cancel: "取消", close: "关闭",
        install: "安装", uninstall: "卸载", enable: "启用", disable: "禁用",
        disconnect: "断开连接", remove: "移除", retry: "重试"
    });
    const RE_EDITS = /^(.+?)\s*\((all\s+agent\s+edits|all\s+edits|agent\s+edits|user\s+edits)\)$/i;
    const RE_PLAN = /^Your\s+plan:\s*([A-Za-z0-9\s\+\-\.·()]+?)$/i;
    const RE_PLAN_BAD_WORDS = /\b(failed|refactor|database|error|bug|issue|task)\b/i;
    const RE_CANNOT_CHANGE = /^(Model|Permissions?|Workspace|Settings?|Plugins?|Accounts?|MCP\s+servers?)\s+cannot\s+be\s+changed\s+while\s+(?:the\s+)?agent\s+is\s+running\.?$/i;
    const CANNOT_CHANGE_MAP = nullMap({
        model: "模型", permission: "权限设置", permissions: "权限设置",
        workspace: "工作区", setting: "设置", settings: "设置",
        plugin: "插件", plugins: "插件", account: "账号", accounts: "账号",
        "mcp server": "MCP 服务", "mcp servers": "MCP 服务"
    });
    const RE_LEGACY_AGREE = /^作者：\s*using\s+this\s+app,\s*you\s+agree\s+to\s+its$/i;
    const RE_SIDE_PREFIX = /^(?:(Delete|Open)\s+)?(?:Side\s+Question|Side\s+Conversation):\s*(.+)$/i;
    const RE_AMPM = /^(\d{1,2}):(\d{2})\s*(AM|PM)$/i;
    const RE_SCHED_COMBO = /^(Daily|Every\s+day|Weekdays|Every\s+weekday|Weekly|Every\s+week|Monthly|Every\s+month|Hourly|Every\s+hour|每天|每日|每周|每月|每小时|每个工作日)(?:\s+(at|around|于|大约))?\s+(\d{1,2}):(\d{2})\s*(AM|PM)(?:\s+((?:GMT|UTC)[+-]?\d+))?$/i;
    const RE_AROUND = /^(around|大约)$/i;
    const RE_SPACE_RUN = /\s+/g;
    const CADENCE_ZH_MAP = nullMap({
        "daily": "每天", "every day": "每天", "每天": "每天", "每日": "每天",
        "weekdays": "每个工作日", "every weekday": "每个工作日", "每个工作日": "每个工作日",
        "weekly": "每周", "every week": "每周", "每周": "每周",
        "monthly": "每月", "every month": "每月", "每月": "每月",
        "hourly": "每小时", "every hour": "每小时", "每小时": "每小时"
    });
    const RE_AGENT_ENV = /^(.+?)\s*([·•])\s*(This computer|This machine|Local|Cloud|Cloud sandbox)$/i;
    const ENV_ZH_MAP = nullMap({
        "this computer": "这台电脑", "this machine": "这台电脑",
        "local": "本机", "cloud": "云端", "cloud sandbox": "云端沙箱"
    });
    const RE_NEXT_RUN = /^(Next|Last)\s+run(?:\s*(?::|in))\s*(.+)$/i;
    const RE_NEXT_RUN_IN = /\bin\s*$/i;
    const RE_SCHED_CONTEXT = /(?:GMT|UTC|\d{1,2}:\d{2}|AM|PM|上午|下午|中午|凌晨|每天|每周|每月|每小时|工作日|Every)/i;
    const RE_THIRD_PARTY_NOTICE = /^(.+?)\s+is\s+now\s+available\s+on\s+paid\s+Pro\s+and\s+Ultra\s+plans\.\s+Third-party\s+model\s+access\s+will\s+no\s+longer\s+be\s+available\s+on\s+your\s+current\s+plan\s+starting\s+on\s+(.+?)\.?$/i;
    const RE_LEAVING_HYDROGEN = /^Use\s+([A-Za-z0-9\s\.\-]+?)\s+for\s+better\s+quality\s+with\s+lower\s+quota\s+usage\.\s+Leaving\s+on\s+(.+?)\.?$/i;
    const RE_MODEL_REMOVED = /^(.+?)\s+will\s+be\s+removed\s+from\s+Antigravity\s+on\s+(.+?)\.?$/i;
    const RE_SHOW_MORE_COUNT = /^Show\s+(\d+)\s+more(?:\s+([A-Za-z][A-Za-z\s\-]*?))?\s*(\.\.\.|…)?$/i;
    const SHOW_MORE_NOUN_MAP = nullMap({
        "subagent": "个子智能体", "subagents": "个子智能体",
        "conversation": "个对话", "conversations": "个对话",
        "chat": "个对话", "chats": "个对话",
        "side conversation": "个侧边对话", "side conversations": "个侧边对话",
        "side question": "个侧边对话", "side questions": "个侧边对话",
        "background task": "个后台任务", "background tasks": "个后台任务",
        "task": "个任务", "tasks": "个任务",
        "file": "个文件", "files": "个文件",
        "modified file": "个已修改文件", "modified files": "个已修改文件",
        "uploaded file": "个上传文件", "uploaded files": "个上传文件",
        "artifact": "个工件", "artifacts": "个工件",
        "goal": "个目标", "goals": "个目标",
        "doc": "份文档", "docs": "份文档", "document": "份文档", "documents": "份文档",
        "link": "个链接", "links": "个链接",
        "skill": "个技能", "skills": "个技能",
        "pull request": "个拉取请求 (PR)", "pull requests": "个拉取请求 (PR)",
        "plugin": "个插件", "plugins": "个插件",
        "extension": "个扩展", "extensions": "个扩展",
        "mcp server": "个 MCP 服务", "mcp servers": "个 MCP 服务",
        "tool": "个工具", "tools": "个工具",
        "rule": "条规则", "rules": "条规则",
        "hook": "个钩子", "hooks": "个钩子",
        "account": "个账号", "accounts": "个账号",
        "permission": "项权限", "permissions": "项权限",
        "connector": "个连接器", "connectors": "个连接器",
        "agent": "个智能体", "agents": "个智能体",
        "sidecar": "个 Sidecar 视图", "sidecars": "个 Sidecar 视图",
        "item": "项", "items": "项", "result": "条结果", "results": "条结果"
    });
    const RE_MODELS_IN_GROUP = /^Models\s+within\s+this\s+group:\s*(.+)$/i;
    const RE_QUEUE_KEY_ACTION = /^(Enter|Ctrl\+Enter|Cmd\+Enter|Alt\+Enter|Shift\+Enter|⌘Enter|⌥Enter)\s+(Queues\s+after\s+the\s+turn|Sends\s+immediately|On\s+empty\s+prompt,\s+sends\s+next\s+in\s+queue|Sends\s+after\s+the\s+turn|Queues\s+next\s+in\s+queue)\.?$/i;
    const QUEUE_ACTION_ZH_MAP = nullMap({
        "queues after the turn": "当前轮次结束后排队发送",
        "sends immediately": "立即发送",
        "on empty prompt, sends next in queue": "输入框为空时，立即发送队列中的下一条",
        "sends after the turn": "当前轮次结束后发送",
        "queues next in queue": "在队列中排队等待下一条发送"
    });
    const RE_ISOLATED_STATE_WORD = /^(Working\.\.\.|Analyzed|Thinking\.\.\.|Live|Active|Waiting|Killed|Retired|Done|Blocked|Stuck|Running|Paused|Moving|Connecting|Connected|Offline|Online|Installed|Enabled|Disabled|Disconnected|Reconnecting(?:\.\.\.|…)?|Installing(?:\.\.\.|…)?|Uninstalling(?:\.\.\.|…)?|Updating(?:\.\.\.|…)?|Stopped|Starting|Healthy|Unhealthy|Unauthorized|Expired|Ready|Failed|Error|Official|Partner|Verified)$/i;
    const RE_RECOMMENDED_PREFIX = /^\(Recommended\)\s*(.+)$/i;
    const RE_ENTER_ACTION = /^(Continue|Skip|Submit|Confirm)\s*([↵⏎\u21b5\u23ce])$/i;
    const ENTER_ACTION_ZH_MAP = nullMap({ "continue": "继续", "skip": "跳过", "submit": "提交", "confirm": "确认" });
    const RE_ACT_KEY = /^(Comment|Quote|Copy(?:\s+image)?|Edit|Send\s+Message|Download(?:\s+image)?|Close(?:\s+preview)?|Zoom\s+in|Zoom\s+out|Reset\s+zoom|Actual\s+size|Fit\s+to\s+(?:screen|window))\s+(\((?:[A-Z0-9+\-=↵]|100%|Esc|Escape|Enter|Space|(?:Ctrl|Cmd|Alt|Shift|Option|Meta|⌘|⌥|⌃|⇧)\s*\+?\s*(?:Enter|Esc|Escape|Space|[A-Za-z0-9+\-=]))\)|[A-Z0-9+\-=↵]|Enter|Esc|Escape|(?:Ctrl|Cmd|Alt|Shift|Option|Meta)\+(?:Enter|Esc|Escape|[A-Za-z0-9+\-=])|⌘(?:Enter|Esc|[A-Za-z0-9+\-=]))$/i;
    const ACT_KEY_ZH_MAP = nullMap({
        "comment": "评论", "quote": "引用", "copy": "复制", "copy image": "复制图片",
        "edit": "编辑", "send message": "发送消息", "download": "下载",
        "download image": "下载图片", "close": "关闭", "close preview": "关闭预览",
        "zoom in": "放大", "zoom out": "缩小", "reset zoom": "重置缩放",
        "actual size": "实际大小", "fit to screen": "适应屏幕", "fit to window": "适应窗口"
    });

    // Preserved source stores across explicit stop/start cycles when preserveSourcesOnStop is true
    const preservedRootStores = new WeakMap();
    // Reversible Map.prototype hook registry keyed by view.Map.prototype
    const mapProtoHooks = new WeakMap();

    function createQueue() {
        let items = [];
        let head = 0;

        return {
            get length() { return items.length - head; },
            peek() { return head < items.length ? items[head] : undefined; },
            push(value) { items.push(value); },
            shift() {
                const value = items[head];
                items[head++] = undefined;
                if (head === items.length) {
                    items.length = 0;
                    head = 0;
                } else if (head >= 1024 && head * 2 >= items.length) {
                    items = items.slice(head);
                    head = 0;
                }
                return value;
            },
            rotate() {
                if (items.length - head > 1) {
                    items.push(this.shift());
                }
            },
            clear() {
                items = [];
                head = 0;
            }
        };
    }

    function acquireMapPrototypeHook(view, resolveKeyFn) {
        const MapCtor = view.Map;
        if (!MapCtor || !MapCtor.prototype) return null;
        const proto = MapCtor.prototype;
        let state = mapProtoHooks.get(proto);
        const token = { resolveKey: resolveKeyFn };

        if (!state) {
            const origHas = proto.has;
            const origGet = proto.get;
            state = {
                origHas,
                origGet,
                tokens: [token],
                patchedHas: null,
                patchedGet: null
            };
            const resolveActive = (mapObj, key) => {
                const active = state.tokens[state.tokens.length - 1];
                return active ? active.resolveKey(mapObj, key, origHas) : undefined;
            };
            state.patchedHas = function (key) {
                if (origHas.call(this, key)) return true;
                if (typeof key !== "string" || !RE_ZH_CHAR.test(key)) return false;
                return resolveActive(this, key) !== undefined;
            };
            state.patchedGet = function (key) {
                if (origHas.call(this, key)) return origGet.call(this, key);
                if (typeof key !== "string" || !RE_ZH_CHAR.test(key)) return undefined;
                const matchedKey = resolveActive(this, key);
                return matchedKey !== undefined ? origGet.call(this, matchedKey) : undefined;
            };
            mapProtoHooks.set(proto, state);
            proto.has = state.patchedHas;
            proto.get = state.patchedGet;
        } else {
            state.tokens.push(token);
        }

        let released = false;
        return function release() {
            if (released) return;
            released = true;
            const currentState = mapProtoHooks.get(proto);
            if (!currentState) return;
            const idx = currentState.tokens.indexOf(token);
            if (idx !== -1) currentState.tokens.splice(idx, 1);
            if (currentState.tokens.length === 0) {
                if (proto.has === currentState.patchedHas) proto.has = currentState.origHas;
                if (proto.get === currentState.patchedGet) proto.get = currentState.origGet;
                mapProtoHooks.delete(proto);
            }
        };
    }

    function formatDuration(dur) {
        if (!dur) return "";
        let out = dur;
        for (let i = 0; i < DURATION_REPLACEMENTS.length; i++) {
            out = out.replace(DURATION_REPLACEMENTS[i][0], DURATION_REPLACEMENTS[i][1]);
        }
        return out.trim();
    }

    function formatTime12h(hourStr, minStr, ampmStr) {
        const hourNum = parseInt(hourStr, 10);
        if (hourNum < 1 || hourNum > 12) return null;
        const ampm = ampmStr.toUpperCase();
        const zhPeriod = ampm === "AM"
            ? (hourNum === 12 ? "凌晨" : "上午")
            : (hourNum === 12 ? "中午" : "下午");
        return zhPeriod + " " + hourNum + ":" + minStr;
    }

    function formatEnglishDate(dateStr) {
        const dm = String(dateStr || "").trim().match(RE_ENG_DATE);
        if (!dm) return dateStr;
        const mon = MONTH_MAP[dm[1].toLowerCase()];
        if (!mon) return dateStr;
        return (dm[3] ? (dm[3] + " 年 ") : "") + mon + " 月 " + parseInt(dm[2], 10) + " 日";
    }

    function wrapWhitespace(original, trimmed, translated) {
        if (trimmed.length === original.length) return "" + translated;
        const start = original.indexOf(trimmed);
        return original.slice(0, start) + translated + original.slice(start + trimmed.length);
    }

    function isTechnicalEntity(text) {
        if (!text || text.length > 250) return false;
        if (text.indexOf("://") !== -1 && RE_TECH_URL.test(text)) return true;
        if (RE_TECH_PATH.test(text)) return true;
        if (RE_TECH_EXT.test(text)) return true;
        if (RE_TECH_SEMVER.test(text)) return true;
        if (RE_TECH_CLI.test(text) && (RE_TECH_CLI_FLAG_OR_PATH.test(text) || !RE_TECH_CLI_PROSE.test(text))) return true;
        if (RE_TECH_IDENT.test(text)) return true;
        return false;
    }

    function parentOrHost(node) {
        if (!node) return null;
        if (node.parentNode) return node.parentNode;
        return node.nodeType === 11 ? (node.host || null) : null;
    }

    function isContentOrTooltipSlot(val) {
        return val === "tooltip-content" || (typeof val === "string" && val.endsWith("-content"));
    }

    function isLabelAttrAllowedOnElement(element, name) {
        if (!element || element.nodeType !== 1) return false;
        const tag = element.tagName;
        if (name === "label") return tag === "OPTGROUP" || tag === "OPTION";
        if (name === "alt") return tag === "IMG";
        if (name === "value") {
            if (tag !== "INPUT") return false;
            const rawType = typeof element.type === "string" && element.type
                ? element.type
                : (typeof element.getAttribute === "function" ? element.getAttribute("type") : "");
            return !!(rawType && INPUT_BUTTON_TYPES[rawType.toLowerCase()]);
        }
        return true;
    }

    function isEmptyObject(obj) {
        for (const _ in obj) return false;
        return true;
    }

    function normalizeRecord(raw) {
        if (!raw || typeof raw !== "object") return undefined;
        if (raw.source !== undefined) return raw;
        if (raw.orig !== undefined) {
            return { source: raw.orig, output: raw.lastZh || "", revision: -1 };
        }
        return undefined;
    }

    function normalizePortals(root, portals, document) {
        const candidates = [root];
        if (portals) {
            if (portals.nodeType === 1) {
                candidates.push(portals);
            } else if (typeof portals[Symbol.iterator] === "function") {
                for (const item of portals) {
                    if (item && item.nodeType === 1) candidates.push(item);
                }
            }
        }
        const unique = [];
        for (const el of candidates) {
            if (!el || el.nodeType !== 1 || el.ownerDocument !== document) continue;
            if (unique.indexOf(el) === -1) unique.push(el);
        }
        // Keep minimal disjoint root set so MutationObserver never fires duplicate records
        return unique.filter((el, idx) =>
            !unique.some((other, oIdx) => oIdx !== idx && other.contains(el))
        );
    }

    const RE_META_CHAR = /[\\.*+?()[\]{}|$^]/;
    const RE_OPTIONAL_NEXT = /[?*{]/;

    function extractLiteralPrefix2(pattern) {
        if (!pattern || pattern[0] !== "^") return null;
        // Reject patterns with any unescaped top-level alternation
        let depth = 0;
        for (let i = 1; i < pattern.length; i++) {
            const ch = pattern[i];
            if (ch === "\\") { i++; continue; }
            if (ch === "[") {
                i++;
                while (i < pattern.length) {
                    if (pattern[i] === "\\") { i += 2; continue; }
                    if (pattern[i] === "]") break;
                    i++;
                }
                continue;
            }
            if (ch === "(") depth++;
            else if (ch === ")" && depth > 0) depth--;
            else if (ch === "|" && depth === 0) return null;
        }
        let lit = "";
        for (let i = 1; i < pattern.length; i++) {
            const ch = pattern[i];
            if (RE_META_CHAR.test(ch)) {
                if (RE_OPTIONAL_NEXT.test(ch) && lit.length > 0) {
                    lit = lit.slice(0, -1);
                }
                break;
            }
            lit += ch;
            if (lit.length === 2) {
                const nextCh = pattern[i + 1];
                if (nextCh && RE_OPTIONAL_NEXT.test(nextCh)) return null;
                return lit;
            }
        }
        return null;
    }

    function start(options = {}) {
        const {
            root,
            dictionary,
            portals = null,
            patchMapPrototype = false,
            preserveSourcesOnStop = false,
            hideSnowButton = false,
            _textSources = null,
            _attributeSources = null,
            _onDictionaryLoaded = null
        } = options || {};

        if (!root || root.nodeType !== 1 || !root.ownerDocument || !root.ownerDocument.defaultView) {
            throw new TypeError("LiveI18n.start requires an element in a browser document.");
        }

        const document = root.ownerDocument;
        const view = document.defaultView;
        const nodeFilter = view.NodeFilter || {};
        const elementAndText = (nodeFilter.SHOW_ELEMENT || 1) | (nodeFilter.SHOW_TEXT || 4);
        const FILTER_ACCEPT = nodeFilter.FILTER_ACCEPT || 1;
        const FILTER_REJECT = nodeFilter.FILTER_REJECT || 2;
        const FILTER_SKIP = nodeFilter.FILTER_SKIP || 3;

        let textSources;
        let attributeSources;
        if (_textSources && _attributeSources) {
            textSources = _textSources;
            attributeSources = _attributeSources;
        } else if (preserveSourcesOnStop && preservedRootStores.has(root)) {
            const saved = preservedRootStores.get(root);
            textSources = saved.textSources;
            attributeSources = saved.attributeSources;
        } else {
            textSources = new WeakMap();
            attributeSources = new WeakMap();
            if (preserveSourcesOnStop) {
                preservedRootStores.set(root, { textSources, attributeSources });
            }
        }

        const observedRoots = normalizePortals(root, portals, document);
        const observedShadows = new WeakSet();
        const activeShadows = [];
        let shadowCount = 0;
        const urgentWalks = createQueue();
        const normalWalks = createQueue();
        const mutations = createQueue();
        const ruleResults = new Map();
        const hiddenControls = [];
        let queuedRoots = new WeakMap();
        let revision = 0;
        let frame = null;
        let frameUsesRaf = false;
        let stopped = false;
        let urgentStreak = 0;
        let mutationStreak = 0;
        let forceUrgentFirst = false;
        let samplerEnabled = false;
        const missedMap = new Map();

        let exact = Object.create(null);
        let reverse = Object.create(null);
        let regexRules = [];
        let prefixBuckets = new Map();
        let fallbackRuleIndices = [];
        let exemptionsList = [];
        let inlineTemplates = Object.create(null);
        let inlineTemplateCount = 0;
        let inlineTemplateCache = new WeakMap();

        const nativeMapProto = view.Map && view.Map.prototype ? view.Map.prototype : Map.prototype;
        const nativeMapHas = nativeMapProto.has;
        const nativeMapGet = nativeMapProto.get;

        function isInObservedRoots(node) {
            if (observedRoots.length === 1) return observedRoots[0].contains(node);
            for (let i = 0; i < observedRoots.length; i++) {
                if (observedRoots[i].contains(node)) return true;
            }
            return false;
        }

        function isTracked(node) {
            if (!node) return false;
            if (isInObservedRoots(node)) return true;
            if (shadowCount === 0) return false;
            let curr = node;
            for (let depth = 0; depth < 16 && curr; depth++) {
                const rootNode = typeof curr.getRootNode === "function" ? curr.getRootNode() : null;
                if (!rootNode || rootNode.nodeType !== 11 || !rootNode.host) break;
                if (isInObservedRoots(rootNode.host)) return true;
                curr = rootNode.host;
            }
            return false;
        }

        function attachShadowRoot(el, opts) {
            const sr = el && el.shadowRoot;
            if (!sr || sr.mode !== "open") return;
            const isNew = !observedShadows.has(sr);
            if (isNew) {
                observedShadows.add(sr);
                shadowCount++;
                activeShadows.push(sr);
                observer.observe(sr, observeOpts);
            }
            if (isNew || (opts && (opts.force || opts.restoreMode))) {
                const childOpts = opts
                    ? { force: !!opts.force, urgent: !!opts.urgent, restoreMode: !!opts.restoreMode }
                    : { force: false };
                for (let ch = sr.firstChild; ch; ch = ch.nextSibling) {
                    queueWalk(ch, childOpts);
                }
            }
        }

        function getOriginalAttribute(el, name) {
            if (!el || typeof el.getAttribute !== "function") return null;
            const recMap = attributeSources.get(el);
            const rawRec = recMap ? recMap[name] : undefined;
            const rec = normalizeRecord(rawRec);
            const curr = el.getAttribute(name);
            if (rec && rec.output === curr) return rec.source;
            return curr;
        }

        function recordMissed(trimmed, contextNode, attrName, inProse) {
            if (!samplerEnabled || missedMap.size >= SAMPLER_LIMIT) return;
            if (!trimmed || trimmed.length > 180) return;
            if (!RE_HAS_ASCII_LETTER.test(trimmed) || RE_ZH_CHAR.test(trimmed)) return;
            if (RE_ONLY_PUNCT_NUM.test(trimmed) || isTechnicalEntity(trimmed)) return;
            if (!attrName && inProse) return;
            if (missedMap.has(trimmed)) return;
            const el = contextNode ? (contextNode.nodeType === 1 ? contextNode : (contextNode.parentElement || parentOrHost(contextNode))) : null;
            const tag = el && el.tagName ? el.tagName.toLowerCase() : "";
            let role = "";
            if (el && typeof el.getAttribute === "function") {
                role = el.getAttribute("role") || "";
                if (!role) {
                    const p = parentOrHost(el);
                    if (p && p.nodeType === 1 && typeof p.getAttribute === "function") {
                        role = p.getAttribute("role") || "";
                    }
                }
            }
            const loc = view.location;
            missedMap.set(trimmed, {
                text: trimmed,
                tag,
                role,
                attr: attrName || null,
                route: loc ? ((loc.pathname || "") + (loc.hash || "")) : "",
                frameOrigin: loc ? (loc.origin || "") : ""
            });
        }

        function loadDictionary(data) {
            data = data && typeof data === "object" ? data : {};
            exact = Object.assign(Object.create(null), data.exact);
            reverse = Object.assign(Object.create(null), data.reverse_map);
            exemptionsList = Array.isArray(data.exemptions) ? data.exemptions.slice() : [];
            inlineTemplates = Object.create(null);
            inlineTemplateCount = 0;
            if (data.inline_templates && typeof data.inline_templates === "object" && !Array.isArray(data.inline_templates)) {
                for (const tplKey in data.inline_templates) {
                    if (!Object.prototype.hasOwnProperty.call(data.inline_templates, tplKey)) continue;
                    const tplVal = data.inline_templates[tplKey];
                    if (Array.isArray(tplVal)) {
                        inlineTemplates[tplKey] = tplVal;
                        inlineTemplateCount++;
                    }
                }
            }
            inlineTemplateCache = new WeakMap();
            regexRules = [];
            prefixBuckets = new Map();
            fallbackRuleIndices = [];
            if (Array.isArray(data.regex_rules)) {
                for (const rule of data.regex_rules) {
                    if (!rule || typeof rule.pattern !== "string" || typeof rule.replacement !== "string") continue;
                    try {
                        const idx = regexRules.length;
                        const safeFlags = (typeof rule.flags === "string" && rule.flags.indexOf("i") !== -1) ? "i" : "";
                        const compiledRe = safeFlags ? new RegExp(rule.pattern, safeFlags) : new RegExp(rule.pattern);
                        regexRules.push({ re: compiledRe, rep: rule.replacement });
                        const prefix = safeFlags ? null : extractLiteralPrefix2(rule.pattern);
                        if (prefix !== null) {
                            let bucket = prefixBuckets.get(prefix);
                            if (!bucket) {
                                bucket = [];
                                prefixBuckets.set(prefix, bucket);
                            }
                            bucket.push(idx);
                        } else {
                            fallbackRuleIndices.push(idx);
                        }
                    } catch (error) {
                        if (!(error instanceof SyntaxError)) throw error;
                    }
                }
            }
            revision++;
            ruleResults.clear();
            if (typeof _onDictionaryLoaded === "function") {
                _onDictionaryLoaded({ exact, reverse, regexRules, exemptionsList, inlineTemplates });
            }
        }

        function resolveDictionaryRule(text) {
            const cacheable = text.length <= 250;
            if (cacheable && ruleResults.has(text)) {
                const cached = ruleResults.get(text);
                ruleResults.delete(text);
                ruleResults.set(text, cached);
                return cached;
            }

            let result = null;
            const bucket = text.length >= 2 ? prefixBuckets.get(text.slice(0, 2)) : undefined;
            const fb = fallbackRuleIndices;
            let bi = 0;
            let fi = 0;
            const bLen = bucket ? bucket.length : 0;
            const fLen = fb.length;

            // Merge-scan prefix bucket and fallback indices in strictly ascending rule order
            while (bi < bLen || fi < fLen) {
                let idx;
                if (bi < bLen && (fi >= fLen || bucket[bi] < fb[fi])) {
                    idx = bucket[bi++];
                } else {
                    idx = fb[fi++];
                }
                const rule = regexRules[idx];
                if (rule.re.test(text)) {
                    result = text.replace(rule.re, rule.rep);
                    break;
                }
            }
            if (cacheable) {
                if (ruleResults.size >= RULE_CACHE_LIMIT) {
                    const oldestKey = ruleResults.keys().next().value;
                    if (oldestKey !== undefined) ruleResults.delete(oldestKey);
                }
                ruleResults.set(text, result);
            }
            return result;
        }

        function resolveReverseKey(mapObj, label, origHasFn) {
            const aliases = reverse[label];
            if (aliases !== undefined) {
                if (Array.isArray(aliases)) {
                    for (let i = 0; i < aliases.length; i++) {
                        const candidate = aliases[i];
                        if (typeof candidate === "string" && origHasFn.call(mapObj, candidate)) return candidate;
                    }
                } else if (typeof aliases === "string" && origHasFn.call(mapObj, aliases)) {
                    return aliases;
                }
            }
            const time = RE_TIME_REV.exec(label);
            if (!time) return undefined;
            const period = time[1] === "凌晨" || time[1] === "上午" ? " AM" : " PM";
            const enTime = time[2] + period;
            return origHasFn.call(mapObj, enTime) ? enTime : undefined;
        }

        function lookupLabel(map, label) {
            const origHasFn = mapProtoHooks.get(nativeMapProto)?.origHas || nativeMapHas;
            const origGetFn = mapProtoHooks.get(nativeMapProto)?.origGet || nativeMapGet;
            if (origHasFn.call(map, label) || typeof label !== "string") return origGetFn.call(map, label);
            const matchedKey = resolveReverseKey(map, label, origHasFn);
            return matchedKey !== undefined ? origGetFn.call(map, matchedKey) : undefined;
        }

        // Single-walk exclusion engine with folded data-no-translate protection & Shadow DOM host traversal
        function isInsideExcluded(node) {
            if (!node) return false;
            let curr = node.nodeType === 3 ? parentOrHost(node) : node;
            let safeUiSeen = false;
            while (curr && curr !== document.body && curr !== document.documentElement) {
                if (curr.nodeType === 1) {
                    const tag = curr.tagName;
                    const clsStr = typeof curr.className === "string" ? curr.className : "";
                    const hasAttrFn = typeof curr.hasAttribute === "function";

                    // Tier 1: absolute exclusion (cannot be bypassed by nested UI controls)
                    if (EXCLUDED_TAGS[tag] || curr.isContentEditable ||
                        (hasAttrFn && curr.hasAttribute("data-no-translate")) ||
                        (clsStr && RE_EXCLUDED_CLS.test(clsStr))) {
                        return true;
                    }

                    // Tier 2: safe UI controls allowed even inside Tier 3 editor wrappers
                    if (!safeUiSeen) {
                        if (tag === "BUTTON" || (clsStr && RE_EXCLUDED_UI_CLS.test(clsStr))) {
                            safeUiSeen = true;
                        } else if (typeof curr.getAttribute === "function") {
                            const role = curr.getAttribute("role");
                            if ((role && EXCLUDED_UI_ROLES[role]) || curr.getAttribute("data-testid") === "context-menu-popup") {
                                safeUiSeen = true;
                            }
                        }
                        if (!safeUiSeen && hasAttrFn && (
                            curr.hasAttribute("data-radix-popper-content-wrapper") ||
                            curr.hasAttribute("data-floating-ui-portal")
                        )) {
                            safeUiSeen = true;
                        }
                    }

                    // Tier 3: outer editor wrapper fallback exclusion
                    if (!safeUiSeen && clsStr && RE_EDITOR_CLS.test(clsStr)) {
                        return true;
                    }
                }
                curr = parentOrHost(curr);
            }
            return false;
        }

        function isElementExcludedForAttributes(element) {
            const tag = element.tagName;
            if (tag === "INPUT" || tag === "TEXTAREA") {
                if (element.isContentEditable) return true;
                if (typeof element.hasAttribute === "function" && element.hasAttribute("data-no-translate")) return true;
                const parent = element.parentElement || parentOrHost(element);
                return parent ? isInsideExcluded(parent) : false;
            }
            return isInsideExcluded(element);
        }

        function isAbsoluteExcludedNode(element) {
            let curr = element;
            while (curr && curr !== document.body && curr !== document.documentElement) {
                if (curr.nodeType === 1) {
                    const tag = curr.tagName;
                    if (EXCLUDED_TAGS[tag] && tag !== "INPUT" && tag !== "TEXTAREA") return true;
                    if (curr.isContentEditable) return true;
                    if (typeof curr.hasAttribute === "function" && curr.hasAttribute("data-no-translate")) return true;
                    const clsStr = typeof curr.className === "string" ? curr.className : "";
                    if (clsStr && RE_EXCLUDED_CLS.test(clsStr)) return true;
                }
                curr = parentOrHost(curr);
            }
            return false;
        }

        function isInsideProseFlow(node) {
            if (!node) return false;
            let curr = node.nodeType === 3 ? parentOrHost(node) : node;
            while (curr && curr !== document.body && curr !== document.documentElement) {
                if (curr.nodeType === 1) {
                    const tag = curr.tagName;
                    if (tag === "BUTTON" || tag === "NAV") return false;
                    if (typeof curr.getAttribute === "function") {
                        const role = curr.getAttribute("role");
                        if (role && PROSE_EXEMPT_ROLES[role]) return false;
                    }
                    const hasAttrFn = typeof curr.hasAttribute === "function";
                    if (hasAttrFn && curr.hasAttribute("aria-describedby")) return false;
                    const clsStr = typeof curr.className === "string" ? curr.className : "";
                    if (clsStr && RE_PROSE_EXEMPT_CLS.test(clsStr)) return false;
                    if (clsStr && RE_CURSOR_POINTER.test(clsStr)) {
                        const label = curr.textContent;
                        if (typeof label === "string" && label.length <= 32) return false;
                    }

                    if (tag === "ARTICLE" || (clsStr && RE_PROSE_CLS.test(clsStr)) ||
                        (hasAttrFn && curr.hasAttribute("data-message-id"))) {
                        return true;
                    }
                }
                curr = parentOrHost(curr);
            }
            return false;
        }

        function isInUIControlContext(node) {
            if (!node) return true;
            let curr = node.nodeType === 3 ? parentOrHost(node) : node;
            while (curr && curr !== document.body && curr !== document.documentElement) {
                if (curr.nodeType === 1) {
                    const tag = curr.tagName;
                    const clsStr = typeof curr.className === "string" ? curr.className : "";
                    const role = typeof curr.getAttribute === "function" ? curr.getAttribute("role") : null;
                    const hasAttrFn = typeof curr.hasAttribute === "function";

                    if (clsStr && RE_PROSE_CLS.test(clsStr)) {
                        return tag === "BUTTON" || role === "button" || (hasAttrFn && curr.hasAttribute("aria-describedby"));
                    }
                    if (UI_CONTEXT_TAGS[tag]) return true;
                    if (role && UI_CONTEXT_ROLES[role]) return true;
                    if (clsStr && RE_UI_CONTEXT_CLS.test(clsStr)) return true;
                    if (hasAttrFn && (
                        curr.hasAttribute("data-radix-popper-content-wrapper") ||
                        curr.hasAttribute("data-floating-ui-portal") ||
                        curr.hasAttribute("data-side") ||
                        curr.hasAttribute("data-tooltip") ||
                        curr.hasAttribute("data-tooltip-content") ||
                        curr.hasAttribute("title")
                    )) {
                        return true;
                    }
                    if (typeof curr.getAttribute === "function" && isContentOrTooltipSlot(curr.getAttribute("data-slot"))) {
                        return true;
                    }
                }
                curr = parentOrHost(curr);
            }
            return false;
        }

        // Single-walk combined context bitmask (excluded | prose | uiControl) for cache invalidation
        function getNodeContextMask(node, forAttributes) {
            if (!node) return CTX_UI;
            let startEl = node.nodeType === 3 ? parentOrHost(node) : node;
            let excluded = false;
            if (forAttributes && startEl && startEl.nodeType === 1 && (startEl.tagName === "INPUT" || startEl.tagName === "TEXTAREA")) {
                if (startEl.isContentEditable || (typeof startEl.hasAttribute === "function" && startEl.hasAttribute("data-no-translate"))) {
                    return CTX_EXCLUDED;
                }
                startEl = startEl.parentElement || parentOrHost(startEl);
                if (!startEl) return CTX_UI;
            }
            let curr = startEl;
            let safeUiSeen = false;
            let proseDecided = false;
            let inProse = false;
            let uiDecided = false;
            let inUI = false;
            while (curr && curr !== document.body && curr !== document.documentElement) {
                if (curr.nodeType === 1) {
                    const tag = curr.tagName;
                    const clsStr = typeof curr.className === "string" ? curr.className : "";
                    const hasAttrFn = typeof curr.hasAttribute === "function";
                    const hasGetAttr = typeof curr.getAttribute === "function";
                    const role = hasGetAttr ? curr.getAttribute("role") : null;

                    if (EXCLUDED_TAGS[tag] || curr.isContentEditable ||
                        (hasAttrFn && curr.hasAttribute("data-no-translate")) ||
                        (clsStr && RE_EXCLUDED_CLS.test(clsStr))) {
                        excluded = true;
                        break;
                    }
                    if (!safeUiSeen) {
                        if (tag === "BUTTON" || (clsStr && RE_EXCLUDED_UI_CLS.test(clsStr)) ||
                            (role && EXCLUDED_UI_ROLES[role]) ||
                            (hasGetAttr && curr.getAttribute("data-testid") === "context-menu-popup") ||
                            (hasAttrFn && (curr.hasAttribute("data-radix-popper-content-wrapper") || curr.hasAttribute("data-floating-ui-portal")))) {
                            safeUiSeen = true;
                        }
                    }
                    if (!safeUiSeen && clsStr && RE_EDITOR_CLS.test(clsStr)) {
                        excluded = true;
                        break;
                    }

                    if (!proseDecided) {
                        if (tag === "BUTTON" || tag === "NAV" ||
                            (role && PROSE_EXEMPT_ROLES[role]) ||
                            (hasAttrFn && curr.hasAttribute("aria-describedby")) ||
                            (clsStr && RE_PROSE_EXEMPT_CLS.test(clsStr))) {
                            proseDecided = true;
                            inProse = false;
                        } else if (clsStr && RE_CURSOR_POINTER.test(clsStr) && typeof curr.textContent === "string" && curr.textContent.length <= 32) {
                            proseDecided = true;
                            inProse = false;
                        } else if (tag === "ARTICLE" || (clsStr && RE_PROSE_CLS.test(clsStr)) ||
                            (hasAttrFn && curr.hasAttribute("data-message-id"))) {
                            proseDecided = true;
                            inProse = true;
                        }
                    }

                    if (!uiDecided) {
                        if (clsStr && RE_PROSE_CLS.test(clsStr)) {
                            uiDecided = true;
                            inUI = tag === "BUTTON" || role === "button" || (hasAttrFn && curr.hasAttribute("aria-describedby"));
                        } else if (UI_CONTEXT_TAGS[tag] ||
                            (role && UI_CONTEXT_ROLES[role]) ||
                            (clsStr && RE_UI_CONTEXT_CLS.test(clsStr)) ||
                            (hasAttrFn && (
                                curr.hasAttribute("data-radix-popper-content-wrapper") ||
                                curr.hasAttribute("data-floating-ui-portal") ||
                                curr.hasAttribute("data-side") ||
                                curr.hasAttribute("data-tooltip") ||
                                curr.hasAttribute("data-tooltip-content") ||
                                curr.hasAttribute("title")
                            )) ||
                            (hasGetAttr && isContentOrTooltipSlot(curr.getAttribute("data-slot")))) {
                            uiDecided = true;
                            inUI = true;
                        }
                    }
                }
                curr = parentOrHost(curr);
            }
            if (excluded) return CTX_EXCLUDED;
            return (inProse ? CTX_PROSE : 0) | (inUI ? CTX_UI : 0);
        }

        function isExempt(text) {
            if (!exemptionsList.length) return false;
            for (let i = 0; i < exemptionsList.length; i++) {
                if (text.indexOf(exemptionsList[i]) !== -1) return true;
            }
            return false;
        }

        function getTranslatedText(original, contextNode, preCtx) {
            if (contextNode === undefined) contextNode = null;
            if (!original || typeof original !== "string") return null;
            const trimmed = original.trim();
            if (!trimmed) return null;
            if (isExempt(original)) return null;
            if (isTechnicalEntity(trimmed)) return null;

            let inProseCache = preCtx !== undefined ? ((preCtx & CTX_PROSE) !== 0) : undefined;
            function checkInProse() {
                if (inProseCache === undefined) {
                    inProseCache = contextNode !== null && isInsideProseFlow(contextNode);
                }
                return inProseCache;
            }
            let inUIControlCache = preCtx !== undefined ? ((preCtx & CTX_UI) !== 0) : undefined;
            function checkInUIControl() {
                if (inUIControlCache === undefined) {
                    inUIControlCache = isInUIControlContext(contextNode);
                }
                return inUIControlCache;
            }

            // A. Context-sensitive disambiguation: Usage & Free
            if (trimmed === "Usage") {
                if (contextNode) {
                    const curr = contextNode.nodeType === 3 ? parentOrHost(contextNode) : contextNode;
                    let isHeader = false;
                    let chk = curr;
                    for (let depth = 0; depth < 3 && chk; depth++) {
                        if (chk.tagName && RE_HEADING_TAG.test(chk.tagName)) {
                            isHeader = true;
                            break;
                        }
                        chk = parentOrHost(chk);
                    }
                    let isDocCtx = false;
                    if (!isHeader) {
                        let dChk = curr;
                        let inQuota = false;
                        while (dChk && dChk !== document.body && dChk !== document.documentElement) {
                            if (dChk.nodeType === 1) {
                                const dCls = typeof dChk.className === "string" ? dChk.className : "";
                                if (dCls && RE_USAGE_CONTEXT_CLS.test(dCls)) {
                                    if (dCls.indexOf("quota") !== -1 || dCls.indexOf("metric") !== -1 || dCls.indexOf("usage-card") !== -1) {
                                        inQuota = true;
                                        break;
                                    }
                                    isDocCtx = true;
                                    break;
                                }
                                if (dChk.tagName === "ARTICLE" || (dCls && RE_PROSE_CLS.test(dCls))) {
                                    isDocCtx = true;
                                    break;
                                }
                                if (dChk.tagName === "SECTION" && getOriginalAttribute(dChk, "aria-label") === "Readme") {
                                    isDocCtx = true;
                                    break;
                                }
                            }
                            dChk = parentOrHost(dChk);
                        }
                        if (inQuota) isDocCtx = false;
                    }
                    if (isHeader) {
                        let sChk = curr;
                        for (let sd = 0; sd < 4 && sChk && sChk !== document.body && sChk !== document.documentElement; sd++) {
                            if (typeof sChk.textContent === "string" && sChk.textContent.length <= 600 &&
                                RE_USAGE_SETTINGS_CONTEXT.test(sChk.textContent)) {
                                return wrapWhitespace(original, trimmed, "用量");
                            }
                            sChk = parentOrHost(sChk);
                        }
                    }
                    if (isHeader || isDocCtx) {
                        return wrapWhitespace(original, trimmed, "使用说明");
                    }
                }
                return wrapWhitespace(original, trimmed, "用量");
            }
            if (trimmed === "Description" && contextNode && !checkInProse()) {
                let dChk = contextNode.nodeType === 3 ? parentOrHost(contextNode) : contextNode;
                for (let dd = 0; dd < 6 && dChk && dChk !== document.body && dChk !== document.documentElement; dd++) {
                    const dtc = typeof dChk.textContent === "string" ? dChk.textContent : "";
                    if (dtc.length > 1200) break;
                    if (RE_CTX_FEEDBACK_DESC.test(dtc)) {
                        return wrapWhitespace(original, trimmed, "问题描述");
                    }
                    dChk = parentOrHost(dChk);
                }
            }
            if (trimmed === "Free" && contextNode && !checkInProse()) {
                let fChk = contextNode.nodeType === 3 ? parentOrHost(contextNode) : contextNode;
                for (let fd = 0; fd < 4 && fChk && fChk !== document.body && fChk !== document.documentElement; fd++) {
                    if (typeof fChk.textContent === "string" && fChk.textContent.length <= 400 && RE_CTX_FREE_CONTEXT.test(fChk.textContent)) {
                        return wrapWhitespace(original, trimmed, "空闲可用");
                    }
                    fChk = parentOrHost(fChk);
                }
            }

            // B. Sliding window & quota refresh notices
            const mQuota = trimmed.match(RE_QUOTA_REFRESH);
            if (mQuota) {
                const qAct = mQuota[1].toLowerCase() === "reached" ? "达到" : "消耗了部分";
                const qScope = mQuota[2].toLowerCase() === "weekly" ? "本周额度" : " 5 小时滑动窗口额度";
                const qSuffix = qAct === "达到" ? "上限" : "";
                return wrapWhitespace(original, trimmed, "您已" + qAct + qScope + qSuffix + "，将在 " + formatDuration(mQuota[3]) + " 后完全刷新。");
            }

            // C. Remaining/used percentage, token ratio, and reset countdown
            if (trimmed === "% left" || trimmed === "%left") {
                return wrapWhitespace(original, trimmed, "% 剩余");
            }
            if (trimmed === "% used" || trimmed === "%used") {
                return wrapWhitespace(original, trimmed, "% 已用");
            }
            const mLeft = trimmed.match(RE_PCT_LEFT);
            if (mLeft) {
                return wrapWhitespace(original, trimmed, mLeft[1] + "% 剩余");
            }
            const mUsed = trimmed.match(RE_PCT_USED);
            if (mUsed) {
                return wrapWhitespace(original, trimmed, mUsed[1] + "% 已用");
            }
            const mCtxRatio = trimmed.match(RE_CTX_USED_RATIO);
            if (mCtxRatio && (RE_HAS_UNIT_SUFFIX.test(mCtxRatio[1]) || RE_HAS_UNIT_SUFFIX.test(mCtxRatio[2]) || mCtxRatio[3])) {
                return wrapWhitespace(original, trimmed, mCtxRatio[1] + " / " + mCtxRatio[2] + (mCtxRatio[3] ? " Token" : ""));
            }
            if ((trimmed === "used" || trimmed === "of") && contextNode && !checkInProse()) {
                let cChk = contextNode.nodeType === 3 ? parentOrHost(contextNode) : contextNode;
                for (let cd = 0; cd < 2 && cChk && cChk !== document.body && cChk !== document.documentElement; cd++) {
                    const tc = typeof cChk.textContent === "string" ? cChk.textContent : "";
                    if (tc.length <= 80) {
                        if (trimmed === "used" && tc.length <= 40 && RE_PCT_USED_SPLIT_CTX.test(tc)) {
                            return wrapWhitespace(original, trimmed, "已用");
                        }
                        if (trimmed === "of" && RE_CTX_OF_SPLIT_CTX.test(tc) && RE_HAS_UNIT_ANY.test(tc)) {
                            return wrapWhitespace(original, trimmed, "/");
                        }
                    }
                    cChk = parentOrHost(cChk);
                }
            }
            const mNumLeft = trimmed.match(RE_NUM_LEFT);
            if (mNumLeft) {
                return wrapWhitespace(original, trimmed, "剩余 " + mNumLeft[1]);
            }
            const mReset = trimmed.match(RE_RESETS_IN);
            if (mReset) {
                const resetTail = mReset[1];
                const mDH = resetTail.match(RE_RESET_DH_TAIL);
                if (mDH) {
                    return wrapWhitespace(original, trimmed, mDH[1] + "天" + mDH[2] + "小时后重置");
                }
                const mHM = resetTail.match(RE_RESET_HM_TAIL);
                if (mHM) {
                    return wrapWhitespace(original, trimmed, mHM[1] + "小时" + mHM[2] + "分钟后重置");
                }
                return wrapWhitespace(original, trimmed, formatDuration(resetTail) + "后重置");
            }

            // C2. Relative time expressions
            const lowerTrimmed = trimmed.toLowerCase();
            if (lowerTrimmed === "now" || lowerTrimmed === "just now") {
                return wrapWhitespace(original, trimmed, "刚刚");
            }
            if (lowerTrimmed === "yesterday") {
                return wrapWhitespace(original, trimmed, "昨天");
            }
            if (RE_LESS_THAN_MIN.test(trimmed) || lowerTrimmed === "less than a minute ago") {
                return wrapWhitespace(original, trimmed, "1 分钟内");
            }
            const mCompactTime = trimmed.match(RE_COMPACT_TIME);
            if (mCompactTime) {
                const u = mCompactTime[2].toLowerCase();
                const u0 = u[0];
                const unitZh = u0 === "s" ? "秒前"
                    : (u0 === "m" ? (u[1] === "o" ? "个月前" : "分钟前")
                    : (u0 === "h" ? "小时前"
                    : (u0 === "d" ? "天前"
                    : (u0 === "w" ? "周前" : "年前"))));
                return wrapWhitespace(original, trimmed, mCompactTime[1] + " " + unitZh);
            }

            // C3. Voice chat status
            const mVoiceChat = trimmed.match(RE_VOICE_CHAT);
            if (mVoiceChat) {
                const actZh = mVoiceChat[1].toLowerCase() === "started" ? "已开启语音对话" : "已结束语音对话";
                const sep = mVoiceChat[2] || "·";
                const timePart = mVoiceChat[3] ? (" " + sep + " " + mVoiceChat[3]) : "";
                return wrapWhitespace(original, trimmed, actZh + timePart);
            }

            // C4. Voice speed
            const mVoiceSpeedX = trimmed.match(RE_VOICE_SPEED);
            if (mVoiceSpeedX) {
                return wrapWhitespace(original, trimmed, "语速：" + mVoiceSpeedX[1] + "x");
            }

            // C5. Microphone mute/unmute
            const mMuteWithKey = trimmed.match(RE_MUTE_MIC);
            if (mMuteWithKey) {
                const mZh = mMuteWithKey[1].toLowerCase() === "mute" ? "静音麦克风" : "取消麦克风静音";
                const keyPart = mMuteWithKey[2] ? (" " + mMuteWithKey[2]) : "";
                return wrapWhitespace(original, trimmed, mZh + keyPart);
            }

            // C6. Icon-prefixed action buttons
            const mIconAction = trimmed.match(RE_ICON_ACTION);
            if (mIconAction) {
                return wrapWhitespace(original, trimmed, mIconAction[1] + ACTION_ZH_MAP[mIconAction[2].toLowerCase()]);
            }

            // C8. Edit-scope suffix
            const mEdits = trimmed.match(RE_EDITS);
            if (mEdits) {
                const prefix = mEdits[1];
                const editZh = mEdits[2].toLowerCase().indexOf("user") !== -1 ? "(用户编辑)" : "(所有智能体编辑)";
                const tPrefix = getTranslatedText(prefix, contextNode) || prefix;
                return wrapWhitespace(original, trimmed, tPrefix + " " + editZh);
            }

            // C11. Plan badge
            const mPlan = trimmed.match(RE_PLAN);
            if (mPlan && mPlan[1].length <= 35 && !RE_PLAN_BAD_WORDS.test(mPlan[1])) {
                const pName = mPlan[1].trim();
                const zhPlan = exact[pName] || pName.replace(/·\s*Trial$/i, "· 试用版");
                return wrapWhitespace(original, trimmed, "当前方案：" + zhPlan);
            }

            // C12. Disabled-while-running warnings
            const mCannotChange = trimmed.match(RE_CANNOT_CHANGE);
            if (mCannotChange) {
                const ccKey = mCannotChange[1].toLowerCase().replace(RE_SPACE_RUN, " ");
                return wrapWhitespace(original, trimmed, "智能体运行过程中无法更改" + CANNOT_CHANGE_MAP[ccKey]);
            }

            // C13. Legacy agreement prefix self-healing
            if (RE_LEGACY_AGREE.test(trimmed)) {
                return wrapWhitespace(original, trimmed, "使用本应用即表示您同意其");
            }

            // C14. Side conversation prefix
            const mSidePrefix = trimmed.match(RE_SIDE_PREFIX);
            if (mSidePrefix) {
                const sideVerb = !mSidePrefix[1] ? "侧边对话："
                    : (mSidePrefix[1].toLowerCase() === "delete" ? "删除侧边对话：" : "打开侧边对话：");
                return wrapWhitespace(original, trimmed, sideVerb + mSidePrefix[2]);
            }

            // C15. 12h time & combined schedule cadence
            const mAmPm = trimmed.match(RE_AMPM);
            if (mAmPm) {
                const t12 = formatTime12h(mAmPm[1], mAmPm[2], mAmPm[3]);
                if (t12) return wrapWhitespace(original, trimmed, t12);
            }
            const mSchedCombo = trimmed.match(RE_SCHED_COMBO);
            if (mSchedCombo) {
                const cadKey = mSchedCombo[1].toLowerCase().replace(RE_SPACE_RUN, " ");
                const cadZh = CADENCE_ZH_MAP[cadKey] || "每小时";
                const midWord = (mSchedCombo[2] && RE_AROUND.test(mSchedCombo[2])) ? "大约 " : "";
                const t12Combo = formatTime12h(mSchedCombo[3], mSchedCombo[4], mSchedCombo[5]);
                if (t12Combo) {
                    const tzSuffix = mSchedCombo[6] ? (" " + mSchedCombo[6]) : "";
                    return wrapWhitespace(original, trimmed, cadZh + " " + midWord + t12Combo + tzSuffix);
                }
            }

            // C16. Agent environment & next/last run schedule
            const mAgentEnv = trimmed.match(RE_AGENT_ENV);
            if (mAgentEnv) {
                return wrapWhitespace(original, trimmed, mAgentEnv[1] + " " + mAgentEnv[2] + " " + ENV_ZH_MAP[mAgentEnv[3].toLowerCase()]);
            }
            const mNextRun = trimmed.match(RE_NEXT_RUN);
            if (mNextRun) {
                const runDir = mNextRun[1].toLowerCase() === "next" ? "下次运行" : "上次运行";
                const sepWord = RE_NEXT_RUN_IN.test(trimmed.slice(0, trimmed.indexOf(mNextRun[2]))) ? "将于 " : "：";
                let tRest = formatDuration(mNextRun[2]) || mNextRun[2];
                const tmRest = mNextRun[2].match(RE_AMPM);
                if (tmRest) {
                    tRest = formatTime12h(tmRest[1], tmRest[2], tmRest[3]) || tRest;
                }
                return wrapWhitespace(original, trimmed, runDir + sepWord + tRest + (sepWord === "将于 " ? " 后执行" : ""));
            }

            if ((trimmed === "at" || trimmed === "on") && contextNode && !checkInProse()) {
                let schedParent = contextNode.nodeType === 3 ? parentOrHost(contextNode) : contextNode;
                for (let sd = 0; sd < 2 && schedParent && schedParent !== document.body && schedParent !== document.documentElement; sd++) {
                    const label = schedParent.textContent;
                    if (typeof label === "string" && label.length <= 160 && RE_SCHED_CONTEXT.test(label)) {
                        return wrapWhitespace(original, trimmed, trimmed === "at" ? "于" : "在");
                    }
                    schedParent = parentOrHost(schedParent);
                }
            }

            // C17. Model deprecation & plan notices
            const mThirdPartyNotice = trimmed.match(RE_THIRD_PARTY_NOTICE);
            if (mThirdPartyNotice) {
                return wrapWhitespace(
                    original, trimmed,
                    mThirdPartyNotice[1] + " 现已面向付费 Pro 和 Ultra 方案开放。自 " + formatEnglishDate(mThirdPartyNotice[2]) + "起，您当前的方案将不再提供第三方模型访问权限。"
                );
            }
            const mLeavingHydrogen = trimmed.match(RE_LEAVING_HYDROGEN);
            if (mLeavingHydrogen) {
                return wrapWhitespace(
                    original, trimmed,
                    "推荐改用 " + mLeavingHydrogen[1] + "，以更低的配额消耗获得更高质量。本模型将于 " + formatEnglishDate(mLeavingHydrogen[2]) + "下线。"
                );
            }
            const mModelRemoved = trimmed.match(RE_MODEL_REMOVED);
            if (mModelRemoved) {
                return wrapWhitespace(
                    original, trimmed,
                    mModelRemoved[1] + " 将于 " + formatEnglishDate(mModelRemoved[2]) + "从 Antigravity 中移除。"
                );
            }

            // C18. Show N more ...
            const mShowMore = trimmed.match(RE_SHOW_MORE_COUNT);
            if (mShowMore) {
                const moreCount = mShowMore[1];
                const rawNoun = mShowMore[2] ? mShowMore[2].trim() : "";
                const moreNounRaw = rawNoun ? rawNoun.toLowerCase().replace(RE_SPACE_RUN, " ") : "";
                const moreNounZh = moreNounRaw ? SHOW_MORE_NOUN_MAP[moreNounRaw] : "项";
                const moreEllipsis = mShowMore[3] || "";
                if (!moreNounZh) {
                    return wrapWhitespace(original, trimmed, "显示其余 " + moreCount + " 项 (" + rawNoun + ")" + moreEllipsis);
                }
                return wrapWhitespace(original, trimmed, "显示其余 " + moreCount + " " + moreNounZh + moreEllipsis);
            }

            // C19. Model group list & queue keybinding hints
            const mModelsInGroup = trimmed.match(RE_MODELS_IN_GROUP);
            if (mModelsInGroup) {
                return wrapWhitespace(original, trimmed, "该分组包含模型：" + mModelsInGroup[1]);
            }
            const mQueueKeyAct = trimmed.match(RE_QUEUE_KEY_ACTION);
            if (mQueueKeyAct) {
                const qActKey = mQueueKeyAct[2].toLowerCase().replace(RE_SPACE_RUN, " ");
                const qActZh = QUEUE_ACTION_ZH_MAP[qActKey];
                if (qActZh) {
                    return wrapWhitespace(original, trimmed, mQueueKeyAct[1] + " " + qActZh);
                }
            }

            // C20. Recommended prefix & enter-key actions
            const mRecPrefix = trimmed.match(RE_RECOMMENDED_PREFIX);
            if (mRecPrefix) {
                const recRest = mRecPrefix[1].trim();
                const tRecRest = getTranslatedText(recRest, contextNode) || recRest;
                return wrapWhitespace(original, trimmed, "（推荐）" + tRecRest);
            }
            const mEnterAct = trimmed.match(RE_ENTER_ACTION);
            if (mEnterAct) {
                const enterActZh = ENTER_ACTION_ZH_MAP[mEnterAct[1].toLowerCase()];
                if (enterActZh) {
                    return wrapWhitespace(original, trimmed, enterActZh + " " + mEnterAct[2]);
                }
            }

            // C21. Seasonal holiday notice
            const mHoliday = trimmed.match(RE_SMALL_HOLIDAY);
            if (mHoliday) {
                return wrapWhitespace(original, trimmed, "在 " + formatEnglishDate(mHoliday[1]) + "前显示节日小装饰效果");
            }

            // Single-word gate & prose isolation
            const isSingleWord = (trimmed.indexOf(" ") === -1 && trimmed.indexOf("\t") === -1 && trimmed.indexOf("\n") === -1);
            const isIsolatedStateWord = isSingleWord && RE_ISOLATED_STATE_WORD.test(trimmed);
            const blockSingleInProse = isSingleWord && !isIsolatedStateWord;

            // D. Exact lookup
            const exactHit = exact[trimmed];
            if (exactHit !== undefined) {
                if (blockSingleInProse) {
                    if (checkInProse()) return null;
                    if (HIGH_AMBIGUITY_SINGLE_WORDS[lowerTrimmed] && contextNode !== null && !checkInUIControl()) {
                        return null;
                    }
                }
                return wrapWhitespace(original, trimmed, exactHit);
            }

            // D2. Whitespace-collapsed lookup
            const collapsed = trimmed.replace(RE_SPACE_RUN, " ");
            if (collapsed !== trimmed && exact[collapsed] !== undefined) {
                if (blockSingleInProse && checkInProse()) return null;
                return wrapWhitespace(original, trimmed, exact[collapsed]);
            }

            // D3. Lowercase fallback lookup (outside prose, UI control or headless)
            let lowerHit = exact[lowerTrimmed];
            if (lowerHit === undefined) {
                const lowerCollapsed = collapsed.toLowerCase();
                if (lowerCollapsed !== lowerTrimmed) {
                    lowerHit = exact[lowerCollapsed];
                }
            }
            if (lowerHit !== undefined) {
                if (blockSingleInProse && checkInProse()) return null;
                if (!checkInProse() && (contextNode === null || checkInUIControl())) {
                    return wrapWhitespace(original, trimmed, lowerHit);
                }
            }

            if (blockSingleInProse && checkInProse()) {
                return null;
            }

            // D4. Action + shortcut key buttons
            const mActKey = trimmed.match(RE_ACT_KEY);
            if (mActKey) {
                const actKeyLower = mActKey[1].toLowerCase().replace(RE_SPACE_RUN, " ");
                return wrapWhitespace(original, trimmed, ACT_KEY_ZH_MAP[actKeyLower] + " " + mActKey[2]);
            }

            // E. Dictionary regex rules (>250 chars skipped outside UI controls)
            if (trimmed.length > 250 && !checkInUIControl()) {
                return null;
            }
            const matchedRule = resolveDictionaryRule(trimmed);
            return matchedRule === null ? null : wrapWhitespace(original, trimmed, matchedRule);
        }

        function nextValue(current, previous, context, allowed, ctxMask, attrName) {
            if (!current || !current.trim()) return null;
            const sameOutput = previous && previous.output === current;
            const source = sameOutput ? previous.source : current;
            const translated = allowed ? getTranslatedText(source, context, ctxMask) : null;
            const output = translated !== null ? translated : source;
            if (allowed && translated === null && samplerEnabled) {
                recordMissed(source.trim(), context, attrName, (ctxMask & CTX_PROSE) !== 0);
            }
            if (output === current && output === source) return null;
            return { source, output, revision, ctx: ctxMask };
        }

        function hideControlElement(ctrl) {
            if (!ctrl || !ctrl.style || ctrl === document.body || ctrl === document.documentElement) return;
            if (ctrl.style.getPropertyValue("display") === "none" && ctrl.style.getPropertyPriority("display") === "important") return;
            hiddenControls.push({
                el: ctrl,
                prevDisplay: ctrl.style.getPropertyValue("display"),
                prevPriority: ctrl.style.getPropertyPriority("display")
            });
            ctrl.style.setProperty("display", "none", "important");
        }

        function isSeasonalCloseButton(ctrl) {
            if (!ctrl || ctrl.nodeType !== 1 || ctrl === document.body || ctrl === document.documentElement) return false;
            const cText = (ctrl.textContent || "").trim();
            if (cText.length > RE_HIDE_SNOW_BTN_MAX_LEN) return false;
            return RE_HIDE_SNOW_CLOSE_ONLY.test(cText) || RE_HIDE_SNOW_BTN.test(cText);
        }

        function hideFloatingSnowByAttr(element) {
            if (!hideSnowButton || !element || element.nodeType !== 1 || isInsideProseFlow(element)) return;
            const ctrl = (typeof element.closest === "function") ? element.closest('button, [role="button"]') : null;
            if (ctrl) {
                if (isSeasonalCloseButton(ctrl)) hideControlElement(ctrl);
                return;
            }
            const elText = (element.textContent || "").trim();
            if (elText.length <= RE_HIDE_SNOW_BTN_MAX_LEN && element.childElementCount <= 2) {
                if (isSeasonalCloseButton(element)) {
                    hideControlElement(element);
                    return;
                }
                if (typeof element.querySelectorAll === "function") {
                    const btns = element.querySelectorAll('button, [role="button"]');
                    if (btns.length === 1 && isSeasonalCloseButton(btns[0])) {
                        hideControlElement(btns[0]);
                    }
                }
            }
        }

        function hideFloatingSnowPill(node, parent) {
            if (!hideSnowButton || isInsideProseFlow(node)) return;
            let ctrl = (typeof parent.closest === "function") ? parent.closest('button, [role="button"]') : null;
            if (!ctrl) {
                const pText = (parent.textContent || "").trim();
                if (pText.length <= RE_HIDE_SNOW_BTN_MAX_LEN && RE_HIDE_SNOW_BTN.test(pText)) {
                    ctrl = parent;
                    const gp = parent.parentElement;
                    if (gp && gp !== document.body && gp !== document.documentElement && gp.childElementCount <= 3) {
                        const gpText = (gp.textContent || "").trim();
                        if (gpText.length <= RE_HIDE_SNOW_BTN_MAX_LEN && RE_HIDE_SNOW_BTN.test(gpText)) ctrl = gp;
                    }
                }
            }
            if (ctrl) {
                const cText = (ctrl.textContent || "").trim();
                if (cText.length <= RE_HIDE_SNOW_BTN_MAX_LEN && RE_HIDE_SNOW_BTN.test(cText)) {
                    hideControlElement(ctrl);
                }
            }
            const tip = (typeof parent.closest === "function") ? parent.closest('[role="tooltip"]') : null;
            if (tip && tip.id && RE_SAFE_DOM_ID.test(tip.id)) {
                const scope = (typeof node.getRootNode === "function") ? node.getRootNode() : document;
                const sel = '[aria-describedby~="' + tip.id + '"]';
                let trigger = (scope && typeof scope.querySelector === "function") ? scope.querySelector(sel) : null;
                if (!trigger && scope !== document && typeof document.querySelector === "function") {
                    trigger = document.querySelector(sel);
                }
                if (trigger) hideFloatingSnowByAttr(trigger);
            }
        }

        function isInsideChatMessage(node) {
            let curr = node;
            while (curr && curr !== document.body && curr !== document.documentElement) {
                if (curr.nodeType === 1) {
                    if (typeof curr.hasAttribute === "function" && curr.hasAttribute("data-message-id")) {
                        return true;
                    }
                    const clsStr = typeof curr.className === "string" ? curr.className : "";
                    if (clsStr && RE_CHAT_PROSE_CLS.test(clsStr)) return true;
                }
                curr = parentOrHost(curr);
            }
            return false;
        }

        function isInlineSubtreeSafe(el, depth) {
            if (depth > 4 || !INLINE_TEMPLATE_CHILD_TAGS[el.tagName]) return null;
            if (el.isContentEditable || (typeof el.hasAttribute === "function" && el.hasAttribute("data-no-translate"))) {
                return null;
            }
            let hasLinkOrCode = el.tagName === "A" || el.tagName === "CODE";
            const children = el.childNodes;
            if (children) {
                if (children.length > 24) return null;
                for (let i = 0; i < children.length; i++) {
                    const ch = children[i];
                    if (ch.nodeType === 1) {
                        const res = isInlineSubtreeSafe(ch, depth + 1);
                        if (res === null) return null;
                        if (res) hasLinkOrCode = true;
                    } else if (ch.nodeType !== 3 && ch.nodeType !== 8) {
                        return null;
                    }
                }
            }
            return hasLinkOrCode;
        }

        function tryApplyInlineTemplate(el, force) {
            if (inlineTemplateCount === 0 || !el || el.nodeType !== 1 || !INLINE_TEMPLATE_TAGS[el.tagName]) return false;
            if (!force) {
                const cached = inlineTemplateCache.get(el);
                if (cached && cached.rev === revision) return cached.matched;
            }
            const children = el.childNodes;
            if (!children || children.length < 2 || children.length > 24) {
                inlineTemplateCache.set(el, { rev: revision, matched: false });
                return false;
            }
            let rawTotalLen = 0;
            let hasLinkOrCode = false;
            let slotIdx = 0;
            let sig = "";
            const textSlots = [];
            for (let i = 0; i < children.length; i++) {
                const ch = children[i];
                if (ch.nodeType === 3) {
                    const prev = normalizeRecord(textSources.get(ch));
                    const src = (prev && prev.output === ch.data) ? prev.source : ch.data;
                    rawTotalLen += src.length;
                    if (rawTotalLen > 1200) {
                        inlineTemplateCache.set(el, { rev: revision, matched: false });
                        return false;
                    }
                    sig += src.replace(RE_SPACE_RUN, " ");
                    const trimmed = src.trim();
                    if (trimmed) textSlots.push({ node: ch, source: src, trimmed });
                } else if (ch.nodeType === 1) {
                    const subHas = isInlineSubtreeSafe(ch, 1);
                    if (subHas === null) {
                        inlineTemplateCache.set(el, { rev: revision, matched: false });
                        return false;
                    }
                    if (subHas) hasLinkOrCode = true;
                    rawTotalLen += (ch.textContent || "").length;
                    if (rawTotalLen > 1200) {
                        inlineTemplateCache.set(el, { rev: revision, matched: false });
                        return false;
                    }
                    sig += "{{" + (slotIdx++) + "}}";
                } else if (ch.nodeType !== 8) {
                    inlineTemplateCache.set(el, { rev: revision, matched: false });
                    return false;
                }
            }
            const finalSig = sig.trim().replace(RE_SPACE_RUN, " ");
            const reps = hasLinkOrCode && textSlots.length > 0 ? inlineTemplates[finalSig] : undefined;
            if (!Array.isArray(reps) || reps.length !== textSlots.length) {
                inlineTemplateCache.set(el, { rev: revision, matched: false });
                return false;
            }
            const ctxMask = getNodeContextMask(el, false);
            if ((ctxMask & CTX_EXCLUDED) !== 0 || isInsideChatMessage(el)) {
                inlineTemplateCache.set(el, { rev: revision, matched: false });
                return false;
            }
            const nextValues = new Array(reps.length);
            for (let i = 0; i < reps.length; i++) {
                const rawRep = reps[i];
                if (typeof rawRep !== "string") {
                    inlineTemplateCache.set(el, { rev: revision, matched: false });
                    return false;
                }
                const slot = textSlots[i];
                let nextVal = rawRep;
                if (rawRep !== "" && rawRep.trim() === rawRep) {
                    nextVal = wrapWhitespace(slot.source, slot.trimmed, rawRep);
                    if (RE_LEADING_CJK_NO_SPACE.test(rawRep)) nextVal = nextVal.trimStart();
                    if (RE_TRAILING_CJK_NO_SPACE.test(rawRep)) nextVal = nextVal.trimEnd();
                }
                nextValues[i] = nextVal;
            }
            for (let i = 0; i < textSlots.length; i++) {
                const slot = textSlots[i];
                const nextData = nextValues[i];
                textSources.set(slot.node, { source: slot.source, output: nextData, revision, ctx: ctxMask, inline: true });
                if (slot.node.data !== nextData) slot.node.data = nextData;
            }
            inlineTemplateCache.set(el, { rev: revision, matched: true });
            return true;
        }

        function translateTextNode(node, force) {
            const previous = normalizeRecord(textSources.get(node));
            const current = node.data;
            const parent = node.parentElement || parentOrHost(node);
            if (!parent || (parent.nodeType !== 1 && parent.nodeType !== 11) || (!previous && !/\S/.test(current))) return;

            const ctxMask = getNodeContextMask(node, false);
            const allowed = (ctxMask & CTX_EXCLUDED) === 0;
            if (previous && previous.inline && previous.output === current && previous.revision === revision &&
                allowed && previous.ctx === ctxMask && !isInsideChatMessage(node)) {
                return;
            }
            if (!force && previous && previous.output === current && previous.revision === revision &&
                allowed && previous.ctx === ctxMask) {
                return;
            }
            if (allowed && RE_HIDE_SNOW_BTN.test(current.trim())) {
                hideFloatingSnowPill(node, parent);
            }
            const result = nextValue(current, previous, node, allowed, ctxMask, null);
            if (!result || result.source === result.output) textSources.delete(node);
            else textSources.set(node, result);
            if (result && current !== result.output) node.data = result.output;
        }

        function translateAttributes(element, names, force) {
            let sources = attributeSources.get(element);
            let ctxMask;
            let allowed;
            let removed = false;

            for (let i = 0; i < names.length; i++) {
                const name = names[i];
                if (!isLabelAttrAllowedOnElement(element, name)) continue;
                const rawPrev = sources ? sources[name] : undefined;
                const previous = normalizeRecord(rawPrev);
                const current = element.getAttribute(name);
                if (!current) {
                    if (rawPrev !== undefined) {
                        delete sources[name];
                        removed = true;
                    }
                    continue;
                }
                if (ctxMask === undefined) {
                    ctxMask = getNodeContextMask(element, true);
                    allowed = (ctxMask & CTX_EXCLUDED) === 0;
                }
                if (allowed && hideSnowButton &&
                    (name === "aria-label" || name === "title" || name === "data-tooltip-content" || name === "data-tooltip") &&
                    RE_HIDE_SNOW_BTN.test(current.trim())) {
                    hideFloatingSnowByAttr(element);
                }
                if (!force && previous && previous.output === current && previous.revision === revision &&
                    allowed && previous.ctx === ctxMask) {
                    continue;
                }

                const result = nextValue(current, previous, element, allowed, ctxMask, name);
                if (result && result.source !== result.output) {
                    if (!sources) {
                        sources = Object.create(null);
                        attributeSources.set(element, sources);
                    }
                    sources[name] = result;
                } else if (rawPrev !== undefined) {
                    delete sources[name];
                    removed = true;
                }
                if (result && current !== result.output) element.setAttribute(name, result.output);
            }

            if (removed && sources && isEmptyObject(sources)) {
                attributeSources.delete(element);
            }
        }

        function translateNode(node, force, walkOpts) {
            if (node.nodeType === 3) {
                translateTextNode(node, force);
            } else if (node.nodeType === 1) {
                if (node.hasAttributes()) translateAttributes(node, LABEL_ATTRIBUTES, force);
                if (inlineTemplateCount > 0 && !(walkOpts && walkOpts.restoreMode)) tryApplyInlineTemplate(node, force);
                if (node.shadowRoot && node.shadowRoot.mode === "open") attachShadowRoot(node, walkOpts);
            }
        }

        function isUrgentElement(el) {
            if (!el || el.nodeType !== 1) return false;
            const tag = el.tagName;
            if (tag === "BUTTON" || tag === "NAV" || tag === "LABEL" || tag === "LEGEND") return true;
            const hasAttrFn = typeof el.hasAttribute === "function";
            if (hasAttrFn && (
                el.hasAttribute("data-radix-popper-content-wrapper") ||
                el.hasAttribute("data-floating-ui-portal") ||
                el.hasAttribute("data-side") ||
                el.hasAttribute("data-tooltip") ||
                el.hasAttribute("data-tooltip-content") ||
                el.hasAttribute("aria-haspopup")
            )) {
                return true;
            }
            if (typeof el.getAttribute === "function") {
                const role = el.getAttribute("role");
                if (role && URGENT_ROLES[role]) return true;
                const slot = el.getAttribute("data-slot");
                if (slot === "tooltip-content" || slot === "select-trigger") return true;
                if (el.getAttribute("data-testid") === "context-menu-popup") return true;
            }
            const clsStr = typeof el.className === "string" ? el.className : "";
            return !!(clsStr && (RE_EXCLUDED_UI_CLS.test(clsStr) || RE_UI_CONTEXT_CLS.test(clsStr)));
        }

        function acceptNormalWalkNode(node) {
            if (node.nodeType === 3) {
                const parent = parentOrHost(node);
                if (!parent || (parent.nodeType !== 1 && parent.nodeType !== 11)) return FILTER_SKIP;
                const pTag = parent.tagName;
                if (pTag === "TEXTAREA" || pTag === "INPUT") return FILTER_REJECT;
                return /\S/.test(node.data) || textSources.has(node) ? FILTER_ACCEPT : FILTER_SKIP;
            }
            if (node.nodeType === 1) {
                const tag = node.tagName;
                if (EXCLUDED_TAGS[tag]) {
                    if (tag === "INPUT" || tag === "TEXTAREA") {
                        return node.hasAttributes() ? FILTER_ACCEPT : FILTER_SKIP;
                    }
                    return FILTER_REJECT;
                }
                if (node.isContentEditable) return FILTER_REJECT;
                if (typeof node.hasAttribute === "function" && node.hasAttribute("data-no-translate")) {
                    return FILTER_REJECT;
                }
                const cls = typeof node.className === "string" ? node.className : "";
                if (cls && RE_EXCLUDED_CLS.test(cls)) return FILTER_REJECT;
                if (inlineTemplateCount > 0 && INLINE_TEMPLATE_TAGS[tag]) return FILTER_ACCEPT;
                return (node.hasAttributes() || (node.shadowRoot && node.shadowRoot.mode === "open")) ? FILTER_ACCEPT : FILTER_SKIP;
            }
            return FILTER_SKIP;
        }

        function acceptRestoreWalkNode(node) {
            if (node.nodeType === 3) {
                return textSources.has(node) || /\S/.test(node.data) ? FILTER_ACCEPT : FILTER_SKIP;
            }
            if (node.nodeType === 1) {
                return (node.hasAttributes() || (node.shadowRoot && node.shadowRoot.mode === "open")) ? FILTER_ACCEPT : FILTER_SKIP;
            }
            return FILTER_SKIP;
        }

        function queueWalk(node, opts) {
            if (!node) return;
            const force = !!(opts && opts.force);
            const urgent = !!(opts && opts.urgent) || (node.nodeType === 1 && isUrgentElement(node));
            const restoreMode = !!(opts && opts.restoreMode);

            if (node.nodeType === 3) {
                if (isTracked(node)) translateTextNode(node, force);
                return;
            }
            if (node.nodeType !== 1 || !isTracked(node)) return;
            if (!restoreMode && isAbsoluteExcludedNode(node)) return;

            const existing = queuedRoots.get(node);
            if (existing && !existing.cancelled) {
                if (restoreMode) existing.restoreMode = true;
                if (force) existing.force = true;
                if (existing.walker) {
                    existing.revisit = true;
                    existing.revisitForce = existing.revisitForce || force;
                } else if (urgent && !existing.urgent) {
                    existing.cancelled = true;
                    const promoted = {
                        root: node,
                        walker: null,
                        started: false,
                        revisit: false,
                        revisitForce: false,
                        force: existing.force || force,
                        urgent: true,
                        restoreMode: existing.restoreMode || restoreMode,
                        cancelled: false
                    };
                    queuedRoots.set(node, promoted);
                    urgentWalks.push(promoted);
                }
                return;
            }

            // Coalesce into an unstarted ancestor walk unless an urgent control needs priority over a non-urgent ancestor
            let anc = parentOrHost(node);
            while (anc && anc.nodeType === 1) {
                const ancWalk = queuedRoots.get(anc);
                if (ancWalk && !ancWalk.cancelled && !ancWalk.started) {
                    if (!urgent || ancWalk.urgent) {
                        if (restoreMode) ancWalk.restoreMode = true;
                        if (force) ancWalk.force = true;
                        return;
                    }
                    break;
                }
                if (anc === root || observedRoots.indexOf(anc) !== -1) break;
                anc = parentOrHost(anc);
            }

            const walk = {
                root: node,
                walker: null,
                started: false,
                revisit: false,
                revisitForce: false,
                force,
                urgent,
                restoreMode,
                cancelled: false
            };
            queuedRoots.set(node, walk);
            if (urgent) urgentWalks.push(walk);
            else normalWalks.push(walk);
        }

        function affectsContext(record, preRawAria, postRawAria) {
            const name = record.attributeName;
            const before = record.oldValue;
            const after = record.target.getAttribute(name);
            if (PURE_LABEL_PRESENCE.has(name)) return false;
            if (name === "aria-label") {
                return record.target.tagName === "SECTION" && ((preRawAria === "Readme") !== (postRawAria === "Readme"));
            }
            if (before === after) return false;
            if (CONTEXT_PRESENCE.has(name) || CONTEXT_STATE_PRESENCE.has(name)) {
                return (before === null) !== (after === null);
            }
            if (name === "class") {
                for (let i = 0; i < CONTEXT_CLASS_PATTERNS.length; i++) {
                    if (CONTEXT_CLASS_PATTERNS[i].test(before || "") !== CONTEXT_CLASS_PATTERNS[i].test(after || "")) {
                        return true;
                    }
                }
                return false;
            }
            if (name === "data-slot") return isContentOrTooltipSlot(before) !== isContentOrTooltipSlot(after);
            if (name === "data-testid") return (before === "context-menu-popup") !== (after === "context-menu-popup");
            return CONTEXT_VALUE_SET.has(name);
        }

        function recheckScheduleSiblings(node) {
            const parent = parentOrHost(node);
            if (!parent || parent.nodeType !== 1) return;
            const children = parent.childNodes;
            if (!children || children.length > 16) return;
            const tc = parent.textContent;
            if (typeof tc !== "string" || tc.length > 400) return;
            const isSched = tc.length <= 160 && RE_SCHED_CONTEXT.test(tc);
            const isCtxWin = tc.length <= 80 && (RE_PCT_USED_SPLIT_CTX.test(tc) || RE_CTX_OF_SPLIT_CTX.test(tc));
            const isFreeCtx = RE_CTX_FREE_CONTEXT.test(tc);
            if (!isSched && !isCtxWin && !isFreeCtx) return;
            for (let i = 0; i < children.length; i++) {
                const ch = children[i];
                if (ch !== node && ch.nodeType === 3) {
                    const t = ch.data && ch.data.trim();
                    const prevRec = isFreeCtx ? normalizeRecord(textSources.get(ch)) : null;
                    if ((isSched && (t === "at" || t === "on")) ||
                        (isCtxWin && (t === "used" || t === "of" || t === "% used" || t === "%used")) ||
                        (isFreeCtx && (t === "Free" || (prevRec && prevRec.source === "Free" && prevRec.output !== "空闲可用")))) {
                        translateTextNode(ch, true);
                    }
                }
            }
        }

        function advanceMutation() {
            const batch = mutations.peek();
            const record = batch.records[batch.index];
            if (record.type === "childList" && batch.addedIndex < record.addedNodes.length) {
                const added = record.addedNodes[batch.addedIndex++];
                const tp = inlineTemplateCount > 0 ? parentOrHost(added) : null;
                const canInline = !!(tp && tp.nodeType === 1 && INLINE_TEMPLATE_TAGS[tp.tagName]);
                if (canInline) inlineTemplateCache.delete(tp);
                if (added.nodeType === 3) {
                    if (isTracked(added)) {
                        if (!canInline || !tryApplyInlineTemplate(tp, true)) {
                            translateTextNode(added, false);
                            recheckScheduleSiblings(added);
                        }
                    }
                } else if (added.nodeType === 1) {
                    if (canInline) tryApplyInlineTemplate(tp, true);
                    queueWalk(added, { force: false });
                    recheckScheduleSiblings(added);
                }
                if (batch.addedIndex < record.addedNodes.length) return;
            } else if (isTracked(record.target)) {
                if (record.type === "characterData") {
                    const prevText = normalizeRecord(textSources.get(record.target));
                    if (!prevText || prevText.output !== record.target.data || prevText.revision !== revision) {
                        const tp = inlineTemplateCount > 0 ? parentOrHost(record.target) : null;
                        const canInline = !!(tp && tp.nodeType === 1 && INLINE_TEMPLATE_TAGS[tp.tagName]);
                        if (canInline) inlineTemplateCache.delete(tp);
                        if (!canInline || !tryApplyInlineTemplate(tp, true)) {
                            translateTextNode(record.target, false);
                            recheckScheduleSiblings(record.target);
                        }
                    }
                } else if (record.type === "attributes") {
                    const attrName = record.attributeName;
                    const isSectionAria = attrName === "aria-label" && record.target.tagName === "SECTION";
                    const preRawAria = isSectionAria
                        ? (record.oldValue !== null && record.oldValue !== undefined
                            ? record.oldValue
                            : getOriginalAttribute(record.target, "aria-label"))
                        : null;
                    let isSelfEcho = false;
                    if (LABEL_NAMES.has(attrName) && isLabelAttrAllowedOnElement(record.target, attrName)) {
                        const attrStore = attributeSources.get(record.target);
                        const prevAttr = attrStore ? normalizeRecord(attrStore[attrName]) : undefined;
                        const currAttr = record.target.getAttribute(attrName);
                        if (prevAttr && prevAttr.output === currAttr && prevAttr.revision === revision) {
                            isSelfEcho = true;
                        } else {
                            translateAttributes(record.target, [attrName], false);
                        }
                    }
                    const postRawAria = isSectionAria ? getOriginalAttribute(record.target, "aria-label") : null;
                    if (!isSelfEcho && affectsContext(record, preRawAria, postRawAria)) {
                        queueWalk(record.target, {
                            urgent: true,
                            force: true,
                            restoreMode: isInsideExcluded(record.target)
                        });
                    }
                }
            }

            batch.index++;
            batch.addedIndex = 0;
            if (batch.index >= batch.records.length) {
                mutations.shift();
            }
        }

        function advanceWalk(queue) {
            const walk = queue.peek();
            if (!walk || walk.cancelled || !isTracked(walk.root)) {
                queue.shift();
                if (walk && queuedRoots.get(walk.root) === walk) queuedRoots.delete(walk.root);
                return 0;
            }

            let workDone = 0;
            if (!walk.started) {
                walk.started = true;
                if (!walk.restoreMode && isAbsoluteExcludedNode(walk.root)) {
                    queue.shift();
                    if (queuedRoots.get(walk.root) === walk) queuedRoots.delete(walk.root);
                    return 1;
                }
                if (walk.root.hasAttributes()) {
                    translateAttributes(walk.root, LABEL_ATTRIBUTES, walk.force);
                    workDone++;
                }
                if (inlineTemplateCount > 0 && !walk.restoreMode && tryApplyInlineTemplate(walk.root, walk.force)) {
                    workDone++;
                }
                if (walk.root.shadowRoot && walk.root.shadowRoot.mode === "open") {
                    attachShadowRoot(walk.root, walk);
                }
                const rootTag = walk.root.tagName;
                if (walk.root.firstChild !== null && (walk.restoreMode || (rootTag !== "INPUT" && rootTag !== "TEXTAREA"))) {
                    walk.walker = document.createTreeWalker(
                        walk.root,
                        elementAndText,
                        walk.restoreMode ? acceptRestoreWalkNode : acceptNormalWalkNode,
                        false
                    );
                } else {
                    queue.shift();
                    if (queuedRoots.get(walk.root) === walk) queuedRoots.delete(walk.root);
                    return Math.max(1, workDone);
                }
            }

            // Guard against currentNode removal/move between animation frames
            if (walk.walker.currentNode && !walk.root.contains(walk.walker.currentNode)) {
                walk.walker.currentNode = walk.root;
            }

            const steps = queue.length > 1 ? WALK_QUANTUM : 1;
            for (let s = 0; s < steps; s++) {
                const node = walk.walker.nextNode();
                if (node) {
                    translateNode(node, walk.force, walk);
                    workDone++;
                } else {
                    if (walk.revisit) {
                        walk.started = false;
                        walk.walker = null;
                        walk.revisit = false;
                        walk.force = walk.force || walk.revisitForce;
                        walk.revisitForce = false;
                        queue.rotate();
                    } else {
                        queue.shift();
                        if (queuedRoots.get(walk.root) === walk) queuedRoots.delete(walk.root);
                    }
                    return Math.max(1, workDone);
                }
            }
            if (queue.length > 1) queue.rotate();
            return Math.max(1, workDone);
        }

        function schedule() {
            if (frame !== null || stopped) return;
            if (typeof view.requestAnimationFrame === "function") {
                frameUsesRaf = true;
                frame = view.requestAnimationFrame(drain);
            } else {
                frameUsesRaf = false;
                frame = view.setTimeout(drain, 16);
            }
        }

        function drainBudget(budgetMs, workLimit) {
            const deadline = view.performance.now() + budgetMs;
            let work = 0;
            let urgentRan = false;
            while (work < workLimit) {
                if (!mutations.length && !urgentWalks.length && !normalWalks.length) {
                    forceUrgentFirst = false;
                    return;
                }
                if (urgentWalks.length && (forceUrgentFirst || !mutations.length || mutationStreak >= MUTATION_BURST_LIMIT) &&
                    (!normalWalks.length || urgentStreak < URGENT_BURST_LIMIT)) {
                    forceUrgentFirst = false;
                    mutationStreak = 0;
                    urgentStreak++;
                    urgentRan = true;
                    work += advanceWalk(urgentWalks);
                } else if (mutations.length) {
                    mutationStreak++;
                    advanceMutation();
                    work++;
                } else if (urgentWalks.length && (!normalWalks.length || urgentStreak < URGENT_BURST_LIMIT)) {
                    mutationStreak = 0;
                    urgentStreak++;
                    urgentRan = true;
                    work += advanceWalk(urgentWalks);
                } else if (normalWalks.length) {
                    mutationStreak = 0;
                    urgentStreak = 0;
                    work += advanceWalk(normalWalks);
                }
                if (view.performance.now() >= deadline) break;
            }
            if (urgentWalks.length && !urgentRan) {
                forceUrgentFirst = true;
            }
        }

        function drain() {
            frame = null;
            if (stopped) return;
            drainBudget(FRAME_BUDGET_MS, FRAME_WORK_LIMIT);
            if (mutations.length || urgentWalks.length || normalWalks.length) schedule();
        }

        function isPrepaintElement(el) {
            if (!el || el.nodeType !== 1) return false;
            if (isUrgentElement(el)) return true;
            if (el.tagName === "P") return false;
            if (typeof el.getAttribute === "function") {
                const tid = el.getAttribute("data-testid") || "";
                if (tid && RE_PREPAINT_TESTID.test(tid)) return true;
            }
            if (typeof el.closest === "function" && el.closest(PREPAINT_CLOSEST_SEL)) {
                return true;
            }
            if (el.childElementCount > 0 && el.childElementCount <= 4 && el.firstElementChild && isUrgentElement(el.firstElementChild)) {
                return true;
            }
            return false;
        }

        function hasUrgentMutation(records) {
            if (!records || !records.length) return false;
            const recLimit = Math.min(records.length, 24);
            for (let i = 0; i < recLimit; i++) {
                const r = records[i];
                if (r.type === "characterData") {
                    const t = r.target;
                    if (!t || !isTracked(t)) continue;
                    const prevText = normalizeRecord(textSources.get(t));
                    if (prevText && prevText.output === t.data && prevText.revision === revision) continue;
                    if (isInsideExcluded(t) || isInsideProseFlow(t)) continue;
                    return true;
                }
                if (r.type === "attributes" && LABEL_NAMES.has(r.attributeName) && isLabelAttrAllowedOnElement(r.target, r.attributeName)) {
                    const t = r.target;
                    if (!t || !isTracked(t)) continue;
                    const attrStore = attributeSources.get(t);
                    const prevAttr = attrStore ? normalizeRecord(attrStore[r.attributeName]) : undefined;
                    if (prevAttr && prevAttr.output === t.getAttribute(r.attributeName) && prevAttr.revision === revision) continue;
                    return true;
                }
                if (r.type === "childList" && r.addedNodes.length > 0) {
                    const nodeLimit = Math.min(r.addedNodes.length, 12);
                    for (let j = 0; j < nodeLimit; j++) {
                        if (isPrepaintElement(r.addedNodes[j])) return true;
                    }
                }
            }
            return false;
        }

        const observer = new view.MutationObserver((records) => {
            if (!records.length || stopped) return;
            const wasIdle = frame === null && !mutations.length && !urgentWalks.length && !normalWalks.length;
            mutations.push({ records, index: 0, addedIndex: 0 });
            if (hasUrgentMutation(records)) {
                if (wasIdle) {
                    drainBudget(PREPAINT_BUDGET_MS, PREPAINT_WORK_LIMIT);
                } else {
                    drainBudget(INTERRUPT_BUDGET_MS, INTERRUPT_WORK_LIMIT);
                }
            }
            if (mutations.length || urgentWalks.length || normalWalks.length) {
                schedule();
            }
        });

        function refresh() {
            if (stopped) return;
            // Preserve live pending urgent walks so route refreshes never drop open dialogs/menus
            const keptUrgent = [];
            while (urgentWalks.length) {
                const w = urgentWalks.shift();
                if (w && !w.cancelled && isTracked(w.root)) {
                    w.force = true;
                    if (w.walker) {
                        w.revisit = true;
                        w.revisitForce = true;
                    }
                    keptUrgent.push(w);
                }
            }
            normalWalks.clear();
            queuedRoots = new WeakMap();
            urgentStreak = 0;
            mutationStreak = 0;
            for (let i = 0; i < keptUrgent.length; i++) {
                queuedRoots.set(keptUrgent[i].root, keptUrgent[i]);
                urgentWalks.push(keptUrgent[i]);
            }
            for (let i = 0; i < observedRoots.length; i++) {
                queueWalk(observedRoots[i], { force: true, urgent: false });
            }
            for (let i = activeShadows.length - 1; i >= 0; i--) {
                const sr = activeShadows[i];
                if (!sr || !sr.host || !isTracked(sr.host)) {
                    activeShadows.splice(i, 1);
                    shadowCount = Math.max(0, shadowCount - 1);
                    continue;
                }
                for (let ch = sr.firstChild; ch; ch = ch.nextSibling) {
                    queueWalk(ch, { force: true, urgent: false });
                }
            }
            drainBudget(PREPAINT_BUDGET_MS, PREPAINT_WORK_LIMIT);
            if (mutations.length || urgentWalks.length || normalWalks.length) {
                schedule();
            }
        }

        function reload(nextDictionary) {
            if (stopped) return;
            loadDictionary(nextDictionary);
            refresh();
        }

        const releaseMapHook = patchMapPrototype
            ? acquireMapPrototypeHook(view, resolveReverseKey)
            : null;

        function stop() {
            if (stopped) return;
            stopped = true;
            observer.disconnect();
            if (frame !== null) {
                if (frameUsesRaf && typeof view.cancelAnimationFrame === "function") {
                    view.cancelAnimationFrame(frame);
                } else {
                    view.clearTimeout(frame);
                }
                frame = null;
            }
            urgentWalks.clear();
            normalWalks.clear();
            mutations.clear();
            activeShadows.length = 0;
            shadowCount = 0;
            queuedRoots = new WeakMap();
            ruleResults.clear();
            inlineTemplateCache = new WeakMap();
            missedMap.clear();
            samplerEnabled = false;
            forceUrgentFirst = false;
            mutationStreak = 0;
            if (releaseMapHook) releaseMapHook();
            for (let i = 0; i < hiddenControls.length; i++) {
                const rec = hiddenControls[i];
                try {
                    if (rec.prevDisplay) rec.el.style.setProperty("display", rec.prevDisplay, rec.prevPriority || "");
                    else rec.el.style.removeProperty("display");
                } catch (e) {}
            }
            hiddenControls.length = 0;
            if (!preserveSourcesOnStop) {
                preservedRootStores.delete(root);
                textSources = new WeakMap();
                attributeSources = new WeakMap();
            }
        }

        loadDictionary(dictionary);
        const observeOpts = {
            subtree: true,
            childList: true,
            characterData: true,
            attributes: true,
            attributeOldValue: true,
            attributeFilter: OBSERVED_ATTRIBUTES
        };
        for (let i = 0; i < observedRoots.length; i++) {
            observer.observe(observedRoots[i], observeOpts);
        }
        refresh();

        return {
            reload,
            refresh,
            stop,
            lookupLabel,
            translateText(text, context = null) { return getTranslatedText(text, context); },
            enableMissSampler(on) { samplerEnabled = Boolean(on); return samplerEnabled; },
            dumpMissed() { return Array.from(missedMap.values()); },
            clearMissed() { missedMap.clear(); }
        };
    }

    global.LiveI18n = Object.freeze({ start });

    // Auto-start ONLY in Electron/legacy injected mode when __ANTIGRAVITY_I18N_DATA__ is already defined
    if (typeof window !== "undefined" &&
        window.__ANTIGRAVITY_I18N_DATA__ !== undefined &&
        !window.__ANTIGRAVITY_DISABLE_AUTOSTART__ &&
        typeof document !== "undefined") {

        if (typeof window.__antigravity_cleanup_i18n === "function") {
            try {
                window.__antigravity_cleanup_i18n();
            } catch (e) {
                if (typeof console !== "undefined" && console.error) {
                    console.error("[Antigravity i18n] Error executing previous cleanup:", e);
                }
            }
        }

        const autoRoot = document.documentElement || document.body;
        if (autoRoot && autoRoot.ownerDocument && autoRoot.ownerDocument.defaultView) {
            window.__ANTIGRAVITY_ORIG_TEXT_STORE__ = window.__ANTIGRAVITY_ORIG_TEXT_STORE__ || new WeakMap();
            window.__ANTIGRAVITY_ORIG_ATTR_STORE__ = window.__ANTIGRAVITY_ORIG_ATTR_STORE__ || new WeakMap();

            function publishLegacyGlobals(compiled) {
                window.__ANTIGRAVITY_EXACT__ = compiled.exact;
                window.__ANTIGRAVITY_REVERSE_MAP__ = compiled.reverse;
                window.__ANTIGRAVITY_REGEX_RULES__ = compiled.regexRules;
                window.__ANTIGRAVITY_EXEMPTIONS__ = compiled.exemptionsList;
            }

            const instance = start({
                root: autoRoot,
                dictionary: window.__ANTIGRAVITY_I18N_DATA__,
                patchMapPrototype: true,
                preserveSourcesOnStop: true,
                hideSnowButton: window.__ANTIGRAVITY_HIDE_SNOW_BUTTON__ !== false,
                _textSources: window.__ANTIGRAVITY_ORIG_TEXT_STORE__,
                _attributeSources: window.__ANTIGRAVITY_ORIG_ATTR_STORE__,
                _onDictionaryLoaded: publishLegacyGlobals
            });

            window.__antigravity_runner_version = RUNNER_VERSION;
            window.__antigravity_i18n_runner_active = true;

            let domReadyHandler = null;
            if (document.readyState === "loading" && typeof document.addEventListener === "function") {
                domReadyHandler = function () {
                    domReadyHandler = null;
                    instance.refresh();
                };
                document.addEventListener("DOMContentLoaded", domReadyHandler, { once: true });
            }

            window.__antigravity_translateWholePage = function () {
                instance.refresh();
            };

            window.__antigravity_getTranslatedText = function (text, contextNode) {
                return instance.translateText(text, contextNode === undefined ? null : contextNode);
            };

            window.__antigravity_reload_i18n = function (newData) {
                if (!newData || typeof newData !== "object") return;
                window.__ANTIGRAVITY_I18N_DATA__ = newData;
                instance.reload(newData);
            };

            window.__antigravity_enable_miss_sampler = function (on) {
                return instance.enableMissSampler(on);
            };

            window.__antigravity_dump_missed = function () {
                return instance.dumpMissed();
            };

            window.__antigravity_clear_missed = function () {
                instance.clearMissed();
            };

            window.__antigravity_cleanup_i18n = function () {
                if (domReadyHandler && typeof document.removeEventListener === "function") {
                    try { document.removeEventListener("DOMContentLoaded", domReadyHandler, { once: true }); } catch (e) {}
                    domReadyHandler = null;
                }
                window.__antigravity_i18n_runner_active = false;
                instance.stop();
            };
        }
    }
})(typeof globalThis !== "undefined" ? globalThis : (typeof window !== "undefined" ? window : this));
