"""Standalone localization regression tests and performance benchmarks in a disposable, offline Chromium context."""

import argparse
import copy
import json
import os
import statistics
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


DEFAULT_CHROME_PATH = Path(
    os.environ.get("ProgramFiles", r"C:\Program Files")
) / "Google/Chrome/Application/chrome.exe"

DICTIONARY = {
    "exact": {
        "Orbit control": "轨道控件",
        "Lunar panel": "月球面板",
        "Open switch": "打开开关",
        "Horizon hint": "地平线提示",
        "Enter an orbit": "输入轨道",
        "Open": "打开",
        "Close": "关闭",
        "Settings": "设置",
        "Working...": "处理中...",
        "lowercase hint": "小写提示",
        "Protected example": "不应翻译示例",
        "run_demo": "不应翻译标识",
    },
    "regex_rules": [
        {"pattern": r"^Orbit (\d+) active$", "replacement": "轨道 $1 已启用"},
        {"pattern": r"^Custom ([A-Za-z]+)$", "replacement": "自定义 $1"},
    ],
    "exemptions": ["Protected example"],
    "reverse_map": {
        "轨道控件": "Orbit control",
        "月球面板": ["Lunar panel", "lunar panel"],
        "打开": ["Open", "open"],
    },
}

COUNTERS = """() => {
    const counts = { documentQueries: 0, elementQueries: 0, textWalks: 0, nodeIterators: 0 };
    const documentQuery = Document.prototype.querySelectorAll;
    const elementQuery = Element.prototype.querySelectorAll;
    const createWalker = Document.prototype.createTreeWalker;
    const createIterator = Document.prototype.createNodeIterator;
    Document.prototype.querySelectorAll = function (...args) {
        counts.documentQueries++;
        return documentQuery.apply(this, args);
    };
    Element.prototype.querySelectorAll = function (...args) {
        counts.elementQueries++;
        return elementQuery.apply(this, args);
    };
    Document.prototype.createTreeWalker = function (...args) {
        counts.textWalks++;
        return createWalker.apply(this, args);
    };
    Document.prototype.createNodeIterator = function (...args) {
        counts.nodeIterators++;
        return createIterator.apply(this, args);
    };
    window.fixtureCounters = counts;
    window.fixtureMap = { has: Map.prototype.has, get: Map.prototype.get };
}"""

FIXTURE = """
<div id="localization-root">
  <button id="initial" aria-label="Horizon hint"><span id="initial-text">Orbit control</span></button>
  <button id="nested-btn" aria-label="Horizon hint">
    <svg aria-hidden="true" width="12" height="12"><path d="M0 0h12v12H0z"></path></svg>
    <span class="outer"><span id="nested-span">Orbit control</span></span>
    <span id="nested-badge" class="badge">Close</span>
  </button>
  <div role="menuitem" id="menu-nested">
    <span id="menu-label">Open switch</span>
    <kbd id="menu-kbd">Close</kbd>
  </div>
  <label id="spaces"> Lunar panel </label>
  <span id="dynamic-rule" role="status">Orbit 7 active</span>
  <span id="regex-nomatch" role="status">Orbit X active</span>
  <button id="precedence-exempt">Protected example</button>
  <button id="precedence-plan">Your plan: Pro</button>
  <button id="lowercase-ui">LOWERCASE HINT</button>
  <div id="lowercase-neutral">LOWERCASE HINT</div>

  <button id="open-btn">Open</button>
  <div class="toolbar"><span id="open-toolbar">Open</span></div>
  <div id="open-neutral">Open</div>
  <h2 id="usage-heading">Usage</h2>
  <section aria-label="Readme"><span id="usage-readme">Usage</span></section>
  <div class="markdown"><span id="usage-markdown">Usage</span></div>
  <button id="usage-btn">Usage</button>

  <article class="chat-message-content" data-message-id="synthetic">
    <h2 id="open-prose-heading">Open</h2>
    <p id="body-text">Close</p>
    <p id="open-prose">Open</p>
    <p id="prose-state">Working...</p>
    <p id="formula-prose">Value <span class="katex" data-no-translate id="formula-katex">Open</span> and <span id="formula-near">Close</span> with <code id="formula-code">Orbit control</code></p>
    <div class="quota-card"><span id="usage-quota">Usage</span></div>
    <pre><code id="code-text">Orbit control</code></pre>
    <div id="editable" contenteditable="true">Orbit control</div>
    <button id="in-prose">Close</button>
    <button id="open-in-prose">Open</button>
  </article>

  <div class="monaco-editor"><div class="view-line" id="monaco-line">Orbit control</div></div>
  <div id="no-trans-wrap" data-no-translate>
    <button id="no-trans-btn" title="Horizon hint">Orbit control</button>
    <input id="no-trans-input" placeholder="Enter an orbit" value="Orbit control">
  </div>
  <div class="xterm">
    <input id="terminal-input" placeholder="Enter an orbit" value="Orbit control">
    <span id="terminal-span">Orbit control</span>
  </div>
  <input id="normal-input" placeholder="Enter an orbit" value="Orbit control">
  <button id="technical">run_demo</button>
  <button id="tech-camel">camelCaseValue</button>
  <button id="tech-url">https://example.com/open</button>
  <button id="tech-ext">src/app.py</button>
  <button id="tech-semver">v1.2.3</button>
  <button id="tech-cli">git status</button>

  <button id="select-trigger" data-slot="select-trigger" role="combobox" aria-expanded="false">Orbit control</button>
  <div id="select-popup-host"></div>

  <div id="hover-host">
    <button id="hover-btn" aria-haspopup="menu" title="Horizon hint">
      <svg aria-hidden="true" width="10" height="10"><circle cx="5" cy="5" r="4"></circle></svg>
      <span id="hover-child-1">Orbit control</span>
      <span id="hover-child-2">Close</span>
    </button>
  </div>
  <div id="rapid-popup-host"></div>

  <div id="move-source"><button id="movable-btn">Orbit control</button></div>
  <div id="move-target"></div>
  <div id="dynamic-zone"></div>
</div>
<button id="outside">Orbit control</button>
<div id="outside-portal-host"></div>
"""

BROWSER_ARGS = [
    "--disable-background-networking",
    "--disable-sync",
    "--no-first-run",
    "--disable-default-apps",
    "--disable-features=OptimizationHints,MediaRouter",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost",
]


def load_script(page, script, dictionary, original):
    page.evaluate(COUNTERS)
    if original:
        page.evaluate(
            "(dictionary) => { window.__ANTIGRAVITY_I18N_DATA__ = dictionary; }",
            dictionary,
        )
    page.add_script_tag(content=script)
    if not original:
        page.evaluate(
            """(dictionary) => {
                window.fixtureLocalization = window.LiveI18n.start({
                    dictionary, root: document.getElementById('localization-root')
                });
            }""",
            dictionary,
        )


def wait_for(page, element, property_name, value):
    page.wait_for_function(
        """([id, key, value]) => {
            const el = document.getElementById(id);
            return el && (key === 'textContent' ? el.textContent : el.getAttribute(key)) === value;
        }""",
        arg=[element, property_name, value],
        timeout=5500,
    )


def require_equal(actual, expected, label):
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


def verify_listener_lifecycle(context, script, dictionary):
    """Verify repeated start/refresh/reload/stop cycles do not leak event listeners."""
    page = context.new_page()
    try:
        page.set_content('<div id="localization-root"><button id="cycle-btn">Orbit control</button></div>')
        page.evaluate(
            """() => {
                const origAdd = EventTarget.prototype.addEventListener;
                const origRemove = EventTarget.prototype.removeEventListener;
                const active = [];
                function normalizeCapture(options) {
                    if (typeof options === 'boolean') return options;
                    return !!(options && options.capture);
                }
                EventTarget.prototype.addEventListener = function (type, listener, options) {
                    const capture = normalizeCapture(options);
                    if (!active.some(e => e.target === this && e.type === type && e.listener === listener && e.capture === capture)) {
                        active.push({ target: this, type, listener, capture });
                    }
                    return origAdd.call(this, type, listener, options);
                };
                EventTarget.prototype.removeEventListener = function (type, listener, options) {
                    const capture = normalizeCapture(options);
                    const idx = active.findIndex(e => e.target === this && e.type === type && e.listener === listener && e.capture === capture);
                    if (idx !== -1) active.splice(idx, 1);
                    return origRemove.call(this, type, listener, options);
                };
                window.getActiveListenerCount = () => active.length;
            }"""
        )
        page.add_script_tag(content=script)
        baseline_listeners = page.evaluate("() => window.getActiveListenerCount()")
        cycle_counts = []
        for cycle in range(5):
            page.evaluate(
                """(dictionary) => {
                    const root = document.getElementById('localization-root');
                    window.cycleCtrl = window.LiveI18n.start({ dictionary, root });
                }""",
                dictionary,
            )
            wait_for(page, "cycle-btn", "textContent", "轨道控件")
            page.evaluate(
                """(dictionary) => {
                    window.cycleCtrl.refresh();
                    window.cycleCtrl.reload(dictionary);
                }""",
                dictionary,
            )
            page.wait_for_timeout(40)
            during = page.evaluate("() => window.getActiveListenerCount()")
            page.evaluate("() => window.cycleCtrl.stop()")
            after = page.evaluate("() => window.getActiveListenerCount()")
            cycle_counts.append({"cycle": cycle, "during": during, "after": after})
            require_equal(after, baseline_listeners, f"listener leak on cycle {cycle}")
        return cycle_counts
    finally:
        page.close()


def verify(context, script, bundled_dictionary):
    page = context.new_page()
    try:
        page.set_content(FIXTURE)
        load_script(page, script, DICTIONARY, original=False)
        wait_for(page, "dynamic-rule", "textContent", "轨道 7 已启用")
        wait_for(page, "tech-cli", "textContent", "git status")

        # 1. Initial context, precedence, nested controls, protection
        expected = [
            ["initial-text", "textContent", "轨道控件"],
            ["initial", "aria-label", "地平线提示"],
            ["nested-btn", "aria-label", "地平线提示"],
            ["nested-span", "textContent", "轨道控件"],
            ["nested-badge", "textContent", "关闭"],
            ["menu-label", "textContent", "打开开关"],
            ["menu-kbd", "textContent", "Close"],
            ["spaces", "textContent", " 月球面板 "],
            ["dynamic-rule", "textContent", "轨道 7 已启用"],
            ["regex-nomatch", "textContent", "Orbit X active"],
            ["precedence-exempt", "textContent", "Protected example"],
            ["precedence-plan", "textContent", "当前方案：Pro"],
            ["lowercase-ui", "textContent", "小写提示"],
            ["lowercase-neutral", "textContent", "LOWERCASE HINT"],
            ["open-btn", "textContent", "打开"],
            ["open-toolbar", "textContent", "打开"],
            ["open-neutral", "textContent", "Open"],
            ["usage-heading", "textContent", "使用说明"],
            ["usage-readme", "textContent", "使用说明"],
            ["usage-markdown", "textContent", "使用说明"],
            ["usage-btn", "textContent", "用量"],
            ["open-prose-heading", "textContent", "Open"],
            ["body-text", "textContent", "Close"],
            ["open-prose", "textContent", "Open"],
            ["prose-state", "textContent", "处理中..."],
            ["formula-katex", "textContent", "Open"],
            ["formula-near", "textContent", "Close"],
            ["formula-code", "textContent", "Orbit control"],
            ["usage-quota", "textContent", "用量"],
            ["code-text", "textContent", "Orbit control"],
            ["editable", "textContent", "Orbit control"],
            ["in-prose", "textContent", "关闭"],
            ["open-in-prose", "textContent", "打开"],
            ["monaco-line", "textContent", "Orbit control"],
            ["no-trans-btn", "textContent", "Orbit control"],
            ["no-trans-btn", "title", "Horizon hint"],
            ["no-trans-input", "placeholder", "Enter an orbit"],
            ["normal-input", "placeholder", "输入轨道"],
            ["normal-input", "value", "Orbit control"],
            ["terminal-input", "placeholder", "Enter an orbit"],
            ["terminal-input", "value", "Orbit control"],
            ["terminal-span", "textContent", "Orbit control"],
            ["technical", "textContent", "run_demo"],
            ["tech-camel", "textContent", "camelCaseValue"],
            ["tech-url", "textContent", "https://example.com/open"],
            ["tech-ext", "textContent", "src/app.py"],
            ["tech-semver", "textContent", "v1.2.3"],
            ["tech-cli", "textContent", "git status"],
            ["outside", "textContent", "Orbit control"],
        ]
        observed = page.evaluate(
            """(expected) => expected.map(([id, key]) => {
                const el = document.getElementById(id);
                if (!el) return null;
                if (key === 'textContent') return el.textContent;
                if (key === 'value') return el.value;
                return el.getAttribute(key);
            })""",
            expected,
        )
        for (element, property_name, value), actual in zip(expected, observed):
            require_equal(actual, value, f"{element}.{property_name}")

        # 2. lookupLabel edge cases & native Map untouched
        require_equal(
            page.evaluate(
                """() => {
                    const labels = new Map([['Orbit control', 'orbit-key']]);
                    const undefMap = new Map([['轨道控件', undefined], ['Orbit control', 'orbit-key']]);
                    const aliasMap = new Map([['lunar panel', 'lunar-lower'], ['Lunar panel', 'lunar-title']]);
                    const aliasFallbackMap = new Map([['lunar panel', 'lunar-lower']]);
                    const timeMap = new Map([
                        ['12:30 AM', 't-midnight'],
                        ['9:05 AM', 't-morning'],
                        ['12:15 PM', 't-noon'],
                        ['3:45 PM', 't-afternoon']
                    ]);
                    const L = window.fixtureLocalization;
                    return [
                        L.lookupLabel(labels, '轨道控件'),
                        labels.get('轨道控件'),
                        L.lookupLabel(undefMap, '轨道控件') === undefined,
                        L.lookupLabel(aliasMap, '月球面板'),
                        L.lookupLabel(aliasFallbackMap, '月球面板'),
                        L.lookupLabel(timeMap, '凌晨 12:30'),
                        L.lookupLabel(timeMap, '上午 9:05'),
                        L.lookupLabel(timeMap, '中午 12:15'),
                        L.lookupLabel(timeMap, '下午 3:45'),
                        L.lookupLabel(timeMap, '晚上 8:00') === undefined,
                        L.lookupLabel(labels, null) === undefined,
                        Map.prototype.has === window.fixtureMap.has,
                        Map.prototype.get === window.fixtureMap.get
                    ];
                }"""
            ),
            [
                "orbit-key",
                None,
                True,
                "lunar-title",
                "lunar-lower",
                "t-midnight",
                "t-morning",
                "t-noon",
                "t-afternoon",
                True,
                True,
                True,
                True,
            ],
            "lookupLabel edge cases and native Map behavior",
        )

        # 3. Late portals inside vs outside root + explicit portal container management
        page.evaluate(
            """(dictionary) => {
                const added = document.createElement('div');
                added.innerHTML = '<button id="added-button" title="Horizon hint">Orbit control</button>'
                    + '<div data-floating-ui-portal><span id="dynamic-tooltip" role="tooltip">'
                    + 'Horizon hint</span></div>';
                document.getElementById('dynamic-zone').append(added);
                document.getElementById('initial-text').firstChild.data = 'Lunar panel';
                document.getElementById('initial').setAttribute('aria-label', 'Orbit control');

                // Outside-root portal must remain untouched by #localization-root controller
                const outsidePortal = document.createElement('div');
                outsidePortal.setAttribute('data-floating-ui-portal', '');
                outsidePortal.innerHTML = '<span id="outside-portal-tip" role="tooltip">Horizon hint</span>';
                document.body.append(outsidePortal);

                // Explicitly managed outside-root portal container
                const managedHost = document.getElementById('outside-portal-host');
                window.portalLocalization = window.LiveI18n.start({ dictionary, root: managedHost });
                const managedPortal = document.createElement('div');
                managedPortal.setAttribute('data-radix-popper-content-wrapper', '');
                managedPortal.innerHTML = '<span id="managed-portal-tip" role="tooltip">Horizon hint</span>';
                managedHost.append(managedPortal);
            }""",
            DICTIONARY,
        )
        wait_for(page, "added-button", "textContent", "轨道控件")
        wait_for(page, "added-button", "title", "地平线提示")
        wait_for(page, "dynamic-tooltip", "textContent", "地平线提示")
        wait_for(page, "initial", "aria-label", "轨道控件")
        wait_for(page, "initial-text", "textContent", "月球面板")
        wait_for(page, "managed-portal-tip", "textContent", "地平线提示")
        require_equal(page.locator("#outside-portal-tip").text_content(), "Horizon hint", "unmanaged outside portal")

        page.evaluate(
            """() => {
                window.portalLocalization.stop();
                const lateUnmanaged = document.createElement('span');
                lateUnmanaged.id = 'managed-portal-after-stop';
                lateUnmanaged.setAttribute('role', 'tooltip');
                lateUnmanaged.textContent = 'Orbit control';
                document.getElementById('outside-portal-host').append(lateUnmanaged);
            }"""
        )
        page.wait_for_timeout(60)
        require_equal(
            page.locator("#managed-portal-after-stop").text_content(),
            "Orbit control",
            "managed portal after stop",
        )

        # 4. textNode.data and title/aria-label mutations + untranslatable overwrite
        page.evaluate(
            """() => {
                document.getElementById('dynamic-tooltip').firstChild.data = 'Open switch';
                document.getElementById('added-button').setAttribute('title', 'Lunar panel');
                document.getElementById('normal-input').setAttribute('placeholder', 'Horizon hint');
            }"""
        )
        wait_for(page, "dynamic-tooltip", "textContent", "打开开关")
        wait_for(page, "added-button", "title", "月球面板")
        wait_for(page, "normal-input", "placeholder", "地平线提示")

        page.evaluate(
            """() => {
                document.getElementById('added-button').setAttribute('title', 'Unmapped custom hint');
            }"""
        )
        page.wait_for_timeout(60)
        require_equal(
            page.locator("#added-button").get_attribute("title"),
            "Unmapped custom hint",
            "attribute updated to unmapped text",
        )

        # 5. Focus / keyboard popup & controlled select option selection / re-selection
        page.evaluate(
            """() => {
                const trigger = document.getElementById('select-trigger');
                const host = document.getElementById('select-popup-host');
                const optionMap = new Map([
                    ['Orbit control', 'orbit-key'],
                    ['Lunar panel', 'lunar-key'],
                    ['Open switch', 'switch-key']
                ]);
                window.selectResultKeys = [];
                function openMenu() {
                    trigger.setAttribute('aria-expanded', 'true');
                    host.innerHTML = '<div data-radix-popper-content-wrapper><div role="listbox">'
                        + '<div id="opt-1" role="option" tabindex="0">Orbit control</div>'
                        + '<div id="opt-2" role="option" tabindex="-1">Lunar panel</div>'
                        + '<div id="opt-3" role="option" tabindex="-1">Open switch</div>'
                        + '</div></div>';
                }
                function choose(optionEl) {
                    const key = window.fixtureLocalization.lookupLabel(optionMap, optionEl.textContent);
                    window.selectResultKeys.push(key);
                    trigger.textContent = optionEl.textContent;
                    host.innerHTML = '';
                    trigger.setAttribute('aria-expanded', 'false');
                }
                trigger.addEventListener('focusin', openMenu);
                trigger.addEventListener('keydown', (e) => {
                    if (e.key === 'ArrowDown') openMenu();
                    if (e.key === 'Enter') {
                        const target = document.getElementById('opt-2') || document.getElementById('opt-1');
                        if (target) choose(target);
                    }
                });
                window.chooseSelectOption = choose;
            }"""
        )
        page.focus("#select-trigger")
        wait_for(page, "opt-1", "textContent", "轨道控件")
        wait_for(page, "opt-2", "textContent", "月球面板")
        page.evaluate("() => window.chooseSelectOption(document.getElementById('opt-1'))")
        wait_for(page, "select-trigger", "textContent", "轨道控件")
        page.dispatch_event("#select-trigger", "keydown", {"key": "ArrowDown"})
        wait_for(page, "opt-2", "textContent", "月球面板")
        page.dispatch_event("#select-trigger", "keydown", {"key": "Enter"})
        wait_for(page, "select-trigger", "textContent", "月球面板")
        require_equal(
            page.evaluate("() => window.selectResultKeys"),
            ["orbit-key", "lunar-key"],
            "select & re-select resolved option keys",
        )

        # 6. Hover across child elements + pointerover/mouseover dedup + rapid open/close
        page.evaluate(
            """() => {
                for (const k of Object.keys(window.fixtureCounters)) window.fixtureCounters[k] = 0;
                const btn = document.getElementById('hover-btn');
                const c1 = document.getElementById('hover-child-1');
                const c2 = document.getElementById('hover-child-2');
                c1.dispatchEvent(new PointerEvent('pointerover', { bubbles: true, relatedTarget: document.getElementById('initial') }));
                c1.dispatchEvent(new MouseEvent('mouseover', { bubbles: true, relatedTarget: document.getElementById('initial') }));
                c2.dispatchEvent(new PointerEvent('pointerover', { bubbles: true, relatedTarget: c1 }));
                c2.dispatchEvent(new MouseEvent('mouseover', { bubbles: true, relatedTarget: c1 }));
                btn.dispatchEvent(new PointerEvent('pointerover', { bubbles: true, relatedTarget: c2 }));
                btn.dispatchEvent(new MouseEvent('mouseover', { bubbles: true, relatedTarget: c2 }));

                const rapidHost = document.getElementById('rapid-popup-host');
                for (let i = 0; i < 15; i++) {
                    rapidHost.innerHTML = '<div data-floating-ui-portal><span role="tooltip">Open switch</span></div>';
                    rapidHost.innerHTML = '';
                }
                rapidHost.innerHTML = '<div data-floating-ui-portal><span id="rapid-final-tip" role="tooltip">Horizon hint</span></div>';
            }"""
        )
        wait_for(page, "rapid-final-tip", "textContent", "地平线提示")
        require_equal(page.evaluate("() => window.fixtureCounters.documentQueries"), 0, "hover/rapid documentQueries")
        require_equal(page.evaluate("() => window.fixtureCounters.elementQueries"), 0, "hover/rapid elementQueries")

        # 7. Hot reload: add, edit, delete, rule change, node reuse, move & insert during reload
        page.evaluate(
            """() => {
                // Page updates #initial-text in-place from translated '月球面板' to new English 'Open switch'
                document.getElementById('initial-text').firstChild.data = 'Open switch';
            }"""
        )
        wait_for(page, "initial-text", "textContent", "打开开关")

        revised = copy.deepcopy(DICTIONARY)
        revised["exact"]["Orbit control"] = "轨道按钮"
        revised["exact"]["Fresh term"] = "新增词条"
        del revised["exact"]["Lunar panel"]
        revised["regex_rules"][0]["replacement"] = "正在使用轨道 $1"
        page.evaluate(
            """(dictionary) => {
                document.getElementById('added-button').setAttribute('title', 'Lunar panel');
                window.fixtureLocalization.reload(dictionary);
                // Move and insert during reload before rAF drains
                document.getElementById('move-target').append(document.getElementById('movable-btn'));
                const ins = document.createElement('button');
                ins.id = 'inserted-during-reload';
                ins.textContent = 'Fresh term';
                document.getElementById('dynamic-zone').append(ins);
            }""",
            revised,
        )
        wait_for(page, "added-button", "textContent", "轨道按钮")
        wait_for(page, "added-button", "title", "Lunar panel")
        wait_for(page, "dynamic-rule", "textContent", "正在使用轨道 7")
        wait_for(page, "initial-text", "textContent", "打开开关")
        wait_for(page, "movable-btn", "textContent", "轨道按钮")
        wait_for(page, "inserted-during-reload", "textContent", "新增词条")

        # 8. Stop and post-stop protection
        page.evaluate(
            """() => {
                document.getElementById('added-button').firstChild.data = 'Orbit control';
                window.fixtureLocalization.stop();
            }"""
        )
        page.wait_for_timeout(100)
        page.evaluate(
            """() => {
                document.getElementById('added-button').firstChild.data = 'Orbit control';
                document.getElementById('dynamic-tooltip').firstChild.data = 'Horizon hint';
                const afterStop = document.createElement('button');
                afterStop.id = 'added-after-stop';
                afterStop.textContent = 'Fresh term';
                document.getElementById('dynamic-zone').append(afterStop);
            }"""
        )
        page.wait_for_timeout(120)
        require_equal(page.locator("#added-button").text_content(), "Orbit control", "stop text observer")
        require_equal(page.locator("#dynamic-tooltip").text_content(), "Horizon hint", "stop tooltip observer")
        require_equal(page.locator("#added-after-stop").text_content(), "Fresh term", "stop childList observer")

        # 9. Listener count across repeated start/stop cycles
        listener_cycles = verify_listener_lifecycle(context, script, DICTIONARY)

        # 10. Bundled dictionary real-data smoke test
        actual = context.new_page()
        try:
            actual.set_content(
                """<div id="localization-root">
                    <button id="actual">Settings</button>
                    <button id="actual-open">Open</button>
                    <h2 id="actual-usage-h">Usage</h2>
                    <div class="quota-card"><span id="actual-usage-q">Usage</span></div>
                    <span id="actual-time">19m ago</span>
                    <button id="actual-subagents">Show 3 more subagents</button>
                </div>"""
            )
            load_script(actual, script, bundled_dictionary, original=False)
            expected_settings = bundled_dictionary.get("exact", {}).get("Settings")
            if not isinstance(expected_settings, str) or not expected_settings:
                raise AssertionError("Bundled dictionary has no exact Settings entry")
            wait_for(actual, "actual", "textContent", expected_settings)
            wait_for(actual, "actual-open", "textContent", bundled_dictionary["exact"]["Open"])
            wait_for(actual, "actual-usage-h", "textContent", "使用说明")
            wait_for(actual, "actual-usage-q", "textContent", "用量")
            wait_for(actual, "actual-time", "textContent", "19 分钟前")
            wait_for(actual, "actual-subagents", "textContent", "显示其余 3 个子智能体")
        finally:
            actual.close()

        return {"status": "passed", "listenerCycles": listener_cycles}
    finally:
        page.close()


def stress(context, script, original, hide_insertion, cpu_throttling):
    page = context.new_page()
    cdp = None
    try:
        if cpu_throttling > 1.0:
            cdp = context.new_cdp_session(page)
            cdp.send("Emulation.setCPUThrottlingRate", {"rate": cpu_throttling})

        page.set_content('<main id="localization-root"></main>')
        page.evaluate(
            """() => {
                const root = document.getElementById('localization-root');
                window.fixtureControls = [];
                for (let index = 0; index < 750; index++) {
                    const row = document.createElement('div');
                    row.innerHTML = '<button aria-haspopup="menu" title="Horizon hint">'
                        + '<span>Orbit control</span><span>Close</span></button>';
                    root.append(row);
                    fixtureControls.push(row.firstChild.firstChild);
                }
                window.fixtureLongTasks = [];
                if (PerformanceObserver.supportedEntryTypes.includes('longtask')) {
                    const observer = new PerformanceObserver(list => {
                        window.fixtureLongTasks.push(...list.getEntries().map(entry => entry.duration));
                    });
                    observer.observe({ entryTypes: ['longtask'] });
                }
            }"""
        )
        load_script(page, script, DICTIONARY, original)
        page.wait_for_function(
            "() => window.fixtureControls.every(el => el.textContent === '轨道控件')",
            timeout=15000,
        )
        page.wait_for_timeout(650)
        return page.evaluate(
            """async (hideInsertion) => {
                const root = document.getElementById('localization-root');
                const stats = window.fixtureCounters;
                const eventLoop = () => new Promise(resolve => setTimeout(resolve, 0));
                const nextFrame = () => new Promise(resolve => requestAnimationFrame(resolve));
                const reset = () => {
                    for (const name of Object.keys(stats)) stats[name] = 0;
                    window.fixtureLongTasks.length = 0;
                };
                const summarizeLongTasks = () => {
                    const tasks = window.fixtureLongTasks;
                    return {
                        longTasks: tasks.length,
                        maxLongTaskMs: tasks.length ? Math.round(Math.max(...tasks)) : 0
                    };
                };

                // 1. Hover stress across 120 controls (crossing sibling spans + pointerover/mouseover pair)
                reset();
                let started = performance.now();
                const frameWaits = [];
                for (let index = 0; index < 120; index++) {
                    const el = fixtureControls[index];
                    const sibling = el.nextElementSibling || el;
                    const relatedTarget = fixtureControls[index > 0 ? index - 1 : 749];
                    el.dispatchEvent(new PointerEvent('pointerover', { bubbles: true, relatedTarget }));
                    el.dispatchEvent(new MouseEvent('mouseover', { bubbles: true, relatedTarget }));
                    sibling.dispatchEvent(new PointerEvent('pointerover', { bubbles: true, relatedTarget: el }));
                    sibling.dispatchEvent(new MouseEvent('mouseover', { bubbles: true, relatedTarget: el }));
                    if (index % 6 === 5) {
                        const beforeFrame = performance.now();
                        await nextFrame();
                        frameWaits.push(performance.now() - beforeFrame);
                    }
                }
                await new Promise(resolve => setTimeout(resolve, 70));
                const hover = {
                    ...stats,
                    totalMs: Math.round(performance.now() - started),
                    longestFrameWaitMs: frameWaits.length ? Math.round(Math.max(...frameWaits)) : 0,
                    ...summarizeLongTasks()
                };

                // 2. Large conversation insertion (8,000 prose paragraphs + 450 buttons + sibling priority control)
                reset();
                const body = document.createElement('div');
                const rows = [];
                for (let index = 0; index < 8000; index++) {
                    const p = document.createElement('p');
                    p.textContent = 'A synthetic conversation paragraph.';
                    body.append(p);
                }
                body.className = 'chat-message-content';
                const ui = document.createElement('div');
                ui.className = 'toolbar';
                for (let index = 0; index < 450; index++) {
                    const button = document.createElement('button');
                    button.textContent = 'Orbit control';
                    ui.append(button);
                    rows.push(button);
                }
                const group = document.createElement('section');
                group.hidden = hideInsertion;
                group.append(body, ui);

                const priorityControl = document.createElement('button');
                priorityControl.id = 'stress-priority-control';
                priorityControl.textContent = 'Open switch';

                started = performance.now();
                root.append(group);
                root.append(priorityControl);
                await eventLoop();
                const insertionTurnMs = Math.round(performance.now() - started);

                let priorityControlMs = priorityControl.textContent === '打开开关' ? insertionTurnMs : null;
                let firstBatchButtonMs = rows[0].textContent === '轨道控件' ? insertionTurnMs : null;
                const insertionFrameWaits = [];
                const deadline = performance.now() + 10000;
                while ((rows[rows.length - 1].textContent !== '轨道控件' || priorityControl.textContent !== '打开开关') && performance.now() < deadline) {
                    const beforeFrame = performance.now();
                    await nextFrame();
                    const elapsed = Math.round(performance.now() - started);
                    insertionFrameWaits.push(performance.now() - beforeFrame);
                    if (priorityControlMs === null && priorityControl.textContent === '打开开关') {
                        priorityControlMs = elapsed;
                    }
                    if (firstBatchButtonMs === null && rows[0].textContent === '轨道控件') {
                        firstBatchButtonMs = elapsed;
                    }
                }
                const insertionTotalMs = Math.round(performance.now() - started);
                await new Promise(resolve => setTimeout(resolve, 70));
                const insertion = {
                    ...stats,
                    firstTimerMs: insertionTurnMs,
                    priorityControlMs: priorityControlMs ?? insertionTotalMs,
                    firstBatchButtonMs: firstBatchButtonMs ?? insertionTotalMs,
                    totalMs: insertionTotalMs,
                    longestFrameWaitMs: insertionFrameWaits.length ? Math.round(Math.max(...insertionFrameWaits)) : 0,
                    translated: rows.every(el => el.textContent === '轨道控件'),
                    priorityTranslated: priorityControl.textContent === '打开开关',
                    originalProse: body.firstChild.textContent === 'A synthetic conversation paragraph.',
                    ...summarizeLongTasks()
                };

                // 3. Rapid popup open/close stress (30 cycles)
                reset();
                const rapidHost = document.createElement('div');
                root.append(rapidHost);
                started = performance.now();
                const rapidFrameWaits = [];
                let lastTip = null;
                for (let cycle = 0; cycle < 30; cycle++) {
                    rapidHost.innerHTML = '<div data-floating-ui-portal><span role="tooltip">Horizon hint</span>'
                        + '<button role="menuitem">Orbit control</button></div>';
                    const trigger = fixtureControls[cycle % fixtureControls.length];
                    trigger.dispatchEvent(new PointerEvent('pointerover', { bubbles: true, relatedTarget: document.body }));
                    trigger.dispatchEvent(new MouseEvent('mouseover', { bubbles: true, relatedTarget: document.body }));
                    if (cycle < 29) {
                        rapidHost.innerHTML = '';
                    } else {
                        lastTip = rapidHost.querySelector('[role="tooltip"]');
                    }
                    if (cycle % 5 === 4) {
                        const beforeFrame = performance.now();
                        await nextFrame();
                        rapidFrameWaits.push(performance.now() - beforeFrame);
                    }
                }
                const rapidDeadline = performance.now() + 4000;
                while (lastTip && lastTip.textContent !== '地平线提示' && performance.now() < rapidDeadline) {
                    await nextFrame();
                }
                const rapidTotalMs = Math.round(performance.now() - started);
                await new Promise(resolve => setTimeout(resolve, 70));
                const rapidOpenClose = {
                    ...stats,
                    totalMs: rapidTotalMs,
                    longestFrameWaitMs: rapidFrameWaits.length ? Math.round(Math.max(...rapidFrameWaits)) : 0,
                    finalPopupTranslated: !!lastTip && lastTip.textContent === '地平线提示',
                    ...summarizeLongTasks()
                };

                return { hover, insertion, rapidOpenClose };
            }""",
            hide_insertion,
        )
    finally:
        if cdp is not None:
            try:
                cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
                cdp.detach()
            except Exception:
                pass
        page.close()


def summarize_trials(trials):
    if not trials:
        return {}
    summary = {}
    for phase in ("hover", "insertion", "rapidOpenClose"):
        phase_metrics = {}
        keys = [k for k, v in trials[0][phase].items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
        for key in keys:
            vals = [t[phase][key] for t in trials]
            phase_metrics[key] = {
                "median": statistics.median(vals),
                "worst": max(vals),
            }
        summary[phase] = phase_metrics
    return summary


def resolve_browser_path(browser_arg):
    if browser_arg is not None:
        return str(browser_arg)
    if DEFAULT_CHROME_PATH.exists():
        return str(DEFAULT_CHROME_PATH)
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("optimized", type=Path)
    parser.add_argument("dictionary", type=Path)
    parser.add_argument("--browser", type=Path, default=None,
                        help="Path to Chrome/Chromium executable (defaults to system Chrome if found, else Playwright Chromium).")
    parser.add_argument("--only-baseline", action="store_true")
    parser.add_argument("--skip-correctness", action="store_true")
    parser.add_argument("--hide-insertion", action="store_true",
                        help="Keep the inserted batch out of layout to isolate script work.")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--cpu-throttling", type=float, default=1.0,
                        help="Optional Chrome DevTools CPU throttling rate (e.g. 4.0 for 4x slowdown).")
    parser.add_argument("--json-out", type=Path, default=None,
                        help="Optional file path to write the JSON benchmark report.")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    if args.cpu_throttling < 1.0:
        parser.error("--cpu-throttling must be >= 1.0")

    baseline = args.baseline.read_text(encoding="utf-8-sig")
    optimized = None if args.only_baseline else args.optimized.read_text(encoding="utf-8-sig")
    dictionary = json.loads(args.dictionary.read_text(encoding="utf-8-sig"))
    executable_path = resolve_browser_path(args.browser)

    with sync_playwright() as playwright:
        launch_kwargs = {
            "headless": True,
            "chromium_sandbox": True,
            "args": BROWSER_ARGS,
            "timeout": 20000,
        }
        if executable_path:
            launch_kwargs["executable_path"] = executable_path
        browser = playwright.chromium.launch(**launch_kwargs)
        context = browser.new_context(bypass_csp=True)
        context.route("**/*", lambda route: route.abort())
        try:
            report = {
                "config": {
                    "browserVersion": browser.version,
                    "executablePath": executable_path or "playwright-chromium",
                    "repeats": args.repeats,
                    "hideInsertion": args.hide_insertion,
                    "cpuThrottling": args.cpu_throttling,
                },
                "correctness": "not run",
                "baseline": [],
                "optimized": [],
            }
            if not args.only_baseline and not args.skip_correctness:
                report["correctness"] = verify(context, optimized, dictionary)

            for _ in range(args.repeats):
                report["baseline"].append(
                    stress(context, baseline, original=True, hide_insertion=args.hide_insertion, cpu_throttling=args.cpu_throttling)
                )
                if not args.only_baseline:
                    report["optimized"].append(
                        stress(context, optimized, original=False, hide_insertion=args.hide_insertion, cpu_throttling=args.cpu_throttling)
                    )

            for trials in (report["baseline"], report["optimized"]):
                for trial in trials:
                    require_equal(trial["insertion"]["translated"], True, "stress UI output")
                    require_equal(trial["insertion"]["priorityTranslated"], True, "stress priority control output")
                    require_equal(trial["insertion"]["originalProse"], True, "stress prose output")
                    require_equal(trial["rapidOpenClose"]["finalPopupTranslated"], True, "rapid open/close final popup")
            for trial in report["optimized"]:
                require_equal(trial["hover"]["documentQueries"], 0, "hover document queries")
                require_equal(trial["rapidOpenClose"]["documentQueries"], 0, "rapid open/close document queries")

            report["summary"] = {
                "baseline": summarize_trials(report["baseline"]),
                "optimized": summarize_trials(report["optimized"]),
            }
            output = json.dumps(report, indent=2, ensure_ascii=False)
            if args.json_out:
                args.json_out.parent.mkdir(parents=True, exist_ok=True)
                args.json_out.write_text(output + "\n", encoding="utf-8")
            print(output)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
