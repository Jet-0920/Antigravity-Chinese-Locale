(function () {
    var EXACT = {};
    var REVERSE_MAP = {};
    var REGEX_RULES = [];
    var EXEMPTIONS = [];

    function compileRegexRules(rules) {
        var compiled = [];
        if (Array.isArray(rules)) {
            for (var i = 0; i < rules.length; i++) {
                try {
                    compiled.push({
                        re: new RegExp(rules[i].pattern),
                        rep: rules[i].replacement
                    });
                } catch (e) {}
            }
        }
        return compiled;
    }

    function applyI18nData(rawData) {
        var d = rawData && typeof rawData === "object" ? rawData : {};
        EXACT = d.exact || {};
        REVERSE_MAP = d.reverse_map || {};
        REGEX_RULES = compileRegexRules(d.regex_rules);
        EXEMPTIONS = d.exemptions || [];

        // Always update global store on new data injection
        window.__ANTIGRAVITY_EXACT__ = EXACT;
        window.__ANTIGRAVITY_REVERSE_MAP__ = REVERSE_MAP;
        window.__ANTIGRAVITY_REGEX_RULES__ = REGEX_RULES;
        window.__ANTIGRAVITY_EXEMPTIONS__ = EXEMPTIONS;
    }

    applyI18nData(window.__ANTIGRAVITY_I18N_DATA__);

    // Execute previous runner cleanup if registered (enables live script hot-reload without deadlocks)
    if (typeof window.__antigravity_cleanup_i18n === "function") {
        try {
            window.__antigravity_cleanup_i18n();
        } catch (e) {
            console.error("[Antigravity i18n] Error executing previous cleanup:", e);
        }
    }

    var RUNNER_VERSION = 4.0;
    window.__antigravity_runner_version = RUNNER_VERSION;
    window.__antigravity_i18n_runner_active = true;

    // Track active resources for hot teardown and reload
    var activeCleanups = [];
    var isCleanedUp = false;

    // 1. WeakMap Immutable Source Text & Attribute Stores
    window.__ANTIGRAVITY_ORIG_TEXT_STORE__ = window.__ANTIGRAVITY_ORIG_TEXT_STORE__ || new WeakMap();
    window.__ANTIGRAVITY_ORIG_ATTR_STORE__ = window.__ANTIGRAVITY_ORIG_ATTR_STORE__ || new WeakMap();

    // 2. High-Performance Base UI / Radix Controlled Component Reverse Map Hook
    var RE_TIME_REV = /^(凌晨|上午|中午|下午)\s*(\d{1,2}:\d{2})$/;

    function resolveReverseCandidates(mapObj, key, rev) {
        var origHasFn = Map.prototype.__agOrigHas || Map.prototype.has;
        var cand = rev[key];
        if (cand) {
            if (Array.isArray(cand)) {
                for (var i = 0; i < cand.length; i++) {
                    if (origHasFn.call(mapObj, cand[i])) return cand[i];
                }
            } else if (typeof cand === "string") {
                if (origHasFn.call(mapObj, cand)) return cand;
            }
        }
        // 支持 12 小时制时段反向还原 (凌晨/上午/中午/下午 H:MM <-> H:MM AM/PM)
        var mTimeRev = key.match(RE_TIME_REV);
        if (mTimeRev) {
            var period = mTimeRev[1];
            var enTime = mTimeRev[2] + ((period === "凌晨" || period === "上午") ? " AM" : " PM");
            if (origHasFn.call(mapObj, enTime)) return enTime;
        }
        return undefined;
    }

    if (!window.__antigravity_map_hooked) {
        window.__antigravity_map_hooked = true;
        var origHas = Map.prototype.has;
        var origGet = Map.prototype.get;
        Map.prototype.__agOrigHas = origHas;
        var zhCharRegex = /[\u4e00-\u9fa5]/;

        Map.prototype.has = function (key) {
            if (origHas.call(this, key)) return true;
            // 快路径：非字符串或不含汉字直接返回 false，保证 99.9% 内部英文/代码 Map 查询零损耗
            if (typeof key !== "string" || !zhCharRegex.test(key)) return false;

            var rev = window.__ANTIGRAVITY_REVERSE_MAP__ || REVERSE_MAP;
            return resolveReverseCandidates(this, key, rev) !== undefined;
        };

        Map.prototype.get = function (key) {
            // 严守 JS 规范：若原生 Map 存有该 key（即使值为 undefined），优先返回原生值
            if (origHas.call(this, key)) {
                return origGet.call(this, key);
            }
            // 快路径拦截
            if (typeof key !== "string" || !zhCharRegex.test(key)) {
                return undefined;
            }

            var rev = window.__ANTIGRAVITY_REVERSE_MAP__ || REVERSE_MAP;
            var matchedKey = resolveReverseCandidates(this, key, rev);
            return matchedKey !== undefined ? origGet.call(this, matchedKey) : undefined;
        };
    }

    // 3. Strict Layered Exclusion & Isolation Engine (precompiled matchers & O(1) role lookups)
    var EXCLUDED_TAGS = {
        SCRIPT: true, STYLE: true, CODE: true, PRE: true,
        TEXTAREA: true, INPUT: true, KBD: true
    };
    var EXCLUDED_UI_ROLES = {
        button: true, menuitem: true, tooltip: true, menu: true, tab: true, option: true
    };
    var RE_EXCLUDED_CLS = /view-line|lines-content|overflow-guard|mtk|xterm|terminal|token|syntax/;
    var RE_EXCLUDED_UI_CLS = /monaco-hover|overlayWidgets|agy-overlay|viewing-diff-badge|viewing-diff-title|copy-code-button/;
    var RE_EDITOR_CLS = /monaco-editor|monaco-diff-editor|chat-code-block/;

    function isInsideExcluded(node) {
        if (!node) return false;
        var curr = node.nodeType === 3 ? node.parentNode : node;
        while (curr && curr !== document.body && curr !== document.documentElement) {
            if (curr.nodeType === 1) {
                var tag = curr.tagName;
                var clsStr = typeof curr.className === "string" ? curr.className : "";

                // 第一优先级（绝对物理禁区，只要向上碰到任意一个即立刻阻断，不可绕过）
                if (EXCLUDED_TAGS[tag] || curr.isContentEditable || (clsStr && RE_EXCLUDED_CLS.test(clsStr))) {
                    return true;
                }

                // 第二优先级（安全 UI 控件放行，此时已确保不在代码行/输入框内）
                if (tag === "BUTTON") return false;
                if (clsStr && RE_EXCLUDED_UI_CLS.test(clsStr)) return false;
                if (typeof curr.getAttribute === "function") {
                    var role = curr.getAttribute("role");
                    if ((role && EXCLUDED_UI_ROLES[role]) || curr.getAttribute("data-testid") === "context-menu-popup") {
                        return false;
                    }
                }
                if (typeof curr.hasAttribute === "function" && (
                    curr.hasAttribute("data-radix-popper-content-wrapper") ||
                    curr.hasAttribute("data-floating-ui-portal")
                )) {
                    return false;
                }

                // 第三优先级（外层编辑区兜底阻断）
                if (clsStr && RE_EDITOR_CLS.test(clsStr)) {
                    return true;
                }
            }
            curr = curr.parentNode;
        }
        return false;
    }

    // 4. Technical Entity & Code Identifier Protection Gatekeeper
    var RE_TECH_URL = /[a-zA-Z]+:\/\/[^\s]+/;
    var RE_TECH_PATH = /^(?:[A-Za-z]:[\\\/]|\/[a-zA-Z0-9_\-\.]+\/[a-zA-Z0-9_\-\.]+)/;
    var RE_TECH_EXT = /^[a-zA-Z0-9_\-\.\/\\]+\.(py|js|ts|tsx|jsx|json|ya?ml|md|sh|ps1|sql|html?|css|rs|go|cpp?|c|h|txt|log|lock|toml|env|gitignore)$/i;
    var RE_TECH_SEMVER = /^v?\d+\.\d+(\.\d+)?(-[a-zA-Z0-9\.]+)?$/i;
    var RE_TECH_CLI = /^(?:git|npm|npx|docker|python3?|node|yarn|pnpm|cargo|kubectl|agy)\s+[a-zA-Z0-9\-_\.]|^go\s+(?:run|build|test|mod|get|install|fmt|vet|env|version|clean|doc|generate|list|work)\b/;
    var RE_TECH_IDENT = /^(?:[a-zA-Z0-9]+_[a-zA-Z0-9_]+|[a-z]+[A-Z][a-zA-Z0-9]*)$/;

    function isTechnicalEntity(text) {
        if (!text || text.length > 250) return false;
        if (text.indexOf("://") !== -1 && RE_TECH_URL.test(text)) return true;
        if (RE_TECH_PATH.test(text)) return true;
        if (RE_TECH_EXT.test(text)) return true;
        if (RE_TECH_SEMVER.test(text)) return true;
        if (RE_TECH_CLI.test(text)) return true;
        if (RE_TECH_IDENT.test(text)) return true;
        return false;
    }

    // 5. Prose Flow & UI Control Context Gatekeepers
    var PROSE_EXEMPT_ROLES = { button: true, tooltip: true, tab: true, menuitem: true };
    var RE_PROSE_EXEMPT_CLS = /copy-code-button|monaco-hover|badge/;
    var RE_CURSOR_POINTER = /\bcursor-pointer\b/;
    var RE_PROSE_CLS = /markdown-body|prose|chat-message-content|conversation-turn/;

    var UI_CONTEXT_TAGS = { BUTTON: true, NAV: true, LABEL: true, LEGEND: true };
    var UI_CONTEXT_ROLES = {
        button: true, menuitem: true, menu: true, tab: true,
        tooltip: true, "switch": true, status: true, option: true,
        dialog: true, navigation: true
    };
    var RE_UI_CONTEXT_CLS = /tooltip|menu|badge|setting|dialog|modal|header|sidebar|toolbar|status-bar|nav/;

    function isInsideProseFlow(node) {
        if (!node) return false;
        var curr = node.nodeType === 3 ? node.parentNode : node;
        while (curr && curr !== document.body && curr !== document.documentElement) {
            if (curr.nodeType === 1) {
                var tag = curr.tagName;
                if (tag === "BUTTON" || tag === "NAV") return false;
                if (typeof curr.getAttribute === "function") {
                    var role = curr.getAttribute("role");
                    if (role && PROSE_EXEMPT_ROLES[role]) return false;
                }
                var hasAttrFn = typeof curr.hasAttribute === "function";
                if (hasAttrFn && curr.hasAttribute("aria-describedby")) return false;
                var clsStr = typeof curr.className === "string" ? curr.className : "";
                if (clsStr && RE_PROSE_EXEMPT_CLS.test(clsStr)) return false;
                if (clsStr && RE_CURSOR_POINTER.test(clsStr) && typeof curr.textContent === "string" && curr.textContent.length <= 32) {
                    return false;
                }

                if (tag === "ARTICLE" || (clsStr && RE_PROSE_CLS.test(clsStr)) ||
                    (hasAttrFn && curr.hasAttribute("data-message-id"))) {
                    return true;
                }
            }
            curr = curr.parentNode;
        }
        return false;
    }

    function isInUIControlContext(node) {
        if (!node) return true; // Native menus or headless calls without DOM context default to allowed
        var curr = node.nodeType === 3 ? node.parentNode : node;
        while (curr && curr !== document.body && curr !== document.documentElement) {
            if (curr.nodeType === 1) {
                var tag = curr.tagName;
                var clsStr = typeof curr.className === "string" ? curr.className : "";
                var role = typeof curr.getAttribute === "function" ? curr.getAttribute("role") : null;
                var hasAttrFn = typeof curr.hasAttribute === "function";

                // Message body prose containers: block single-word translation unless directly in a button or tooltip trigger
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
                if (typeof curr.getAttribute === "function" && curr.getAttribute("data-slot") === "tooltip-content") {
                    return true;
                }
            }
            curr = curr.parentNode;
        }
        return false;
    }

    var HIGH_AMBIGUITY_SINGLE_WORDS = {
        "width": true, "height": true, "file": true, "changes": true,
        "open": true, "close": true, "default": true, "run": true, "new": true
    };

    function isExempt(text) {
        var exemptions = window.__ANTIGRAVITY_EXEMPTIONS__ || EXEMPTIONS;
        if (!Array.isArray(exemptions) || exemptions.length === 0) return false;
        for (var i = 0; i < exemptions.length; i++) {
            if (text.indexOf(exemptions[i]) !== -1) {
                return true;
            }
        }
        return false;
    }

    // 格式化英文动态时长（预编译规则表）
    var DURATION_REPLACEMENTS = [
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

    function formatDuration(dur) {
        if (!dur) return "";
        var out = dur;
        for (var i = 0; i < DURATION_REPLACEMENTS.length; i++) {
            out = out.replace(DURATION_REPLACEMENTS[i][0], DURATION_REPLACEMENTS[i][1]);
        }
        return out.trim();
    }

    function formatTime12h(hourStr, minStr, ampmStr) {
        var hourNum = parseInt(hourStr, 10);
        if (hourNum < 1 || hourNum > 12) return null;
        var ampm = ampmStr.toUpperCase();
        var zhPeriod = ampm === "AM"
            ? (hourNum === 12 ? "凌晨" : "上午")
            : (hourNum === 12 ? "中午" : "下午");
        return zhPeriod + " " + hourNum + ":" + minStr;
    }

    var MONTH_MAP = {
        january: 1, jan: 1, february: 2, feb: 2, march: 3, mar: 3, april: 4, apr: 4,
        may: 5, june: 6, jun: 6, july: 7, jul: 7, august: 8, aug: 8,
        september: 9, sep: 9, sept: 9, october: 10, oct: 10, november: 11, nov: 11, december: 12, dec: 12
    };
    var RE_ENG_DATE = /^([A-Za-z]+)\.?\s+(\d{1,2})(?:,?\s+(\d{4}))?$/;

    function formatEnglishDate(dateStr) {
        var dm = String(dateStr || "").trim().match(RE_ENG_DATE);
        if (!dm) return dateStr;
        var mon = MONTH_MAP[dm[1].toLowerCase()];
        if (!mon) return dateStr;
        return (dm[3] ? (dm[3] + " 年 ") : "") + mon + " 月 " + parseInt(dm[2], 10) + " 日";
    }

    function wrapWhitespace(original, trimmed, translated) {
        if (trimmed.length === original.length) return "" + translated;
        var start = original.indexOf(trimmed);
        return original.slice(0, start) + translated + original.slice(start + trimmed.length);
    }

    // 6. Core Translation Resolver Engine (all static patterns precompiled at module scope)
    var RE_HEADING_TAG = /^H[1-6]$/i;
    var RE_QUOTA_REFRESH = /^You have (used some of|reached) your (weekly|5-hour) limit, it will fully refresh in (.+?)\.?$/i;
    var RE_PCT_LEFT = /^(\d+(?:\.\d+)?)%\s*left$/i;
    var RE_NUM_LEFT = /^(\d+)\s*left$/i;
    var RE_RESETS_IN = /^Resets in\s+(.+)$/i;
    var RE_RESET_DH_TAIL = /^(\d+)d\s+(\d+)h$/i;
    var RE_RESET_HM_TAIL = /^(\d+)h\s+(\d+)m$/i;
    var RE_LESS_THAN_MIN = /^<\s*1\s*(?:m|min|mins|minute|minutes)\s+ago$/i;
    var RE_COMPACT_TIME = /^(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|wk|wks|week|weeks|mo|mon|mons|month|months|y|yr|yrs|year|years)(?:\s+ago)?$/i;
    var RE_VOICE_CHAT = /^(Started|Stopped|Ended)\s+voice\s+chat(?:\s*([·\.\u00b7\-–—])\s*(.+))?$/i;
    var RE_VOICE_SPEED = /^Voice\s+speed,?\s*([\d\.]+)x$/i;
    var RE_MUTE_MIC = /^(Mute|Unmute)\s+mic(?:\s*(\([^)]+\)))?$/i;
    var RE_ICON_ACTION = /^([✕×x\u2715\u00d7]\s*)(End|Stop|Cancel|Close)$/i;
    var ACTION_ZH_MAP = { end: "结束", stop: "停止", cancel: "取消", close: "关闭" };
    var RE_EDITS = /^(.+?)\s*\((all\s+agent\s+edits|all\s+edits|agent\s+edits|user\s+edits)\)$/i;
    var RE_PLAN = /^Your\s+plan:\s*([A-Za-z0-9\s\+\-\.]+?)$/i;
    var RE_PLAN_BAD_WORDS = /\b(failed|refactor|database|error|bug|issue|task)\b/i;
    var RE_CANNOT_CHANGE = /^(Model|Permissions?|Workspace|Settings?)\s+cannot\s+be\s+changed\s+while\s+(?:the\s+)?agent\s+is\s+running\.?$/i;
    var CANNOT_CHANGE_MAP = {
        model: "模型", permission: "权限设置", permissions: "权限设置",
        workspace: "工作区", setting: "设置", settings: "设置"
    };
    var RE_LEGACY_AGREE = /^作者：\s*using\s+this\s+app,\s*you\s+agree\s+to\s+its$/i;
    var RE_SIDE_PREFIX = /^(?:(Delete|Open)\s+)?(?:Side\s+Question|Side\s+Conversation):\s*(.+)$/i;
    var RE_AMPM = /^(\d{1,2}):(\d{2})\s*(AM|PM)$/i;
    var RE_SCHED_COMBO = /^(Daily|Every\s+day|Weekdays|Every\s+weekday|Weekly|Every\s+week|Monthly|Every\s+month|Hourly|Every\s+hour|每天|每日|每周|每月|每小时|每个工作日)(?:\s+(at|around|于|大约))?\s+(\d{1,2}):(\d{2})\s*(AM|PM)(?:\s+((?:GMT|UTC)[+-]?\d+))?$/i;
    var RE_AROUND = /^(around|大约)$/i;
    var RE_SPACE_RUN = /\s+/g;
    var CADENCE_ZH_MAP = {
        "daily": "每天", "every day": "每天", "每天": "每天", "每日": "每天",
        "weekdays": "每个工作日", "every weekday": "每个工作日", "每个工作日": "每个工作日",
        "weekly": "每周", "every week": "每周", "每周": "每周",
        "monthly": "每月", "every month": "每月", "每月": "每月",
        "hourly": "每小时", "every hour": "每小时", "每小时": "每小时"
    };
    var RE_AGENT_ENV = /^(.+?)\s*([·•])\s*(This computer|This machine|Local|Cloud|Cloud sandbox)$/i;
    var ENV_ZH_MAP = {
        "this computer": "这台电脑", "this machine": "这台电脑",
        "local": "本机", "cloud": "云端", "cloud sandbox": "云端沙箱"
    };
    var RE_NEXT_RUN = /^(Next|Last)\s+run(?:\s*(?::|in))\s*(.+)$/i;
    var RE_NEXT_RUN_IN = /\bin\s*$/i;
    var RE_SCHED_CONTEXT = /(?:GMT|UTC|\d{1,2}:\d{2}|AM|PM|上午|下午|中午|凌晨|每天|每周|每月|每小时|工作日|Every)/i;
    var RE_THIRD_PARTY_NOTICE = /^(.+?)\s+is\s+now\s+available\s+on\s+paid\s+Pro\s+and\s+Ultra\s+plans\.\s+Third-party\s+model\s+access\s+will\s+no\s+longer\s+be\s+available\s+on\s+your\s+current\s+plan\s+starting\s+on\s+(.+?)\.?$/i;
    var RE_LEAVING_HYDROGEN = /^Use\s+([A-Za-z0-9\s\.\-]+?)\s+for\s+better\s+quality\s+with\s+lower\s+quota\s+usage\.\s+Leaving\s+on\s+(.+?)\.?$/i;
    var RE_MODEL_REMOVED = /^(.+?)\s+will\s+be\s+removed\s+from\s+Antigravity\s+on\s+(.+?)\.?$/i;
    var RE_SHOW_MORE_COUNT = /^Show\s+(\d+)\s+more(?:\s+([A-Za-z][A-Za-z\s\-]*?))?$/i;
    var SHOW_MORE_NOUN_MAP = {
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
        "item": "项", "items": "项", "result": "条结果", "results": "条结果"
    };
    var RE_MODELS_IN_GROUP = /^Models\s+within\s+this\s+group:\s*(.+)$/i;
    var RE_QUEUE_KEY_ACTION = /^(Enter|Ctrl\+Enter|Cmd\+Enter|Alt\+Enter|Shift\+Enter|⌘Enter|⌥Enter)\s+(Queues\s+after\s+the\s+turn|Sends\s+immediately|On\s+empty\s+prompt,\s+sends\s+next\s+in\s+queue|Sends\s+after\s+the\s+turn|Queues\s+next\s+in\s+queue)\.?$/i;
    var QUEUE_ACTION_ZH_MAP = {
        "queues after the turn": "当前轮次结束后排队发送",
        "sends immediately": "立即发送",
        "on empty prompt, sends next in queue": "输入框为空时，立即发送队列中的下一条",
        "sends after the turn": "当前轮次结束后发送",
        "queues next in queue": "在队列中排队等待下一条发送"
    };
    var RE_ISOLATED_STATE_WORD = /^(Working\.\.\.|Analyzed|Thinking\.\.\.|Live|Active|Waiting|Killed|Retired|Done|Blocked|Stuck|Running|Paused|Moving|Connecting|Connected|Offline|Online)$/i;
    var RE_RECOMMENDED_PREFIX = /^\(Recommended\)\s*(.+)$/i;
    var RE_ENTER_ACTION = /^(Continue|Skip|Submit|Confirm)\s*([↵⏎\u21b5\u23ce])$/i;
    var ENTER_ACTION_ZH_MAP = { "continue": "继续", "skip": "跳过", "submit": "提交", "confirm": "确认" };
    var RE_ACT_KEY = /^(Comment|Quote|Copy(?:\s+image)?|Edit|Send\s+Message|Download(?:\s+image)?|Close(?:\s+preview)?|Zoom\s+in|Zoom\s+out|Reset\s+zoom|Actual\s+size|Fit\s+to\s+(?:screen|window))\s+(\((?:[A-Z0-9+\-=↵]|100%|Esc|Escape|Enter|Space|(?:Ctrl|Cmd|Alt|Shift|Option|Meta|⌘|⌥|⌃|⇧)\s*\+?\s*(?:Enter|Esc|Escape|Space|[A-Za-z0-9+\-=]))\)|[A-Z0-9+\-=↵]|Enter|Esc|Escape|(?:Ctrl|Cmd|Alt|Shift|Option|Meta)\+(?:Enter|Esc|Escape|[A-Za-z0-9+\-=])|⌘(?:Enter|Esc|[A-Za-z0-9+\-=]))$/i;
    var ACT_KEY_ZH_MAP = {
        "comment": "评论", "quote": "引用", "copy": "复制", "copy image": "复制图片",
        "edit": "编辑", "send message": "发送消息", "download": "下载",
        "download image": "下载图片", "close": "关闭", "close preview": "关闭预览",
        "zoom in": "放大", "zoom out": "缩小", "reset zoom": "重置缩放",
        "actual size": "实际大小", "fit to screen": "适应屏幕", "fit to window": "适应窗口"
    };

    function getTranslatedText(original, contextNode) {
        if (!original || typeof original !== "string") return null;
        var trimmed = original.trim();
        if (!trimmed) return null;
        if (isExempt(original)) return null;

        // 技术实体直接拦截，保护文件名、路径、CLI 命令与变量
        if (isTechnicalEntity(trimmed)) {
            return null;
        }

        // Lazy context checks: only walk DOM ancestors when a rule actually depends on them
        var inProseCache;
        function checkInProse() {
            if (inProseCache === undefined) {
                inProseCache = contextNode !== null && isInsideProseFlow(contextNode);
            }
            return inProseCache;
        }
        var inUIControlCache;
        function checkInUIControl() {
            if (inUIControlCache === undefined) {
                inUIControlCache = isInUIControlContext(contextNode);
            }
            return inUIControlCache;
        }

        // A. 上下文敏感词汇消歧：Usage
        if (trimmed === "Usage") {
            if (contextNode) {
                var curr = contextNode.nodeType === 3 ? contextNode.parentNode : contextNode;
                var isHeader = false;
                var chk = curr;
                for (var depth = 0; depth < 3 && chk; depth++) {
                    if (chk.tagName && RE_HEADING_TAG.test(chk.tagName)) {
                        isHeader = true;
                        break;
                    }
                    chk = chk.parentNode;
                }
                if (isHeader || (curr && curr.closest && (
                    curr.closest('section[aria-label="Readme"], .markdown, .prose, article') &&
                    !curr.closest('[class*="quota"], [class*="metric"], [class*="usage-card"]')
                ))) {
                    return wrapWhitespace(original, trimmed, "使用说明");
                }
            }
            return wrapWhitespace(original, trimmed, "用量");
        }

        // B. 动态滑动窗口与额度刷新文案匹配
        var mQuota = trimmed.match(RE_QUOTA_REFRESH);
        if (mQuota) {
            var qAct = mQuota[1].toLowerCase() === "reached" ? "达到" : "消耗了部分";
            var qScope = mQuota[2].toLowerCase() === "weekly" ? "本周额度" : " 5 小时滑动窗口额度";
            var qSuffix = qAct === "达到" ? "上限" : "";
            return wrapWhitespace(original, trimmed, "您已" + qAct + qScope + qSuffix + "，将在 " + formatDuration(mQuota[3]) + " 后完全刷新。");
        }

        // C. 动态剩余百分比与重置时间
        if (trimmed === "% left" || trimmed === "%left") {
            return wrapWhitespace(original, trimmed, "% 剩余");
        }
        var mLeft = trimmed.match(RE_PCT_LEFT);
        if (mLeft) {
            return wrapWhitespace(original, trimmed, mLeft[1] + "% 剩余");
        }
        var mNumLeft = trimmed.match(RE_NUM_LEFT);
        if (mNumLeft) {
            return wrapWhitespace(original, trimmed, "剩余 " + mNumLeft[1]);
        }
        var mReset = trimmed.match(RE_RESETS_IN);
        if (mReset) {
            var resetTail = mReset[1];
            var mDH = resetTail.match(RE_RESET_DH_TAIL);
            if (mDH) {
                return wrapWhitespace(original, trimmed, mDH[1] + "天" + mDH[2] + "小时后重置");
            }
            var mHM = resetTail.match(RE_RESET_HM_TAIL);
            if (mHM) {
                return wrapWhitespace(original, trimmed, mHM[1] + "小时" + mHM[2] + "分钟后重置");
            }
            return wrapWhitespace(original, trimmed, formatDuration(resetTail) + "后重置");
        }

        // C2. 相对时间识别 (如 19m ago, 2h ago, 5s ago, Just now, <1m ago 等)
        var lowerTrimmed = trimmed.toLowerCase();
        if (lowerTrimmed === "now" || lowerTrimmed === "just now") {
            return wrapWhitespace(original, trimmed, "刚刚");
        }
        if (lowerTrimmed === "yesterday") {
            return wrapWhitespace(original, trimmed, "昨天");
        }
        if (RE_LESS_THAN_MIN.test(trimmed) || lowerTrimmed === "less than a minute ago") {
            return wrapWhitespace(original, trimmed, "1 分钟内");
        }
        var mCompactTime = trimmed.match(RE_COMPACT_TIME);
        if (mCompactTime) {
            var u = mCompactTime[2].toLowerCase();
            var u0 = u[0];
            var unitZh = u0 === "s" ? "秒前"
                : (u0 === "m" ? (u[1] === "o" ? "个月前" : "分钟前")
                : (u0 === "h" ? "小时前"
                : (u0 === "d" ? "天前"
                : (u0 === "w" ? "周前" : "年前"))));
            return wrapWhitespace(original, trimmed, mCompactTime[1] + " " + unitZh);
        }

        // C3. 语音对话状态与提示词拦截 (严谨区分 Started / Stopped / Ended)
        var mVoiceChat = trimmed.match(RE_VOICE_CHAT);
        if (mVoiceChat) {
            var actZh = mVoiceChat[1].toLowerCase() === "started" ? "已开启语音对话" : "已结束语音对话";
            var sep = mVoiceChat[2] || "·";
            var timePart = mVoiceChat[3] ? (" " + sep + " " + mVoiceChat[3]) : "";
            return wrapWhitespace(original, trimmed, actZh + timePart);
        }

        // C4. 语速浮层与气泡拦截
        var mVoiceSpeedX = trimmed.match(RE_VOICE_SPEED);
        if (mVoiceSpeedX) {
            return wrapWhitespace(original, trimmed, "语速：" + mVoiceSpeedX[1] + "x");
        }

        // C5. 麦克风与快捷键气泡拦截
        var mMuteWithKey = trimmed.match(RE_MUTE_MIC);
        if (mMuteWithKey) {
            var mZh = mMuteWithKey[1].toLowerCase() === "mute" ? "静音麦克风" : "取消麦克风静音";
            var keyPart = mMuteWithKey[2] ? (" " + mMuteWithKey[2]) : "";
            return wrapWhitespace(original, trimmed, mZh + keyPart);
        }

        // C6. 带图标符号的前置操作按钮 (✕ End, × End 等)
        var mIconAction = trimmed.match(RE_ICON_ACTION);
        if (mIconAction) {
            return wrapWhitespace(original, trimmed, mIconAction[1] + ACTION_ZH_MAP[mIconAction[2].toLowerCase()]);
        }

        // C8. 编辑状态括号标注正则
        var mEdits = trimmed.match(RE_EDITS);
        if (mEdits) {
            var prefix = mEdits[1];
            var editZh = mEdits[2].toLowerCase().indexOf("user") !== -1 ? "(用户编辑)" : "(所有智能体编辑)";
            var tPrefix = getTranslatedText(prefix, contextNode) || prefix;
            return wrapWhitespace(original, trimmed, tPrefix + " " + editZh);
        }

        var exactMap = window.__ANTIGRAVITY_EXACT__ || EXACT;
        var regexList = window.__ANTIGRAVITY_REGEX_RULES__ || REGEX_RULES;

        // C11. 方案名称精准拦截 (收紧长度与字符集，杜绝误伤包含谓词的英文聊天长句)
        var mPlan = trimmed.match(RE_PLAN);
        if (mPlan && mPlan[1].length <= 35 && !RE_PLAN_BAD_WORDS.test(mPlan[1])) {
            var pName = mPlan[1].trim();
            return wrapWhitespace(original, trimmed, "当前方案：" + (exactMap[pName] || pName));
        }

        // C12. 运行状态禁用提示正则 (严格限制受控词集)
        var mCannotChange = trimmed.match(RE_CANNOT_CHANGE);
        if (mCannotChange) {
            return wrapWhitespace(original, trimmed, "智能体运行过程中无法更改" + CANNOT_CHANGE_MAP[mCannotChange[1].toLowerCase()]);
        }

        // C13. 协议链接拼接自愈纠偏 (兼容旧版残留 "作者： using this app...")
        if (RE_LEGACY_AGREE.test(trimmed)) {
            return wrapWhitespace(original, trimmed, "使用本应用即表示您同意其");
        }

        // C14. 侧边对话前缀拼接提示
        var mSidePrefix = trimmed.match(RE_SIDE_PREFIX);
        if (mSidePrefix) {
            var sideVerb = !mSidePrefix[1] ? "侧边对话："
                : (mSidePrefix[1].toLowerCase() === "delete" ? "删除侧边对话：" : "打开侧边对话：");
            return wrapWhitespace(original, trimmed, sideVerb + mSidePrefix[2]);
        }

        // C15. 12 小时制时段与组合定时摘要格式化 (如 "9:00 AM", "Daily at 9:00 AM", "每天 9:00 AM")
        var mAmPm = trimmed.match(RE_AMPM);
        if (mAmPm) {
            var t12 = formatTime12h(mAmPm[1], mAmPm[2], mAmPm[3]);
            if (t12) return wrapWhitespace(original, trimmed, t12);
        }
        var mSchedCombo = trimmed.match(RE_SCHED_COMBO);
        if (mSchedCombo) {
            var cadKey = mSchedCombo[1].toLowerCase().replace(RE_SPACE_RUN, " ");
            var cadZh = CADENCE_ZH_MAP[cadKey] || "每小时";
            var midWord = (mSchedCombo[2] && RE_AROUND.test(mSchedCombo[2])) ? "大约 " : "";
            var t12Combo = formatTime12h(mSchedCombo[3], mSchedCombo[4], mSchedCombo[5]);
            if (t12Combo) {
                var tzSuffix = mSchedCombo[6] ? (" " + mSchedCombo[6]) : "";
                return wrapWhitespace(original, trimmed, cadZh + " " + midWord + t12Combo + tzSuffix);
            }
        }

        // C16. 定时计划时间连接词与运行环境拼接 (如 "Flash · This computer", "Next run: ...")
        var mAgentEnv = trimmed.match(RE_AGENT_ENV);
        if (mAgentEnv) {
            return wrapWhitespace(original, trimmed, mAgentEnv[1] + " " + mAgentEnv[2] + " " + ENV_ZH_MAP[mAgentEnv[3].toLowerCase()]);
        }
        var mNextRun = trimmed.match(RE_NEXT_RUN);
        if (mNextRun) {
            var runDir = mNextRun[1].toLowerCase() === "next" ? "下次运行" : "上次运行";
            var sepWord = RE_NEXT_RUN_IN.test(trimmed.slice(0, trimmed.indexOf(mNextRun[2]))) ? "将于 " : "：";
            var tRest = formatDuration(mNextRun[2]) || mNextRun[2];
            var tmRest = mNextRun[2].match(RE_AMPM);
            if (tmRest) {
                tRest = formatTime12h(tmRest[1], tmRest[2], tmRest[3]) || tRest;
            }
            return wrapWhitespace(original, trimmed, runDir + sepWord + tRest + (sepWord === "将于 " ? " 后执行" : ""));
        }

        if ((trimmed === "at" || trimmed === "on") && contextNode && !checkInProse()) {
            var schedParent = contextNode.nodeType === 3 ? contextNode.parentNode : contextNode;
            for (var sd = 0; sd < 2 && schedParent && schedParent !== document.body && schedParent !== document.documentElement; sd++) {
                if (typeof schedParent.textContent === "string" && schedParent.textContent.length <= 160) {
                    if (RE_SCHED_CONTEXT.test(schedParent.textContent)) {
                        return wrapWhitespace(original, trimmed, trimmed === "at" ? "于" : "在");
                    }
                }
                schedParent = schedParent.parentNode;
            }
        }

        // C17. 模型到期/下线提示与日期格式化
        var mThirdPartyNotice = trimmed.match(RE_THIRD_PARTY_NOTICE);
        if (mThirdPartyNotice) {
            return wrapWhitespace(
                original, trimmed,
                mThirdPartyNotice[1] + " 现已面向付费 Pro 和 Ultra 方案开放。自 " + formatEnglishDate(mThirdPartyNotice[2]) + "起，您当前的方案将不再提供第三方模型访问权限。"
            );
        }
        var mLeavingHydrogen = trimmed.match(RE_LEAVING_HYDROGEN);
        if (mLeavingHydrogen) {
            return wrapWhitespace(
                original, trimmed,
                "推荐改用 " + mLeavingHydrogen[1] + "，以更低的配额消耗获得更高质量。本模型将于 " + formatEnglishDate(mLeavingHydrogen[2]) + "下线。"
            );
        }
        var mModelRemoved = trimmed.match(RE_MODEL_REMOVED);
        if (mModelRemoved) {
            return wrapWhitespace(
                original, trimmed,
                mModelRemoved[1] + " 将于 " + formatEnglishDate(mModelRemoved[2]) + "从 Antigravity 中移除。"
            );
        }

        // C18. 展开剩余条目计数按钮 (Show N more subagents / files / tasks / ...)
        var mShowMore = trimmed.match(RE_SHOW_MORE_COUNT);
        if (mShowMore) {
            var moreCount = mShowMore[1];
            var moreNounRaw = mShowMore[2] ? mShowMore[2].toLowerCase().replace(RE_SPACE_RUN, " ") : "";
            var moreNounZh = moreNounRaw ? SHOW_MORE_NOUN_MAP[moreNounRaw] : "项";
            if (!moreNounZh) {
                return wrapWhitespace(original, trimmed, "显示其余 " + moreCount + " 项 (" + mShowMore[2] + ")");
            }
            return wrapWhitespace(original, trimmed, "显示其余 " + moreCount + " " + moreNounZh);
        }

        // C19. 模型限额分组包含列表与排队快捷键悬浮说明
        var mModelsInGroup = trimmed.match(RE_MODELS_IN_GROUP);
        if (mModelsInGroup) {
            return wrapWhitespace(original, trimmed, "该分组包含模型：" + mModelsInGroup[1]);
        }
        var mQueueKeyAct = trimmed.match(RE_QUEUE_KEY_ACTION);
        if (mQueueKeyAct) {
            var qActKey = mQueueKeyAct[2].toLowerCase().replace(RE_SPACE_RUN, " ");
            var qActZh = QUEUE_ACTION_ZH_MAP[qActKey];
            if (qActZh) {
                return wrapWhitespace(original, trimmed, mQueueKeyAct[1] + " " + qActZh);
            }
        }

        // C20. 交互提问卡片推荐前缀与带回车符号按钮
        var mRecPrefix = trimmed.match(RE_RECOMMENDED_PREFIX);
        if (mRecPrefix) {
            var recRest = mRecPrefix[1].trim();
            var tRecRest = getTranslatedText(recRest, contextNode) || recRest;
            return wrapWhitespace(original, trimmed, "（推荐）" + tRecRest);
        }
        var mEnterAct = trimmed.match(RE_ENTER_ACTION);
        if (mEnterAct) {
            var enterActZh = ENTER_ACTION_ZH_MAP[mEnterAct[1].toLowerCase()];
            if (enterActZh) {
                return wrapWhitespace(original, trimmed, enterActZh + " " + mEnterAct[2]);
            }
        }

        // 单英文单词闸门与正文流隔离检测
        var isSingleWord = (trimmed.indexOf(" ") === -1 && trimmed.indexOf("\t") === -1 && trimmed.indexOf("\n") === -1);
        var isIsolatedStateWord = isSingleWord && RE_ISOLATED_STATE_WORD.test(trimmed);
        var blockSingleInProse = isSingleWord && !isIsolatedStateWord;

        // D. 精确查表
        var exactHit = exactMap[trimmed];
        if (exactHit !== undefined) {
            if (blockSingleInProse) {
                if (checkInProse()) return null;
                // 高歧义参数单字 (width, height, file, changes, open, close, default, run, new)，在正文流外仍须处于 UI 控制上下文
                if (HIGH_AMBIGUITY_SINGLE_WORDS[lowerTrimmed] && contextNode !== null && !checkInUIControl()) {
                    return null;
                }
            }
            return wrapWhitespace(original, trimmed, exactHit);
        }

        // D2. 空白折叠规范化查表 (针对长文案或换行)
        var collapsed = trimmed.replace(RE_SPACE_RUN, " ");
        if (collapsed !== trimmed && exactMap[collapsed] !== undefined) {
            if (blockSingleInProse && checkInProse()) return null;
            return wrapWhitespace(original, trimmed, exactMap[collapsed]);
        }

        // D3. 小写自愈查表 (仅在正文流外部且处于 UI 控制上下文或原生菜单放行)
        var lowerHit = exactMap[lowerTrimmed];
        if (lowerHit === undefined) {
            var lowerCollapsed = collapsed.toLowerCase();
            if (lowerCollapsed !== lowerTrimmed) {
                lowerHit = exactMap[lowerCollapsed];
            }
        }
        if (lowerHit !== undefined) {
            if (blockSingleInProse && checkInProse()) return null;
            if (!checkInProse() && (contextNode === null || checkInUIControl())) {
                return wrapWhitespace(original, trimmed, lowerHit);
            }
        }

        // 策略1：若处于普通正文流中，绝不翻译任何纯单字（除非明确孤立状态词）
        if (blockSingleInProse && checkInProse()) {
            return null;
        }

        // D4. 快捷键浮动操作按钮正则 (仅匹配单键或组合键如 Comment C / Quote Ctrl+L / Send Message Enter)
        var mActKey = trimmed.match(RE_ACT_KEY);
        if (mActKey) {
            var actKeyLower = mActKey[1].toLowerCase().replace(RE_SPACE_RUN, " ");
            return wrapWhitespace(original, trimmed, ACT_KEY_ZH_MAP[actKeyLower] + " " + mActKey[2]);
        }

        // E. 正则规则匹配 (长于 250 字符且不在 UI 控件内的长文直接跳过，保护 CPU)
        if (trimmed.length > 250 && !checkInUIControl()) {
            return null;
        }
        for (var i = 0; i < regexList.length; i++) {
            var rule = regexList[i];
            if (rule.re.test(trimmed)) {
                return wrapWhitespace(original, trimmed, trimmed.replace(rule.re, rule.rep));
            }
        }

        return null;
    }

    // 7. Text Node & Attribute Translation with Unified Dual-Tracking WeakMap Snapshot
    function resolveDualTrackedRecord(existingRec, currentVal, contextNode) {
        var origVal = currentVal;
        if (existingRec) {
            // React 就地复用更新检查：当 DOM 文本既不是已翻译的中文，也不是初始英文时，更新为新英文
            if (currentVal !== existingRec.lastZh && currentVal !== existingRec.orig) {
                existingRec.orig = currentVal;
                existingRec.lastZh = "";
            }
            origVal = existingRec.orig;
        }

        var translated = getTranslatedText(origVal, contextNode);
        if (translated !== null) {
            if (!existingRec) {
                existingRec = { orig: origVal, lastZh: translated };
            } else {
                existingRec.lastZh = translated;
            }
            return {
                rec: existingRec,
                shouldWrite: currentVal !== translated,
                nextVal: translated
            };
        }

        if (existingRec && existingRec.lastZh && currentVal === existingRec.lastZh) {
            // 热重载无损自愈：若新规则不再翻译该项，恢复无损原始英文
            existingRec.lastZh = "";
            return {
                rec: existingRec,
                shouldWrite: true,
                nextVal: existingRec.orig
            };
        }
        return null;
    }

    function translateTextNode(textNode) {
        if (!textNode || textNode.nodeType !== 3) return;
        var currentVal = textNode.nodeValue;
        if (!currentVal || !currentVal.trim()) return;

        if (isInsideExcluded(textNode)) return;

        var origStore = window.__ANTIGRAVITY_ORIG_TEXT_STORE__;
        var rec = origStore.get(textNode);
        var res = resolveDualTrackedRecord(rec, currentVal, textNode);
        if (!res) return;

        if (!rec) {
            origStore.set(textNode, res.rec);
        }
        if (res.shouldWrite) {
            textNode.nodeValue = res.nextVal;
        }
    }

    var ATTRS_TO_TRANSLATE = [
        "placeholder",
        "data-placeholder",
        "title",
        "aria-label",
        "aria-description",
        "data-tooltip-content",
        "data-tooltip",
        "data-title"
    ];
    var ATTR_SELECTOR = "[" + ATTRS_TO_TRANSLATE.join("], [") + "]";

    function translateElementAttributes(el, skipExclusionCheck) {
        if (!el || el.nodeType !== 1 || typeof el.getAttribute !== "function") return;
        var tag = el.tagName;
        if (tag === "SCRIPT" || tag === "STYLE") return;
        if (!skipExclusionCheck) {
            // 允许翻译 <input>/<textarea> 的 placeholder / aria-label / title 等属性，同时仍阻断代码编辑器/终端内的输入控件
            if (tag === "INPUT" || tag === "TEXTAREA") {
                if (el.parentNode && isInsideExcluded(el.parentNode)) return;
            } else if (isInsideExcluded(el)) {
                return;
            }
        }

        var origAttrStore = window.__ANTIGRAVITY_ORIG_ATTR_STORE__;
        var elAttrStore = origAttrStore.get(el);
        var hasAttrFn = typeof el.hasAttribute === "function";

        for (var a = 0; a < ATTRS_TO_TRANSLATE.length; a++) {
            var attr = ATTRS_TO_TRANSLATE[a];
            var hasThisAttr = hasAttrFn ? el.hasAttribute(attr) : (el.getAttribute(attr) !== null);
            if (!hasThisAttr) continue;

            var currentAttrVal = el.getAttribute(attr);
            if (!currentAttrVal || !currentAttrVal.trim()) continue;

            var attrRec = elAttrStore ? elAttrStore[attr] : undefined;
            var res = resolveDualTrackedRecord(attrRec, currentAttrVal, el);
            if (!res) continue;

            if (!elAttrStore) {
                elAttrStore = {};
                origAttrStore.set(el, elAttrStore);
            }
            if (!attrRec) {
                elAttrStore[attr] = res.rec;
            }
            if (res.shouldWrite) {
                el.setAttribute(attr, res.nextVal);
            }
        }
    }

    function translateSubtree(root) {
        if (!root) return;
        if (root.nodeType === 3) {
            translateTextNode(root);
            return;
        }
        if (root.nodeType === 1) {
            var rootTag = root.tagName;
            if (rootTag === "INPUT" || rootTag === "TEXTAREA") {
                translateElementAttributes(root);
                return;
            }
            if (isInsideExcluded(root)) return;

            translateElementAttributes(root, true);

            if (root.firstChild !== null) {
                var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null, false);
                var node;
                while ((node = walker.nextNode())) {
                    translateTextNode(node);
                }
            }

            if (root.childElementCount !== 0 && typeof root.querySelectorAll === "function") {
                var elementsWithAttrs = root.querySelectorAll(ATTR_SELECTOR);
                for (var i = 0; i < elementsWithAttrs.length; i++) {
                    translateElementAttributes(elementsWithAttrs[i]);
                }
            }
        }
    }

    // 8. Zero-Flash High-FPS Overlay, Tooltip & Select-Trigger Synchronization
    var POPUP_SELECTOR = '[data-radix-popper-content-wrapper], [data-floating-ui-portal], [data-side], [data-testid="context-menu-popup"], [role="tooltip"], .monaco-hover, button[aria-haspopup], [role="combobox"], [data-slot="select-trigger"]';
    var HOVER_CONTROL_SELECTOR = 'button, [role="button"], [role="tooltip"], [role="menuitem"], [data-state], [aria-describedby], [data-tooltip], [data-tooltip-content], [data-title], [title]';
    var observedPopupSet = typeof WeakSet === "function" ? new WeakSet() : null;
    var isPopupTranslating = false;
    var popupObserver = null;

    if (typeof MutationObserver === "function") {
        popupObserver = new MutationObserver(function (mutations) {
            if (isPopupTranslating || isCleanedUp) return;
            isPopupTranslating = true;
            try {
                for (var i = 0; i < mutations.length; i++) {
                    var m = mutations[i];
                    if (m.type === "characterData") {
                        translateTextNode(m.target);
                    } else if (m.type === "childList") {
                        for (var j = 0; j < m.addedNodes.length; j++) {
                            var n = m.addedNodes[j];
                            if (n.nodeType === 3) {
                                translateTextNode(n);
                            } else if (n.nodeType === 1) {
                                translateSubtree(n);
                            }
                        }
                    }
                }
                // 吞掉本次同步翻译写回产生的自身 characterData 记录，严防微任务自激
                if (typeof popupObserver.takeRecords === "function") {
                    popupObserver.takeRecords();
                }
            } finally {
                isPopupTranslating = false;
            }
        });
    }

    function observePopupContainer(el) {
        if (!popupObserver || !el || el.nodeType !== 1) return;
        if (el.tagName === "INPUT" || el.tagName === "TEXTAREA") return;
        if (observedPopupSet) {
            if (observedPopupSet.has(el)) return;
            observedPopupSet.add(el);
        }
        if (isInsideExcluded(el) || isInsideProseFlow(el)) return;
        try {
            popupObserver.observe(el, {
                childList: true,
                characterData: true,
                subtree: true
            });
        } catch (e) {}
    }

    function attachPopupObservers(root) {
        if (!popupObserver || !root || root.nodeType !== 1) return;
        if (typeof root.matches === "function" && root.matches(POPUP_SELECTOR)) {
            observePopupContainer(root);
        }
        if (typeof root.querySelectorAll === "function" && (root.childElementCount > 0 || root === document.body)) {
            var nested = root.querySelectorAll(POPUP_SELECTOR);
            for (var i = 0; i < nested.length; i++) {
                observePopupContainer(nested[i]);
            }
        }
    }

    var overlayMicrotaskQueued = false;
    var overlayRafId = null;
    var overlayTrailingTimer = null;

    function syncActiveOverlays(alreadyTranslatedRoot) {
        if (isCleanedUp) return;
        var popups = document.querySelectorAll(POPUP_SELECTOR);
        var hasContains = alreadyTranslatedRoot && typeof alreadyTranslatedRoot.contains === "function";
        for (var i = 0; i < popups.length; i++) {
            var p = popups[i];
            observePopupContainer(p);
            if (!alreadyTranslatedRoot || (p !== alreadyTranslatedRoot && (!hasContains || !alreadyTranslatedRoot.contains(p)))) {
                translateSubtree(p);
            }
        }
        if (popupObserver && typeof popupObserver.takeRecords === "function") {
            popupObserver.takeRecords();
        }
    }

    function scheduleActiveOverlays(immediate) {
        if (isCleanedUp) return;
        if (immediate && !overlayMicrotaskQueued && typeof Promise === "function") {
            overlayMicrotaskQueued = true;
            Promise.resolve().then(function () {
                overlayMicrotaskQueued = false;
                syncActiveOverlays();
            });
        }
        if (!overlayRafId) {
            if (typeof requestAnimationFrame === "function") {
                overlayRafId = requestAnimationFrame(function () {
                    overlayRafId = null;
                    syncActiveOverlays();
                });
            } else {
                syncActiveOverlays();
            }
        }
        if (immediate) {
            if (overlayTrailingTimer) clearTimeout(overlayTrailingTimer);
            overlayTrailingTimer = setTimeout(function () {
                overlayTrailingTimer = null;
                syncActiveOverlays();
            }, 45);
        }
    }

    // 9. Initial Full Page Translation & Lifecycle Hooks
    function translateWholePage() {
        if (isCleanedUp) return;
        var target = document.body || document.documentElement;
        if (target) {
            translateSubtree(target);
            attachPopupObservers(target);
        }
        syncActiveOverlays(target);
    }
    window.__antigravity_translateWholePage = translateWholePage;

    translateWholePage();

    // Event hooks with unmount tracking
    function addTrackedListener(target, eventName, handler, options) {
        target.addEventListener(eventName, handler, options);
        activeCleanups.push(function () {
            target.removeEventListener(eventName, handler, options);
        });
    }

    function scheduleTrackedTimeout(fn, delay) {
        var tid = setTimeout(fn, delay);
        activeCleanups.push(function () { clearTimeout(tid); });
    }

    if (document.readyState === "loading") {
        addTrackedListener(document, "DOMContentLoaded", translateWholePage);
    }
    addTrackedListener(window, "load", translateWholePage);
    addTrackedListener(window, "popstate", function () { scheduleTrackedTimeout(translateWholePage, 50); });
    addTrackedListener(window, "hashchange", function () { scheduleTrackedTimeout(translateWholePage, 50); });

    // Progressive lightweight scans for React initial async rendering
    var scanDelays = [80, 400];
    for (var k = 0; k < scanDelays.length; k++) {
        scheduleTrackedTimeout(translateWholePage, scanDelays[k]);
    }

    // 交互触发零延迟同帧同步 (消灭悬停切换与点击就地切换按钮文案内联更新时的英文残留)
    function triggerOverlaySync() { scheduleActiveOverlays(true); }
    function handleControlClick(e) {
        scheduleActiveOverlays(true);
        var t = e && e.target;
        if (!t || typeof t.closest !== "function") return;
        var clickedCtrl = t.closest('button, [role="button"]');
        if (clickedCtrl) {
            if (typeof Promise === "function") {
                Promise.resolve().then(function () {
                    if (!isCleanedUp) translateSubtree(clickedCtrl);
                });
            }
            if (typeof requestAnimationFrame === "function") {
                requestAnimationFrame(function () {
                    if (!isCleanedUp) translateSubtree(clickedCtrl);
                });
            }
        }
    }
    addTrackedListener(document, "click", handleControlClick, true);
    addTrackedListener(document, "contextmenu", triggerOverlaySync, true);
    addTrackedListener(document, "focusin", triggerOverlaySync, true);
    addTrackedListener(document, "keydown", function (e) {
        if (e.key === "Enter" || e.key === "Escape" || e.key === "ArrowDown" || e.key === "ArrowUp") {
            scheduleActiveOverlays(true);
        }
    }, true);

    var lastHoverControl = null;
    function handleControlHover(e) {
        var t = e.target;
        if (!t || typeof t.closest !== "function") return;
        var ctrl = t.closest(HOVER_CONTROL_SELECTOR);
        if (!ctrl) {
            lastHoverControl = null;
            return;
        }
        if (ctrl !== lastHoverControl) {
            lastHoverControl = ctrl;
            translateSubtree(ctrl);
        }
        // 在冒泡阶段即时触发微任务 + 同帧 rAF，确保与 React 共用 Tooltip 文案同帧完成翻译
        scheduleActiveOverlays(true);
    }
    addTrackedListener(document, "pointerover", handleControlHover, { passive: true, capture: false });
    addTrackedListener(document, "mouseover", handleControlHover, { passive: true, capture: false });

    // 10. High-Performance Global MutationObserver (childList only, 0-DOM-Query Fast Path)
    var SELECT_TRIGGER_SELECTOR = 'button[aria-haspopup], [role="combobox"], [data-slot="select-trigger"], select';
    var pendingSelectNodes = [];
    var selectSyncScheduled = false;
    var selectSyncTimerId = null;
    var selectSyncUsesRaf = false;

    function flushPendingSelectNodes() {
        selectSyncScheduled = false;
        selectSyncTimerId = null;
        if (isCleanedUp || pendingSelectNodes.length === 0) {
            pendingSelectNodes = [];
            return;
        }
        var batch = pendingSelectNodes;
        pendingSelectNodes = [];
        for (var i = 0; i < batch.length; i++) {
            translateSubtree(batch[i]);
        }
    }

    function queueDelayedSelectSync(el) {
        if (!el || el.nodeType !== 1 || isInsideExcluded(el)) return;
        var found = false;
        if (typeof el.matches === "function" && el.matches(SELECT_TRIGGER_SELECTOR)) {
            if (pendingSelectNodes.indexOf(el) === -1) pendingSelectNodes.push(el);
            found = true;
        }
        if (typeof el.querySelectorAll === "function" && el.childElementCount > 0) {
            var triggers = el.querySelectorAll(SELECT_TRIGGER_SELECTOR);
            for (var i = 0; i < triggers.length; i++) {
                if (pendingSelectNodes.indexOf(triggers[i]) === -1) pendingSelectNodes.push(triggers[i]);
                found = true;
            }
        }
        if (found && !selectSyncScheduled) {
            selectSyncScheduled = true;
            if (typeof requestAnimationFrame === "function") {
                selectSyncUsesRaf = true;
                selectSyncTimerId = requestAnimationFrame(flushPendingSelectNodes);
            } else {
                selectSyncUsesRaf = false;
                selectSyncTimerId = setTimeout(flushPendingSelectNodes, 16);
            }
        }
    }

    var isTranslating = false;
    var observer = typeof MutationObserver === "function" ? new MutationObserver(function (mutations) {
        if (isTranslating || isCleanedUp) return;
        isTranslating = true;
        try {
            for (var i = 0; i < mutations.length; i++) {
                var m = mutations[i];
                if (m.type === "childList") {
                    for (var j = 0; j < m.addedNodes.length; j++) {
                        var node = m.addedNodes[j];
                        if (node.nodeType === 3) {
                            translateTextNode(node);
                        } else if (node.nodeType === 1) {
                            translateSubtree(node);
                            attachPopupObservers(node);
                            queueDelayedSelectSync(node);
                        }
                    }
                }
            }
        } finally {
            isTranslating = false;
        }
    }) : null;

    var rootToObserve = document.documentElement || document.body;
    if (observer && rootToObserve) {
        observer.observe(rootToObserve, {
            childList: true,
            subtree: true
        });
        activeCleanups.push(function () {
            observer.disconnect();
        });
    }

    // 11. Global Self-Teardown Handler for Hot Script Reloading
    window.__antigravity_cleanup_i18n = function () {
        isCleanedUp = true;
        if (observer) {
            try { observer.disconnect(); } catch (e) {}
        }
        if (popupObserver) {
            try { popupObserver.disconnect(); } catch (e) {}
        }
        if (overlayRafId && typeof cancelAnimationFrame === "function") {
            try { cancelAnimationFrame(overlayRafId); } catch (e) {}
            overlayRafId = null;
        }
        if (overlayTrailingTimer) {
            try { clearTimeout(overlayTrailingTimer); } catch (e) {}
            overlayTrailingTimer = null;
        }
        if (selectSyncTimerId) {
            try {
                if (selectSyncUsesRaf && typeof cancelAnimationFrame === "function") {
                    cancelAnimationFrame(selectSyncTimerId);
                } else {
                    clearTimeout(selectSyncTimerId);
                }
            } catch (e) {}
            selectSyncTimerId = null;
            selectSyncScheduled = false;
        }
        pendingSelectNodes = [];
        lastHoverControl = null;
        for (var c = 0; c < activeCleanups.length; c++) {
            try { activeCleanups[c](); } catch (e) {}
        }
        activeCleanups = [];
        console.log("[Antigravity i18n] Localization runner v" + RUNNER_VERSION + " successfully cleaned up.");
    };

    // 12. Loss-free Hot Reload Entry Point
    window.__antigravity_reload_i18n = function (newData) {
        if (!newData || typeof newData !== "object") return;
        try {
            applyI18nData(newData);
            // 基于 WeakMap 中的原版英文快照进行 100% 无损重新评估与翻译
            translateWholePage();
            console.log("[Antigravity i18n Hot-Reload] Successfully reloaded dictionary and updated UI.");
        } catch (e) {
            console.error("[Antigravity i18n Hot-Reload] Reload error:", e);
        }
    };

    // 暴露核心方法
    window.__antigravity_getTranslatedText = getTranslatedText;

    console.log("[Antigravity i18n] Localization runner v4.0 (Zero-Distortion High-FPS Architecture) initialized.");
})();
