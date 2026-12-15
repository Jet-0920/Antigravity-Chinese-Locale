#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT_DIR = path.resolve(__dirname, "..");
const DEFAULT_RUNNER = path.join(ROOT_DIR, "scripts", "i18n_runner.js");
const DEFAULT_DICT = path.join(ROOT_DIR, "scripts", "i18n_data.json");
const DEFAULT_OPTIMIZED = "C:\\Users\\22832\\Documents\\ChatGPT\\antigravity异常卡顿原因排查\\i18n_runner_live.optimized.js";

function parseArgs(argv) {
    const opts = {
        runner: DEFAULT_RUNNER,
        dictionary: DEFAULT_DICT,
        optimized: fs.existsSync(DEFAULT_OPTIMIZED) ? DEFAULT_OPTIMIZED : null,
        json: false
    };
    for (let i = 0; i < argv.length; i++) {
        const arg = argv[i];
        if (arg === "--runner" && argv[i + 1]) {
            opts.runner = path.resolve(argv[++i]);
        } else if (arg === "--dictionary" && argv[i + 1]) {
            opts.dictionary = path.resolve(argv[++i]);
        } else if (arg === "--optimized" && argv[i + 1]) {
            opts.optimized = path.resolve(argv[++i]);
        } else if (arg === "--no-optimized") {
            opts.optimized = null;
        } else if (arg === "--json") {
            opts.json = true;
        } else if (arg === "--help" || arg === "-h") {
            console.log("Usage: node tests/test_rule_parity.js [--runner path] [--optimized path | --no-optimized] [--dictionary path] [--json]");
            process.exit(0);
        } else {
            throw new Error("Unknown argument: " + arg);
        }
    }
    return opts;
}

// Minimal DOM mock supporting ancestor traversal, attributes, closest(), and LiveI18n.start
function createMockDom() {
    class MockNode {
        constructor(nodeType) {
            this.nodeType = nodeType;
            this.parentNode = null;
            this.childNodes = [];
        }
        get parentElement() {
            return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null;
        }
        appendChild(child) {
            child.parentNode = this;
            this.childNodes.push(child);
            return child;
        }
        contains(other) {
            let curr = other;
            while (curr) {
                if (curr === this) return true;
                curr = curr.parentNode;
            }
            return false;
        }
    }

    class MockTextNode extends MockNode {
        constructor(data) {
            super(3);
            this.data = data;
            this.nodeValue = data;
        }
        get textContent() {
            return this.data;
        }
    }

    function matchesSimpleSelector(el, selector) {
        for (const part of selector.split(",").map((s) => s.trim()).filter(Boolean)) {
            if (matchesSingle(el, part)) return true;
        }
        return false;
    }

    function matchesSingle(el, part) {
        if (!el || el.nodeType !== 1) return false;
        // Support combinations like section[aria-label="Readme"], .markdown, [class*="quota"], tag
        let rest = part;
        const tagMatch = /^([a-zA-Z0-9_-]+)/.exec(rest);
        if (tagMatch) {
            if (el.tagName !== tagMatch[1].toUpperCase()) return false;
            rest = rest.slice(tagMatch[0].length);
        }
        while (rest.length > 0) {
            if (rest[0] === ".") {
                const m = /^\.([a-zA-Z0-9_-]+)/.exec(rest);
                if (!m) return false;
                const cls = String(el.className || "").split(/\s+/);
                if (!cls.includes(m[1])) return false;
                rest = rest.slice(m[0].length);
            } else if (rest[0] === "[") {
                const m = /^\[([a-zA-Z0-9_-]+)(?:(\*?=)"([^"]*)")?\]/.exec(rest);
                if (!m) return false;
                const val = el.getAttribute(m[1]);
                if (!m[2]) {
                    if (val === null) return false;
                } else if (m[2] === "=") {
                    if (val !== m[3]) return false;
                } else if (m[2] === "*=") {
                    if (val === null || !String(val).includes(m[3])) return false;
                }
                rest = rest.slice(m[0].length);
            } else {
                return false;
            }
        }
        return true;
    }

    class MockElement extends MockNode {
        constructor(tagName, attrs = {}, text = null) {
            super(1);
            this.tagName = String(tagName).toUpperCase();
            this._attrs = Object.create(null);
            for (const [k, v] of Object.entries(attrs)) {
                if (v !== undefined && v !== null) {
                    this._attrs[k] = String(v);
                }
            }
            this.isContentEditable = this._attrs.contenteditable === "true";
            if (typeof text === "string") {
                this.appendChild(new MockTextNode(text));
            }
        }
        get className() {
            return this._attrs.class || "";
        }
        set className(v) {
            this._attrs.class = String(v);
        }
        get firstChild() {
            return this.childNodes[0] || null;
        }
        get childElementCount() {
            return this.childNodes.filter((c) => c.nodeType === 1).length;
        }
        get textContent() {
            return this.childNodes.map((c) => c.textContent).join("");
        }
        hasAttributes() {
            return Object.keys(this._attrs).length > 0;
        }
        hasAttribute(name) {
            return Object.prototype.hasOwnProperty.call(this._attrs, name);
        }
        getAttribute(name) {
            return this.hasAttribute(name) ? this._attrs[name] : null;
        }
        setAttribute(name, value) {
            this._attrs[name] = String(value);
        }
        closest(selector) {
            let curr = this;
            while (curr && curr.nodeType === 1) {
                if (matchesSimpleSelector(curr, selector)) return curr;
                curr = curr.parentNode;
            }
            return null;
        }
        querySelectorAll() {
            return [];
        }
        matches(selector) {
            return matchesSimpleSelector(this, selector);
        }
    }

    class MockMutationObserver {
        constructor() {}
        observe() {}
        disconnect() {}
        takeRecords() { return []; }
    }

    const html = new MockElement("HTML");
    const body = new MockElement("BODY");
    html.appendChild(body);
    const root = new MockElement("DIV", { id: "localization-root" });
    body.appendChild(root);

    const doc = {
        documentElement: html,
        body,
        readyState: "complete",
        addEventListener() {},
        removeEventListener() {},
        createTreeWalker() { return { nextNode() { return null; } }; },
        createNodeIterator() { return { nextNode() { return null; } }; },
        querySelectorAll() { return []; }
    };
    const win = {
        document: doc,
        NodeFilter: { SHOW_ELEMENT: 1, SHOW_TEXT: 4 },
        MutationObserver: MockMutationObserver,
        performance: { now: () => 0 },
        requestAnimationFrame: () => 1,
        cancelAnimationFrame: () => {},
        addEventListener() {},
        removeEventListener() {},
        setTimeout,
        clearTimeout,
        Promise,
        Map,
        WeakMap,
        WeakSet,
        Set,
        RegExp,
        console: { log() {}, error() {}, warn() {} }
    };
    doc.defaultView = win;
    html.ownerDocument = doc;
    body.ownerDocument = doc;
    root.ownerDocument = doc;

    function mount(chain) {
        let parent = root;
        for (const el of chain) {
            el.ownerDocument = doc;
            parent.appendChild(el);
            parent = el;
        }
        return parent;
    }

    function textIn(chain, text = "plain text") {
        const parent = mount(chain);
        const tn = new MockTextNode(text);
        tn.ownerDocument = doc;
        parent.appendChild(tn);
        return tn;
    }

    return { win, doc, root, MockElement, MockTextNode, mount, textIn };
}

function loadLegacyRunner(scriptSource, dictionary) {
    const dom = createMockDom();
    const sandbox = {
        ...dom.win,
        window: null,
        globalThis: null,
        self: null
    };
    sandbox.window = sandbox;
    sandbox.globalThis = sandbox;
    sandbox.self = sandbox;
    sandbox.__ANTIGRAVITY_I18N_DATA__ = JSON.parse(JSON.stringify(dictionary));
    vm.createContext(sandbox);
    vm.runInContext(scriptSource, sandbox, { filename: "i18n_runner.js" });

    return {
        dom,
        sandbox,
        translateText(text, contextNode = null) {
            return sandbox.__antigravity_getTranslatedText(text, contextNode);
        },
        lookupLabel(map, label) {
            if (map.has(label) || typeof label !== "string") return map.get(label);
            // In legacy runner, Map.prototype.has/get are hooked directly
            return map.get(label);
        },
        reload(nextDict) {
            sandbox.__antigravity_reload_i18n(JSON.parse(JSON.stringify(nextDict)));
        },
        cleanup() {
            sandbox.__antigravity_cleanup_i18n();
        }
    };
}

function loadOptimizedRunner(scriptSource, dictionary) {
    const dom = createMockDom();
    const sandbox = {
        ...dom.win,
        window: null,
        globalThis: null,
        self: null
    };
    sandbox.window = sandbox;
    sandbox.globalThis = sandbox;
    sandbox.self = sandbox;
    vm.createContext(sandbox);
    const origMapHas = sandbox.Map.prototype.has;
    const origMapGet = sandbox.Map.prototype.get;
    vm.runInContext(scriptSource, sandbox, { filename: "i18n_runner_live.optimized.js" });
    const ctrl = sandbox.LiveI18n.start({
        root: dom.root,
        dictionary: JSON.parse(JSON.stringify(dictionary))
    });

    return {
        dom,
        sandbox,
        ctrl,
        origMapHas,
        origMapGet,
        translateText(text, contextNode = null) {
            return ctrl.translateText(text, contextNode);
        },
        lookupLabel(map, label) {
            return ctrl.lookupLabel(map, label);
        },
        reload(nextDict) {
            ctrl.reload(JSON.parse(JSON.stringify(nextDict)));
        },
        cleanup() {
            ctrl.stop();
        }
    };
}

// Lightweight regex sample generator for verifying all regex_rules
function generateSampleForRegex(pattern) {
    let i = 0;

    function parseAlternation() {
        const branches = [parseSequence()];
        while (i < pattern.length && pattern[i] === "|") {
            i++;
            branches.push(parseSequence());
        }
        // Prefer branches with ASCII letters/digits so tests are realistic
        branches.sort((a, b) => scoreBranch(b) - scoreBranch(a));
        return branches[0];
    }

    function scoreBranch(s) {
        if (!s) return -1;
        return /[a-zA-Z0-9]/.test(s) ? s.length + 10 : s.length;
    }

    function parseSequence() {
        let out = "";
        while (i < pattern.length && pattern[i] !== "|" && pattern[i] !== ")") {
            const atom = parseAtom();
            const q = parseQuantifier();
            out += applyQuantifier(atom, q);
        }
        return out;
    }

    function parseQuantifier() {
        if (i >= pattern.length) return { min: 1, max: 1 };
        const ch = pattern[i];
        if (ch === "*") {
            i++;
            if (pattern[i] === "?") i++;
            return { min: 0, max: 1 };
        }
        if (ch === "+") {
            i++;
            if (pattern[i] === "?") i++;
            return { min: 1, max: 2 };
        }
        if (ch === "?") {
            i++;
            if (pattern[i] === "?") i++;
            return { min: 0, max: 1 };
        }
        if (ch === "{") {
            const m = /^\{(\d+)(?:,(\d*))?\}\??/.exec(pattern.slice(i));
            if (m) {
                i += m[0].length;
                const min = parseInt(m[1], 10);
                const max = m[2] === undefined ? min : (m[2] === "" ? min + 1 : parseInt(m[2], 10));
                return { min, max };
            }
        }
        return { min: 1, max: 1 };
    }

    function applyQuantifier(atom, q) {
        if (atom === null) return "";
        if (q.min === 0 && q.max === 1) {
            // Omit optional whitespace/punctuation if unneeded, keep content if short
            return atom === " " ? "" : atom;
        }
        const count = Math.max(1, q.min);
        return atom.repeat(count);
    }

    function parseAtom() {
        const ch = pattern[i];
        if (ch === "^" || ch === "$") {
            i++;
            return null;
        }
        if (ch === "\\") {
            i++;
            const esc = pattern[i++];
            if (esc === "d") return "5";
            if (esc === "s") return " ";
            if (esc === "w") return "x";
            if (esc === "b" || esc === "B") return null;
            if (esc === "n") return "\n";
            if (esc === "t") return "\t";
            if (esc === "u") {
                const hex = pattern.slice(i, i + 4);
                i += 4;
                return String.fromCharCode(parseInt(hex, 16));
            }
            return esc;
        }
        if (ch === ".") {
            i++;
            return "x";
        }
        if (ch === "[") {
            return parseCharClass();
        }
        if (ch === "(") {
            i++;
            if (pattern[i] === "?") {
                if (pattern[i + 1] === ":") {
                    i += 2;
                } else if (pattern[i + 1] === "=" || pattern[i + 1] === "!") {
                    // Lookahead: skip without emitting
                    let depth = 1;
                    i += 2;
                    while (i < pattern.length && depth > 0) {
                        if (pattern[i] === "\\") { i += 2; continue; }
                        if (pattern[i] === "(") depth++;
                        else if (pattern[i] === ")") depth--;
                        i++;
                    }
                    return null;
                }
            }
            const inner = parseAlternation();
            if (pattern[i] === ")") i++;
            return inner;
        }
        i++;
        return ch;
    }

    function parseCharClass() {
        i++; // skip '['
        let negated = false;
        if (pattern[i] === "^") {
            negated = true;
            i++;
        }
        const candidates = [];
        while (i < pattern.length && pattern[i] !== "]") {
            if (pattern[i] === "\\") {
                i++;
                const esc = pattern[i++];
                if (esc === "d") candidates.push("5");
                else if (esc === "s") candidates.push(" ");
                else if (esc === "w") candidates.push("a");
                else if (esc === "u") {
                    const hex = pattern.slice(i, i + 4);
                    i += 4;
                    candidates.push(String.fromCharCode(parseInt(hex, 16)));
                } else candidates.push(esc);
            } else if (pattern[i + 1] === "-" && pattern[i + 2] && pattern[i + 2] !== "]") {
                const start = pattern[i];
                i += 3;
                candidates.push(start);
            } else {
                candidates.push(pattern[i++]);
            }
        }
        if (pattern[i] === "]") i++;
        if (negated) {
            for (const c of ["a", "1", " ", "_"]) {
                if (!candidates.includes(c)) return c;
            }
            return "Z";
        }
        const alpha = candidates.find((c) => /[a-zA-Z0-9]/.test(c));
        return alpha || candidates[0] || "a";
    }

    return parseAlternation();
}

function buildContextMap(dom) {
    const { MockElement, textIn } = dom;
    return {
        null: null,
        uiButton: textIn([new MockElement("BUTTON")]),
        uiToolbar: textIn([new MockElement("DIV", { class: "toolbar" }), new MockElement("SPAN")]),
        uiTooltip: textIn([new MockElement("DIV", { role: "tooltip" })]),
        neutralDiv: textIn([new MockElement("DIV")]),
        headingH2: textIn([new MockElement("H2")]),
        proseHeadingH2: textIn([new MockElement("ARTICLE", { class: "chat-message-content" }), new MockElement("H2")]),
        proseP: textIn([new MockElement("ARTICLE", { class: "chat-message-content" }), new MockElement("P")]),
        proseButton: textIn([new MockElement("ARTICLE", { class: "chat-message-content" }), new MockElement("BUTTON")]),
        proseDescribedBy: textIn([new MockElement("ARTICLE", { class: "chat-message-content" }), new MockElement("SPAN", { "aria-describedby": "tip" })]),
        proseBadge: textIn([new MockElement("ARTICLE", { class: "chat-message-content" }), new MockElement("SPAN", { class: "badge", "aria-describedby": "tip" })]),
        readmeSection: textIn([new MockElement("SECTION", { "aria-label": "Readme" }), new MockElement("SPAN")]),
        markdownDiv: textIn([new MockElement("DIV", { class: "markdown" }), new MockElement("SPAN")]),
        quotaInsideArticle: textIn([new MockElement("ARTICLE"), new MockElement("DIV", { class: "quota-card" }), new MockElement("SPAN")]),
        metricInsideProse: textIn([new MockElement("DIV", { class: "prose" }), new MockElement("DIV", { class: "metric-box" }), new MockElement("SPAN")]),
        schedValid: textIn([new MockElement("SECTION"), new MockElement("DIV", {}, "Runs Daily at 9:00 AM")]),
        schedPlain: textIn([new MockElement("SECTION"), new MockElement("DIV", {}, "Open the door at noon")]),
        schedProse: textIn([new MockElement("ARTICLE", { class: "chat-message-content" }), new MockElement("SECTION"), new MockElement("DIV", {}, "Daily at 9:00 AM")])
    };
}

function runSuite(opts) {
    const dictionary = JSON.parse(fs.readFileSync(opts.dictionary, "utf8").replace(/^\uFEFF/, ""));
    const legacySource = fs.readFileSync(opts.runner, "utf8").replace(/^\uFEFF/, "");
    const legacy = loadLegacyRunner(legacySource, dictionary);
    const optimized = opts.optimized
        ? loadOptimizedRunner(fs.readFileSync(opts.optimized, "utf8").replace(/^\uFEFF/, ""), dictionary)
        : null;

    const legacyCtx = buildContextMap(legacy.dom);
    const optCtx = optimized ? buildContextMap(optimized.dom) : null;

    let totalComparisons = 0;

    function check(text, ctxKey, expected, label) {
        const actualLegacy = legacy.translateText(text, legacyCtx[ctxKey]);
        assert.equal(actualLegacy, expected, `[legacy] ${label || `${ctxKey}:${JSON.stringify(text)}`}`);
        if (optimized) {
            const actualOpt = optimized.translateText(text, optCtx[ctxKey]);
            assert.equal(actualOpt, actualLegacy, `[parity] ${label || `${ctxKey}:${JSON.stringify(text)}`}`);
            totalComparisons++;
        }
    }

    function checkParityOnly(text, ctxKey, label) {
        const actualLegacy = legacy.translateText(text, legacyCtx[ctxKey]);
        if (optimized) {
            const actualOpt = optimized.translateText(text, optCtx[ctxKey]);
            assert.equal(actualOpt, actualLegacy, `[parity] ${label || `${ctxKey}:${JSON.stringify(text)}`}`);
            totalComparisons++;
        }
        return actualLegacy;
    }

    // 1. Context & Ambiguity (Open / Usage / Isolated State / Single Word)
    check("Open", "uiButton", "打开", "Open in button");
    check("Open", "uiToolbar", "打开", "Open in toolbar");
    check("Open", "proseButton", "打开", "Open in button inside prose");
    check("Open", "proseBadge", "打开", "Open in badge inside prose");
    check("Open", "proseDescribedBy", null, "Open (high-ambiguity) requires UI control context even with aria-describedby");
    check("Settings", "proseDescribedBy", "设置", "Settings allowed in aria-describedby inside prose");
    check("Open", "null", "打开", "Open in headless null context");
    check("Open", "neutralDiv", null, "Open blocked in neutral div");
    check("Open", "proseP", null, "Open blocked in prose paragraph");
    check("Open", "proseHeadingH2", null, "Open blocked in prose heading");

    check("Usage", "headingH2", "使用说明", "Usage in heading");
    check("Usage", "proseHeadingH2", "使用说明", "Usage in prose heading");
    check("Usage", "readmeSection", "使用说明", "Usage in Readme section");
    check("Usage", "markdownDiv", "使用说明", "Usage in .markdown");
    check("Usage", "quotaInsideArticle", "用量", "Usage in quota-card inside article");
    check("Usage", "metricInsideProse", "用量", "Usage in metric inside prose");
    check("Usage", "uiButton", "用量", "Usage in button");
    check("Usage", "neutralDiv", "用量", "Usage in neutral div");
    check("Usage", "null", "用量", "Usage in null context");

    check("Working...", "proseP", dictionary.exact["Working..."], "Isolated state word allowed in prose");
    check("Settings", "proseP", null, "Non-isolated single word blocked in prose");
    check("Settings", "neutralDiv", "设置", "Non-high-ambiguity word allowed in neutral div");

    // 2. Technical entities & Whitespace & D2/D3/D4
    check("https://antigravity.google/docs", "uiButton", null, "Tech URL");
    check("C:\\Users\\demo\\app.py", "uiButton", null, "Tech Windows path");
    check("/usr/local/bin/node", "uiButton", null, "Tech POSIX path");
    check("scripts/i18n_runner.js", "uiButton", null, "Tech file extension");
    check("v2.1.0-beta.1", "uiButton", null, "Tech semver");
    check("git status", "uiButton", null, "Tech CLI command");
    check("go test", "uiButton", null, "Tech go subcommand");
    check("run_demo", "uiButton", null, "Tech snake_case");
    check("camelCaseName", "uiButton", null, "Tech camelCase");

    check("  Settings  ", "uiButton", "  设置  ", "Leading/trailing whitespace preserved");
    check("SETTINGS", "uiButton", "设置", "D3 lowercase self-healing in UI control");
    check("SETTINGS", "neutralDiv", null, "D3 lowercase blocked in neutral div");
    check("SETTINGS", "proseP", null, "D3 lowercase blocked in prose");
    check("SETTINGS", "null", "设置", "D3 lowercase allowed in null context");

    // 3. Dynamic Rules B, C, C2..C20, D4
    check("You have used some of your weekly limit, it will fully refresh in 2 days, 4 hours.", "proseP",
        "您已消耗了部分本周额度，将在 2 天 4 小时 后完全刷新。", "B weekly used");
    check("You have reached your 5-hour limit, it will fully refresh in 1h 30m.", "proseP",
        "您已达到 5 小时滑动窗口额度上限，将在 1 小时 30 分钟 后完全刷新。", "B 5-hour reached");

    check("% left", "uiButton", "% 剩余", "C % left");
    check("%left", "uiButton", "% 剩余", "C %left");
    check("87.5% left", "uiButton", "87.5% 剩余", "C pct left");
    check("4 left", "uiButton", "剩余 4", "C num left");
    check("Resets in 2d 5h", "uiButton", "2天5小时后重置", "C resets d h");
    check("Resets in 3h 20m", "uiButton", "3小时20分钟后重置", "C resets h m");
    check("Resets in 45m", "uiButton", "45 分钟后重置", "C resets duration");

    check("now", "uiButton", "刚刚", "C2 now");
    check("Just now", "uiButton", "刚刚", "C2 Just now");
    check("yesterday", "uiButton", "昨天", "C2 yesterday");
    check("< 1 min ago", "uiButton", "1 分钟内", "C2 < 1 min ago");
    check("Less than a minute ago", "uiButton", "1 分钟内", "C2 less than a minute ago");
    check("19m ago", "uiButton", "19 分钟前", "C2 m ago");
    check("2h ago", "uiButton", "2 小时前", "C2 h ago");
    check("5s ago", "uiButton", "5 秒前", "C2 s ago");
    check("3d ago", "uiButton", "3 天前", "C2 d ago");
    check("2w ago", "uiButton", "2 周前", "C2 w ago");
    check("4mo ago", "uiButton", "4 个月前", "C2 mo ago");
    check("1y ago", "uiButton", "1 年前", "C2 y ago");

    check("Started voice chat · 10:00", "uiButton", "已开启语音对话 · 10:00", "C3 started");
    check("Stopped voice chat", "uiButton", "已结束语音对话", "C3 stopped");
    check("Ended voice chat - 1m", "uiButton", "已结束语音对话 - 1m", "C3 ended");

    check("Voice speed, 1.5x", "uiButton", "语速：1.5x", "C4 voice speed");
    check("Mute mic (Ctrl+M)", "uiButton", "静音麦克风 (Ctrl+M)", "C5 mute mic");
    check("Unmute mic", "uiButton", "取消麦克风静音", "C5 unmute mic");
    check("✕ End", "uiButton", "✕ 结束", "C6 icon end");
    check("× Cancel", "uiButton", "× 取消", "C6 icon cancel");

    check("Settings (all agent edits)", "uiButton", "设置 (所有智能体编辑)", "C8 agent edits");
    check("Open (user edits)", "uiButton", "打开 (用户编辑)", "C8 user edits");

    check("Your plan: Pro", "uiButton", "当前方案：Pro", "C11 plan Pro");
    check("Your plan: failed refactor", "proseP", null, "C11 bad-word guard");
    check("Your plan: " + "A".repeat(40), "proseP", null, "C11 length guard");

    check("Model cannot be changed while the agent is running.", "uiButton", "智能体运行过程中无法更改模型", "C12 model");
    check("Permissions cannot be changed while agent is running", "uiButton", "智能体运行过程中无法更改权限设置", "C12 permissions");

    check("作者： using this app, you agree to its", "uiButton", "使用本应用即表示您同意其", "C13 legacy agree");

    check("Side Question: Auth flow", "uiButton", "侧边对话：Auth flow", "C14 side question");
    check("Delete Side Conversation: Old chat", "uiButton", "删除侧边对话：Old chat", "C14 delete");
    check("Open Side Question: Fix bug", "uiButton", "打开侧边对话：Fix bug", "C14 open");

    check("12:00 AM", "uiButton", "凌晨 12:00", "C15 12:00 AM");
    check("9:05 AM", "uiButton", "上午 9:05", "C15 9:05 AM");
    check("12:15 PM", "uiButton", "中午 12:15", "C15 12:15 PM");
    check("3:45 PM", "uiButton", "下午 3:45", "C15 3:45 PM");
    check("13:00 AM", "uiButton", null, "C15 invalid 13:00 AM");
    check("Daily at 9:00 AM GMT+8", "uiButton", "每天 上午 9:00 GMT+8", "C15 daily combo");
    check("Every weekday around 8:30 PM", "uiButton", "每个工作日 大约 下午 8:30", "C15 weekday around");
    check("每天 9:00 AM", "uiButton", "每天 上午 9:00", "C15 zh prefix");

    check("Flash · This computer", "uiButton", "Flash · 这台电脑", "C16 this computer");
    check("Pro • Cloud sandbox", "uiButton", "Pro • 云端沙箱", "C16 cloud sandbox");
    check("Next run: 9:00 AM", "uiButton", "下次运行：上午 9:00", "C16 next run time");
    check("Next run in 5m", "uiButton", "下次运行将于 5 分钟 后执行", "C16 next run in");
    check("Last run: 2h", "uiButton", "上次运行：2 小时", "C16 last run");
    check("at", "schedValid", "于", "C16 at in schedule context");
    check("at", "schedPlain", null, "C16 at outside schedule context");
    check("at", "schedProse", null, "C16 at blocked in prose");

    check("Claude 4 is now available on paid Pro and Ultra plans. Third-party model access will no longer be available on your current plan starting on May 1, 2026.",
        "proseP",
        "Claude 4 现已面向付费 Pro 和 Ultra 方案开放。自 2026 年 5 月 1 日起，您当前的方案将不再提供第三方模型访问权限。",
        "C17 third-party notice");
    check("Use Gemini 2.5 Pro for better quality with lower quota usage. Leaving on Sept. 15.",
        "proseP",
        "推荐改用 Gemini 2.5 Pro，以更低的配额消耗获得更高质量。本模型将于 9 月 15 日下线。",
        "C17 leaving hydrogen");
    check("Model X will be removed from Antigravity on Dec 3, 2026.",
        "proseP",
        "Model X 将于 2026 年 12 月 3 日从 Antigravity 中移除。",
        "C17 model removed");

    check("Show 5 more", "uiButton", "显示其余 5 项", "C18 bare");
    check("Show 878 more...", "uiButton", "显示其余 878 项...", "C18 bare ellipsis");
    check("Show 3 more subagents", "uiButton", "显示其余 3 个子智能体", "C18 subagents");
    check("Show 3 more files...", "uiButton", "显示其余 3 个文件...", "C18 files ellipsis");
    check("Show 12 more custom widgets", "uiButton", "显示其余 12 项 (custom widgets)", "C18 unknown noun");
    check("Search for files in the project...", "uiButton", "在当前项目中搜索文件...", "Search files in the project");
    check("Search for files in Antigravity...", "uiButton", "在 Antigravity 中搜索文件...", "Search files in workspace");
    check("Terminals", "uiButton", "终端", "Terminals heading");

    check("Models within this group: Gemini, Claude", "uiButton", "该分组包含模型：Gemini, Claude", "C19 models in group");
    check("Enter Queues after the turn.", "uiButton", "Enter 当前轮次结束后排队发送", "C19 queue key");
    check("Cmd+Enter Sends immediately", "uiButton", "Cmd+Enter 立即发送", "C19 cmd+enter");

    check("(Recommended) Settings", "uiButton", "（推荐）设置", "C20 recommended");
    check("Continue ↵", "uiButton", "继续 ↵", "C20 continue enter");
    check("Submit ⏎", "uiButton", "提交 ⏎", "C20 submit enter");

    check("Comment C", "uiButton", "评论 C", "D4 comment");
    check("Quote Ctrl+L", "uiButton", "引用 Ctrl+L", "D4 quote");
    check("Send Message Enter", "uiButton", "发送消息 Enter", "D4 send message");
    check("Actual size (100%)", "uiButton", "实际大小 (100%)", "D4 actual size");

    // 4. Precedence checks with custom reloaded dictionary
    const customDict = {
        exact: {
            "Protected phrase": "不应生效",
            "Orbit 7 active": "精确优先于正则",
            "Your plan: Pro": "精确不应覆盖C11",
            "Multi space": "空白折叠命中",
            "lowercase key": "小写命中",
            "run_demo": "技术词不应命中"
        },
        regex_rules: [
            { pattern: "^Orbit (\\d+) active$", replacement: "轨道 $1 已启用" },
            { pattern: "^Custom (\\w+)$", replacement: "自定义 $1" }
        ],
        exemptions: ["Protected phrase"],
        reverse_map: {
            "默认": ["Default", "default"],
            "单项": "SingleItem"
        }
    };
    legacy.reload(customDict);
    if (optimized) optimized.reload(customDict);

    check("Protected phrase", "uiButton", null, "Precedence: exemption beats exact");
    check("run_demo", "uiButton", null, "Precedence: tech entity beats exact");
    check("Your plan: Pro", "uiButton", "当前方案：Pro", "Precedence: C11 beats exact");
    check("Orbit 7 active", "uiButton", "精确优先于正则", "Precedence: exact beats regex_rules");
    check("Multi space", "uiButton", "空白折叠命中", "Precedence: exact");
    check("Multi\n   space", "uiButton", "空白折叠命中", "D2: whitespace collapse");
    check("LOWERCASE KEY", "uiButton", "小写命中", "D3: lowercase fallback in UI");
    check("LOWERCASE KEY", "neutralDiv", null, "D3: lowercase blocked outside UI");
    check("Custom Alpha", "uiButton", "自定义 Alpha", "E: regex hit");
    check("Custom Alpha!", "uiButton", null, "E: regex no-match");
    check("Custom " + "a".repeat(260), "neutralDiv", null, "E: >250 char blocked outside UI");
    check("Custom " + "a".repeat(260), "uiButton", "自定义 " + "a".repeat(260), "E: >250 char allowed in UI");

    // Restore full bundled dictionary
    legacy.reload(dictionary);
    if (optimized) optimized.reload(dictionary);

    // 5. Full exact dictionary sweep across 4 contexts + whitespace/lowercase variants
    const exactEntries = Object.entries(dictionary.exact);
    const sweepContexts = ["null", "uiButton", "neutralDiv", "proseP"];
    let exactChecks = 0;
    for (const [key] of exactEntries) {
        for (const ctxKey of sweepContexts) {
            checkParityOnly(key, ctxKey, `exact:${key}`);
            exactChecks++;
        }
        checkParityOnly(`  ${key}  `, "uiButton", `exact-ws:${key}`);
        checkParityOnly(key.toUpperCase(), "uiButton", `exact-upper:${key}`);
        exactChecks += 2;
    }

    // 6. Full reverse_map + lookupLabel edge cases
    const revEntries = Object.entries(dictionary.reverse_map);
    let reverseChecks = 0;
    for (const [zhLabel, aliases] of revEntries) {
        const list = Array.isArray(aliases) ? aliases : [aliases];
        for (const alias of list) {
            const m = new Map([[alias, `id:${alias}`]]);
            const legVal = legacy.lookupLabel(m, zhLabel);
            assert.equal(legVal, `id:${alias}`, `[legacy reverse] ${zhLabel} -> ${alias}`);
            if (optimized) {
                const optVal = optimized.lookupLabel(m, zhLabel);
                assert.equal(optVal, legVal, `[parity reverse] ${zhLabel} -> ${alias}`);
                totalComparisons++;
            }
            reverseChecks++;
        }
        if (list.length > 1) {
            const mMulti = new Map([
                [list[1], "second"],
                [list[0], "first"]
            ]);
            const legMulti = legacy.lookupLabel(mMulti, zhLabel);
            assert.equal(legMulti, "first", `[legacy reverse priority] ${zhLabel}`);
            if (optimized) {
                assert.equal(optimized.lookupLabel(mMulti, zhLabel), legMulti, `[parity reverse priority] ${zhLabel}`);
                totalComparisons++;
            }
        }
    }

    // Edge cases for lookupLabel
    if (optimized) {
        const undefMap = new Map([
            ["轨道控件", undefined],
            ["Orbit control", "orbit-key"],
            ["默认", ""],
            ["Default", "default-key"]
        ]);
        // Note: test with bundled dictionary plus Orbit control check
        assert.equal(optimized.lookupLabel(undefMap, "轨道控件"), undefined, "lookupLabel respects existing key with undefined value");
        assert.equal(optimized.lookupLabel(undefMap, "默认"), "", "lookupLabel respects existing key with empty string value");
        assert.equal(optimized.lookupLabel(new Map([["12:30 AM", "t1"]]), "凌晨 12:30"), "t1", "lookupLabel 凌晨 12:30");
        assert.equal(optimized.lookupLabel(new Map([["9:05 AM", "t2"]]), "上午 9:05"), "t2", "lookupLabel 上午 9:05");
        assert.equal(optimized.lookupLabel(new Map([["12:15 PM", "t3"]]), "中午 12:15"), "t3", "lookupLabel 中午 12:15");
        assert.equal(optimized.lookupLabel(new Map([["3:45 PM", "t4"]]), "下午 3:45"), "t4", "lookupLabel 下午 3:45");
        assert.equal(optimized.lookupLabel(new Map([["8:00 PM", "t5"]]), "晚上 8:00"), undefined, "lookupLabel invalid time period");
        assert.equal(optimized.lookupLabel(new Map([[123, "num"]]), 123), "num", "lookupLabel non-string existing key");
        assert.equal(optimized.lookupLabel(new Map(), null), undefined, "lookupLabel null key");
        assert.equal(optimized.sandbox.Map.prototype.has, optimized.origMapHas, "LiveI18n keeps Map.prototype.has untouched");
        assert.equal(optimized.sandbox.Map.prototype.get, optimized.origMapGet, "LiveI18n keeps Map.prototype.get untouched");
    }

    // Also verify legacy Map.prototype existing undefined key rule
    const legacyUndefMap = new Map([
        ["默认", undefined],
        ["Default", "default-key"]
    ]);
    assert.equal(legacy.lookupLabel(legacyUndefMap, "默认"), undefined, "Legacy Map.get respects existing key with undefined value");
    assert.equal(legacy.lookupLabel(new Map([["9:05 AM", "t2"]]), "上午 9:05"), "t2", "Legacy Map.get time reverse");

    // 7. Full regex_rules sweep (all regex_rules entries)
    let regexRuleMatched = 0;
    let regexSampleChecks = 0;
    for (let idx = 0; idx < dictionary.regex_rules.length; idx++) {
        const rule = dictionary.regex_rules[idx];
        const sample = generateSampleForRegex(rule.pattern);
        const re = new RegExp(rule.pattern);
        assert.equal(re.test(sample), true, `Generated sample ${JSON.stringify(sample)} should match rule #${idx}: ${rule.pattern}`);
        const res = checkParityOnly(sample, "uiButton", `regex#${idx}`);
        assert.notEqual(res, null, `regex#${idx} sample ${JSON.stringify(sample)} should translate`);
        if (res === sample.replace(re, rule.replacement)) {
            regexRuleMatched++;
        }
        regexSampleChecks++;
    }

    legacy.cleanup();
    if (optimized) optimized.cleanup();

    return {
        status: "passed",
        exactEntries: exactEntries.length,
        exactChecks,
        reverseEntries: revEntries.length,
        reverseChecks,
        regexRules: dictionary.regex_rules.length,
        regexSampleChecks,
        regexDirectHits: regexRuleMatched,
        parityEnabled: Boolean(optimized),
        totalParityComparisons: totalComparisons
    };
}

const opts = parseArgs(process.argv.slice(2));
const summary = runSuite(opts);
if (opts.json) {
    console.log(JSON.stringify(summary, null, 2));
} else {
    console.log(
        `[PASS] rule_parity: exact=${summary.exactEntries} (${summary.exactChecks} ctx checks), ` +
        `reverse=${summary.reverseEntries} (${summary.reverseChecks} alias checks), ` +
        `regex=${summary.regexRules} (${summary.regexSampleChecks} checks, ${summary.regexDirectHits} direct hits), ` +
        `parity=${summary.parityEnabled ? `0 diffs across ${summary.totalParityComparisons} comparisons` : "skipped"}`
    );
}
