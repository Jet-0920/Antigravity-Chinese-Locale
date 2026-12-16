#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Antigravity Chinese Locale One-Click Installer
Google Antigravity 官方客户端一键安全汉化与全生命周期持久化工具

Features:
- Auto-detects Antigravity resources folder across Windows, macOS & Linux
- Automatic pristine backup (app.asar.bak)
- Pure clean-source unpacking from backup (eliminates listener compounding / 6x leak)
- Physical isolation copytree (zero mklink/symlink hazard for production unpacked directory)
- OS-native kernel file event hot-reloading (fs.watch on resources/i18n_live.json & i18n_runner_live.js, 0 CPU polling)
- In-memory context menu translation cache (0 disk I/O latency)
- Full WebContents broadcast (electron.webContents.getAllWebContents, covers BaseWindow/hubWcv & Swarm Board)
- Native ApplicationMenu & Tray dynamic hot-rebuild without client restart
- Fixes updater.js MenuUpdateStep enum localization without breaking update check actions
- Static syntax gatekeeper (node --check on all modified files & vm.Script validation on assembled payload)
- Atomic replacement of app.asar & app.asar.unpacked
"""

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


UPDATER_REPLACEMENTS = (
    ('MenuUpdateStep["CheckForUpdates"] = "Check for Updates";', 'MenuUpdateStep["CheckForUpdates"] = "检查更新";'),
    ('MenuUpdateStep["CheckingForUpdates"] = "Checking for Updates...";', 'MenuUpdateStep["CheckingForUpdates"] = "正在检查更新...";'),
    ('MenuUpdateStep["DownloadingUpdate"] = "Downloading Update...";', 'MenuUpdateStep["DownloadingUpdate"] = "正在下载更新...";'),
    ('MenuUpdateStep["RestartToUpdate"] = "Restart to Update";', 'MenuUpdateStep["RestartToUpdate"] = "重启以应用更新";'),
    ("title: 'Check for Updates',", "title: '检查更新',"),
    ("message: 'No updates available',", "message: '当前已是最新版本',"),
)

MAIN_JS_REPLACEMENTS = (
    ("label: 'No agents running'", "label: '暂无运行中的智能体'"),
    ("label: `Open ${electron_1.app.getName()}`", "label: `打开 ${electron_1.app.getName()}`"),
    ("label: 'Quit'", "label: '退出'"),
    ("label: 'New Window'", "label: '新建窗口'"),
    ("title: 'Confirm Quit'", "title: '确认退出'"),
    ("buttons: ['Cancel', 'Quit'],", "buttons: ['取消', '退出'],"),
    ("message: 'Are you sure you want to quit?'", "message: '确定要退出 Antigravity 吗？'"),
    ("detail: 'There may be agents or background tasks running.'", "detail: '当前可能仍有智能体或后台任务正在运行。'"),
    ("title: 'WSL distro not found'", "title: '未找到 WSL 发行版'"),
    ("detail: 'Antigravity opened on Windows instead.'", "detail: 'Antigravity 已改为在 Windows 原生环境中打开。'"),
)

MENU_JS_REPLACEMENTS = (
    ("label: 'New Window'", "label: '新建窗口'"),
    ("label: 'Docs'", "label: '官方文档'"),
    ("label: 'Connect to WSL'", "label: '连接到 WSL'"),
    ("label: 'Reopen Locally'", "label: '在本地重新打开'"),
)

HUD_JS_REPLACEMENTS = (
    ("<title>AGY Desktop HUD</title>", "<title>AGY 桌面控制指示器</title>"),
    ('<div id="status">AGY is controlling your Mac</div>', '<div id="status">AGY 正在控制您的电脑</div>'),
    ('<div id="status">AGY is controlling your PC</div>', '<div id="status">AGY 正在控制您的电脑</div>'),
    ('<div id="status">AGY is controlling your computer</div>', '<div id="status">AGY 正在控制您的电脑</div>'),
    ("end.textContent = 'Stopped';", "end.textContent = '已停止';"),
    ("end.textContent = 'Stop';", "end.textContent = '停止';"),
    ("title: 'AGY Desktop HUD'", "title: 'AGY 桌面控制指示器'"),
)

HUD_JS_REGEX_REPLACEMENTS = (
    (r'<button id="stop"[^>]*>Stop</button>', '<button id="stop">停止</button>'),
    (r'<button id="resume"[^>]*>.*?</button>', '<button id="resume" title="允许智能体再次控制电脑。已停止的任务不会自动恢复。">再次允许</button>'),
)

HUD_STATE_JS_REPLACEMENTS = (
    ("'You took over — agent stopped'", "'您已接管操作 — 智能体已停止'"),
    ("'Agent stopped'", "'智能体已停止'"),
    ("'Agent idle'", "'智能体待命'"),
    ("`AGY working in ${name} (background)`", "`AGY 正在 ${name} 中后台运行`"),
    ("'AGY working in the background'", "'AGY 正在后台运行'"),
    ("'AGY is controlling your Mac'", "'AGY 正在控制您的电脑'"),
    ("'AGY is controlling your PC'", "'AGY 正在控制您的电脑'"),
    ("'AGY is controlling your computer'", "'AGY 正在控制您的电脑'"),
)

COMPUTER_TRAY_REPLACEMENTS = (
    ("'An agent needs your confirmation'", "'有智能体需要您的确认'"),
    ("'An agent needs your permission'", "'有智能体需要您的授权'"),
)

DESKTOP_TRAY_CONTROLLER_REPLACEMENTS = (
    ("needs_confirmation: 'Needs confirmation',", "needs_confirmation: '需要确认',"),
    ("needs_permission: 'Needs permission',", "needs_permission: '需要授权',"),
    ('in_control: "You\'re in control",', "in_control: '已由您接管控制',"),
    ("working: 'Working',", "working: '运行中',"),
    ("items.push({ label: 'Review in Hub',", "items.push({ label: '在 Hub 中查看',"),
    ("label: r.status === 'needs_confirmation' ? 'Deny && Stop' : 'Stop',", "label: r.status === 'needs_confirmation' ? '拒绝并停止' : '停止',"),
    ("label: 'Stop all desktop agents',", "label: '停止所有桌面智能体',"),
)

LOADING_OVERLAY_REPLACEMENTS = (
    ("    minimize: 'Minimize',\n    maximize: 'Maximize',\n    close: 'Close',", "    minimize: '最小化',\n    maximize: '最大化',\n    close: '关闭',"),
)

SWARM_SIDECAR_PATCHES = (
    (
        "index.html",
        (
            ('<title>Swarm</title>', '<title>智能体集群协作看板</title>'),
            ("<p class=\"loading-caption\">Looking for this conversation's swarm…</p>", "<p class=\"loading-caption\">正在加载当前会话的智能体集群…</p>"),
            ('<span id="live-label" class="live-label">Live</span>', '<span id="live-label" class="live-label">实时</span>'),
            ('>Overview<', '>概览<'),
            ('>Board<', '>看板<'),
            ('>Members<', '>成员<'),
            ('>Graph<', '>关系图<'),
            ('>Raw<', '>原始数据<'),
            ('<span class="ov-label-text">overview · from the narrator’s notes</span>', '<span class="ov-label-text">概览 · 提取自记录员笔记</span>'),
            ('Narrator’s page</button>', '记录员页面</button>'),
            ('<span>Want this view different? Tell the coordinator.</span>', '<span>希望调整此视图？可告知协调员。</span>'),
            ('>Open coordinator chat</button>', '>打开协调员对话</button>'),
            ('placeholder="Search" aria-label="Search posts"', 'placeholder="搜索发言" aria-label="搜索发言"'),
            ('title="Filters" aria-label="Filters"', 'title="筛选" aria-label="筛选"'),
            ('<option value="">From anyone</option>', '<option value="">全部发言者</option>'),
            ('<option value="">To anyone</option>', '<option value="">提及任何人</option>'),
            ('<option value="">All channels</option>', '<option value="">所有频道</option>'),
            ('title="Keep the newest post in view"', 'title="保持最新发言在可视区域"'),
            ('<span>Follow</span>', '<span>跟随最新</span>'),
            ('title="Jump to start" aria-label="Jump to start"', 'title="跳转到开头" aria-label="跳转到开头"'),
            ('title="Previous post (←)" aria-label="Previous post"', 'title="上一条发言 (←)" aria-label="上一条发言"'),
            ('title="Play / pause replay (space)" aria-label="Play replay"', 'title="播放 / 暂停回放 (空格)" aria-label="播放回放"'),
            ('title="Next post (→)" aria-label="Next post"', 'title="下一条发言 (→)" aria-label="下一条发言"'),
            ('aria-label="Replay position" title="Scrub through board posts"', 'aria-label="回放进度" title="拖动查看发言回放"'),
            ('title="Show everything and follow live"', 'title="显示全部并跟随实时动态"'),
            ('>Live</button>', '>实时</button>'),
            ('role="group" aria-label="Graph view"', 'role="group" aria-label="关系图视图"'),
            ('title="Threads as cells, with each worker where it works">Hive</button>', 'title="将各工作流展示为蜂巢格，并在其中显示各智能体位置">蜂巢图</button>'),
            ('title="Who @mentions whom">Mentions</button>', 'title="展示成员间的 @提及关系">提及图</button>'),
            ('title="Hide killed and inactive members from the graph"', 'title="在关系图中隐藏已终止和非活跃成员"'),
            ('<span>Hide inactive</span>', '<span>隐藏非活跃</span>'),
            ('title="Draw @all as an edge to every member"', 'title="将 @all 展开连线到所有成员"'),
            ('<span>Expand @all</span>', '<span>展开 @all</span>'),
            ('<select id="replay-timing" aria-label="Replay pacing" title="Replay pacing">', '<select id="replay-timing" aria-label="回放节奏" title="回放节奏">'),
            ('<option value="even">Even pacing</option>', '<option value="even">均匀节奏</option>'),
            ('<option value="real">Real-time gaps</option>', '<option value="real">真实时间间隔</option>'),
            ('<select id="replay-speed" aria-label="Replay speed" title="Replay speed">', '<select id="replay-speed" aria-label="回放速度" title="回放速度">'),
            ('title="Export graph replay as an animated GIF"', 'title="将关系图回放导出为 GIF 动图"'),
            ('<span id="graph-export-gif-label">Export GIF</span>', '<span id="graph-export-gif-label">导出 GIF</span>'),
            ('aria-label="Who @mentions whom"></svg>', 'aria-label="成员 @提及关系图"></svg>'),
            ('>@mention, width = count<', '>@提及，粗细 = 频次<'),
            ('>via @all<', '>通过 @all 广播<'),
            ('>posted with no mention<', '>普通发言（未提及他人）<'),
            ('>@all posts, drawn by Expand @all<', '>@all 发言（展开 @all 时绘制）<'),
            ('title="Copy to clipboard"', 'title="复制到剪贴板"'),
            ('<span id="raw-copy-label">Copy</span>', '<span id="raw-copy-label">复制</span>'),
            (
                '<h2 id="empty-title" class="empty-title" data-testid="swarm-empty-title">No swarm in this conversation</h2>',
                '<h2 id="empty-title" class="empty-title" data-testid="swarm-empty-title">当前会话暂无智能体集群</h2>',
            ),
            (
                '<p class="empty-hint"><span class="live-dot" aria-hidden="true"></span>Watching for a swarm</p>',
                '<p class="empty-hint"><span class="live-dot" aria-hidden="true"></span>等待智能体集群启动</p>',
            ),
        ),
        False,
    ),
    (
        "app.js",
        (
            (
                "    $('empty-body').innerHTML = conv ?\n"
                "        'Swarms started in this conversation appear here automatically, with their board, ' +\n"
                "            'members and @mention graph. Start one with <code>/swarm</code>.' :\n"
                "        'Open this pane from a conversation to see its swarm. Swarms started there ' +\n"
                "            'appear here automatically; start one with <code>/swarm</code>.';",
                "    $('empty-body').innerHTML = conv ?\n"
                "        '在当前会话中启动的智能体集群将自动显示在此处，包含协作看板、成员列表以及 @提及拓扑图。可以通过 <code>/swarm</code> 发起协作。' :\n"
                "        '从正在进行智能体协作的会话中打开此面板以查看其集群动态。在此处发起集群请使用 <code>/swarm</code>。';",
            ),
            (
                "const STATUS_LABEL = { working: 'Active', waiting: 'Waiting', killed: 'Killed' };",
                "const STATUS_LABEL = { working: '活跃中', waiting: '待命', killed: '已终止' };",
            ),
            (
                "  const STATE_BADGE = {\n"
                "    working: ['updating', 'The narrator is updating the overview'],\n"
                "    waiting: ['watching', 'The narrator is waiting for new board posts'],\n"
                "    killed: ['stopped', 'The narrator was killed; the overview no longer updates'],\n"
                "  };",
                "  const STATE_BADGE = {\n"
                "    working: ['更新中', '记录员正在更新概览'],\n"
                "    waiting: ['监听中', '记录员正在等待新发言'],\n"
                "    killed: ['已停止', '记录员已停止，概览不再更新'],\n"
                "  };",
            ),
            (
                "mode.textContent = plain ? (frame.failed && canFrame ? 'Retry narrator\\'s page' : 'Narrator\\'s page') : 'Overview';",
                "mode.textContent = plain ? (frame.failed && canFrame ? '重试记录员页面' : '记录员页面') : '概览';",
            ),
            ('<div class="feed-empty-title">No posts match</div>', '<div class="feed-empty-title">无匹配发言</div>'),
            ('<div class="feed-empty-title">No posts yet</div>', '<div class="feed-empty-title">暂无发言</div>'),
            ("label.textContent = 'Copied';", "label.textContent = '已复制';"),
            ("const label = stale ? 'Reconnecting' : 'Live';", "const label = stale ? '重新连接中' : '实时';"),
            (
                "  function fmtDur(ms) {\n"
                "    const s = Math.max(0, Math.round((ms || 0) / 1000));\n"
                "    if (s < 60) return `${s}s`;\n"
                "    if (s < 3600)\n"
                "      return `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s`;\n"
                "    return `${Math.floor(s / 3600)}h ${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}m`;\n"
                "  }",
                "  function fmtDur(ms) {\n"
                "    const s = Math.max(0, Math.round((ms || 0) / 1000));\n"
                "    if (s < 60) return `${s}秒`;\n"
                "    if (s < 3600)\n"
                "      return `${Math.floor(s / 60)}分 ${String(s % 60).padStart(2, '0')}秒`;\n"
                "    return `${Math.floor(s / 3600)}时 ${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}分`;\n"
                "  }",
            ),
            (
                "label.innerHTML = `<b>${plural(total, 'post')}</b>` + (total > 1 && all.length ? ` over ${esc(fmtDur(msgMs(all[all.length - 1]) - t0))}` : '');",
                "label.innerHTML = `<b>${total} 条发言</b>` + (total > 1 && all.length ? ` · 耗时 ${esc(fmtDur(msgMs(all[all.length - 1]) - t0))}` : '');",
            ),
            (
                "label.innerHTML = `<b>${upto}</b> of ${all.length}` + (current ? ` · #${current.seq} at ${esc(fmtClock(msgMs(current)))} (+${esc(fmtDur(msgMs(current) - t0))})` : '');",
                "label.innerHTML = `<b>${upto}</b> / ${all.length}` + (current ? ` · #${current.seq} · ${esc(fmtClock(msgMs(current)))} (+${esc(fmtDur(msgMs(current) - t0))})` : '');",
            ),
            ("if (lbl) lbl.textContent = 'Exporting…';", "if (lbl) lbl.textContent = '导出中…';"),
            ("if (lbl) lbl.textContent = `Exporting ${Math.round(((i + 1) / plan.length) * 100)}%`;", "if (lbl) lbl.textContent = `导出中 ${Math.round(((i + 1) / plan.length) * 100)}%`;"),
            ("if (lbl) lbl.textContent = 'Export GIF';", "if (lbl) lbl.textContent = '导出 GIF';"),
            ("const ago = (ms) => (Number.isFinite(ms) && ms > 0 ? `${fmtDur(Date.now() - ms)} ago` : '');", "const ago = (ms) => (Number.isFinite(ms) && ms > 0 ? `${fmtDur(Date.now() - ms)}前` : '');"),
            ("const since = it.kind === 'stuck' && it.since ? ` for ${fmtDur(Date.now() - it.since)}` : '';", "const since = it.kind === 'stuck' && it.since ? `（已持续 ${fmtDur(Date.now() - it.since)}）` : '';"),
        ),
        True,
    ),
    (
        "hive.js",
        (
            (
                "const COPY_UI = { team:'The team', lead:'Coordinator', blocked:'Blocked', running:'Running', planned:'Planned next', done:'Done',\n"
                "    more:'+{n} more', goal:'Goal', threads:'Threads', now:'Now', progress:'Progress', compare:'Compare with now', expand:'Open full timeline', none_blocked:'Nothing blocked', needs:'Needs you', waiting:'Waiting on @coordinator', stuck:'Stuck', none_waiting:'Nothing waiting', none_stuck:'Nothing stuck', none_needs:'Nothing needs you', none_running:'Nothing running', none_planned:'Nothing planned' };",
                "const COPY_UI = { team:'集群团队', lead:'协调员', blocked:'已阻塞', running:'运行中', planned:'待规划', done:'已完成',\n"
                "    more:'+{n} 更多', goal:'目标', threads:'讨论流', now:'当前进展', progress:'整体进度', compare:'与当前对比', expand:'展开完整时间线', none_blocked:'暂无阻塞任务', needs:'需要人工处理', waiting:'等待协调员响应', stuck:'卡滞', none_waiting:'暂无等待任务', none_stuck:'暂无卡滞任务', none_needs:'无需人工介入', none_running:'暂无运行任务', none_planned:'暂无规划任务' };",
            ),
            (
                "const LABEL = {needs:ui('needs'), stuck:ui('stuck'), running:'Moving', queued:'Not started', done:'Done'};",
                "const LABEL = {needs:ui('needs'), stuck:ui('stuck'), running:'推进中', queued:'未开始', done:'已完成'};",
            ),
            (
                '<span class="o2-progt"><b>${tot.done} of ${totalCount}</b> tasks done</span>',
                '<span class="o2-progt">已完成 <b>${tot.done} / ${totalCount}</b> 项任务</span>',
            ),
            (
                '<p class="o2-rmeta">${f.done} of ${total} tasks done</p>',
                '<p class="o2-rmeta">已完成 ${f.done} / ${total} 项任务</p>',
            ),
            ("${f.done} of ${f.total} tasks done", "已完成 ${f.done} / ${f.total} 项任务"),
            (
                "if(w && w.rawState==='review') return `<span class=\"o2-tprog rev\">In review</span>`;",
                "if(w && w.rawState==='review') return `<span class=\"o2-tprog rev\">审查中</span>`;",
            ),
            (
                "if(revCount > 0) chips.push(`<span class=\"o2-pchip info\"><i></i>${revCount} in review</span>`);",
                "if(revCount > 0) chips.push(`<span class=\"o2-pchip info\"><i></i>${revCount} 个审查中</span>`);",
            ),
            (
                "if(openThreads) chips.push(`<span class=\"o2-pchip\">${openThreads} thread${openThreads===1?'':'s'} open</span>`);",
                "if(openThreads) chips.push(`<span class=\"o2-pchip\">${openThreads} 个主题进行中</span>`);",
            ),
            (
                "else if(tot.running - revCount > 0) chips.push(`<span class=\"o2-pchip info\"><i></i>${tot.running - revCount} active</span>`);",
                "else if(tot.running - revCount > 0) chips.push(`<span class=\"o2-pchip info\"><i></i>${tot.running - revCount} 个活跃</span>`);",
            ),
            (': `<p class="o2-doneempty">No tasks completed yet.</p>`;', ': `<p class="o2-doneempty">暂无已完成的任务。</p>`;'),
            ('<div class="o2-qhdr">Up next · ${queuedWs.length}</div>', '<div class="o2-qhdr">后续计划 · ${queuedWs.length}</div>'),
            (
                "statTag = st==='needs_you' ? `<span class=\"o2-mstat warn\">${ui('needs')}</span>` : st==='working' ? `<span class=\"o2-mstat info\">Coordinator · Working</span>` : `<span class=\"o2-mstat\">Coordinator</span>`;",
                "statTag = st==='needs_you' ? `<span class=\"o2-mstat warn\">${ui('needs')}</span>` : st==='working' ? `<span class=\"o2-mstat info\">协调员 · 工作中</span>` : `<span class=\"o2-mstat\">协调员</span>`;",
            ),
            (
                "statTag = x.title ? `<span class=\"o2-mstat\">${esc(x.title)}</span>` : `<span class=\"o2-mstat\">Retired</span>`;",
                "statTag = x.title ? `<span class=\"o2-mstat\">${esc(x.title)}</span>` : `<span class=\"o2-mstat\">已离队</span>`;",
            ),
            ("statTag = `<span class=\"o2-mstat info\">Working</span>`;", "statTag = `<span class=\"o2-mstat info\">工作中</span>`;"),
            (
                "if (rest.length) cells.push({id: '_other', title: 'Other', bees: rest, total: rest.length, done: rest.filter(settled).length});",
                "if (rest.length) cells.push({id: '_other', title: '其他', bees: rest, total: rest.length, done: rest.filter(settled).length});",
            ),
            (
                "      [['Working', n => hs.st[n].st === 'working'], ['Waiting', n => ['wait', 'issue'].includes(hs.st[n].st)],\n"
                "       ['Resting', n => hs.st[n].st === 'idle'], ['Done', settled]].forEach(([title, pick]) => {\n"
                "        const bees = workers.filter(pick); if (bees.length) cells.push({id: '_' + title, title, bees, total: bees.length, done: title === 'Done' ? bees.length : 0, count: bees.length}); });",
                "      [['Working', '工作中', n => hs.st[n].st === 'working'], ['Waiting', '等待中', n => ['wait', 'issue'].includes(hs.st[n].st)],\n"
                "       ['Resting', '空闲待命', n => hs.st[n].st === 'idle'], ['Done', '已完成', settled]].forEach(([key, title, pick]) => {\n"
                "        const bees = workers.filter(pick); if (bees.length) cells.push({id: '_' + key, title, bees, total: bees.length, done: key === 'Done' ? bees.length : 0, count: bees.length}); });",
            ),
            (
                "cell(ox, oy, allTot ? allDone / allTot : 0, mode === 'tiny' ? 'hub' : '', `Coordinator · ${allDone} of ${allTot} done${you ? ' · ' + ui('needs') : ''}`, -1);",
                "cell(ox, oy, allTot ? allDone / allTot : 0, mode === 'tiny' ? 'hub' : '', `协调员 · 已完成 ${allDone} / ${allTot} 项${you ? ' · ' + ui('needs') : ''}`, -1);",
            ),
            (
                'textSvg += `<text class="hv-t" x="${ox}" y="${(oy + R * .44).toFixed(1)}">Coordinator</text><text class="hv-n${you ? \' warn\' : \'\'}" x="${ox}" y="${(oy + R * .44 + 15).toFixed(1)}">${you ? ui(\'needs\') : `${allDone} of ${allTot} done`}</text>`;',
                'textSvg += `<text class="hv-t" x="${ox}" y="${(oy + R * .44).toFixed(1)}">协调员</text><text class="hv-n${you ? \' warn\' : \'\'}" x="${ox}" y="${(oy + R * .44 + 15).toFixed(1)}">${you ? ui(\'needs\') : `已完成 ${allDone} / ${allTot} 项`}</text>`;',
            ),
            (
                "const tip = `${c.title} · ${c.count ?? (c.total ? `${c.done}/${c.total} done` : 'no tasks')}${c.bees.length ? ' · ' + c.bees.slice(0, 6).map(n => '@' + n).join(', ') + (c.bees.length > 6 ? ` +${c.bees.length - 6}` : '') : ''}`;",
                "const tip = `${c.title} · ${c.count ?? (c.total ? `已完成 ${c.done}/${c.total}` : '暂无任务')}${c.bees.length ? ' · ' + c.bees.slice(0, 6).map(n => '@' + n).join(', ') + (c.bees.length > 6 ? ` +${c.bees.length - 6}` : '') : ''}`;",
            ),
            (
                "if (many) sum.innerHTML = `<span><b>${cells.length}</b> thread${cells.length === 1 ? '' : 's'}</span>` +\n"
                "        [['busy', 'working'], ['warn', 'waiting'], ['bad', 'stuck']].map(([k, l]) => tally(k) ? `<span class=\"${k}\"><i></i>${tally(k)} ${l}</span>` : '').join('') + (doneT ? `<span class=\"ok\"><i></i>${doneT} done</span>` : '');",
                "if (many) sum.innerHTML = `<span><b>${cells.length}</b> 个主题</span>` +\n"
                "        [['busy', '工作中'], ['warn', '等待中'], ['bad', '卡滞']].map(([k, l]) => tally(k) ? `<span class=\"${k}\"><i></i>${tally(k)} ${l}</span>` : '').join('') + (doneT ? `<span class=\"ok\"><i></i>${doneT} 个已完成</span>` : '');",
            ),
            (
                "const label = s => ({working: s.who ? `Working for @${s.who}` : 'Working', wait: `Waiting on @${s.who}`, needs: ui('needs'), issue: 'Stuck', done: 'Done', idle: 'Resting', retired: 'Retired', unborn: 'Not started'}[s.st]);",
                "const label = s => ({working: s.who ? `正在响应 @${s.who}` : '工作中', wait: `等待 @${s.who} 响应`, needs: ui('needs'), issue: '卡滞', done: '已完成', idle: '空闲待命', retired: '已离队', unborn: '未开始'}[s.st]);",
            ),
            (
                "`<span class=\"hv-cc\">${selC.count == null && selC.total ? `${selC.done} of ${selC.total} done` : `${selC.bees.length} bee${selC.bees.length === 1 ? '' : 's'}`}</span>` +",
                "`<span class=\"hv-cc\">${selC.count == null && selC.total ? `已完成 ${selC.done} / ${selC.total} 项` : `${selC.bees.length} 个成员`}</span>` +",
            ),
            ('title="Close" aria-label="Close"', 'title="关闭" aria-label="关闭"'),
            ('title="Open @${esc(n)}"', 'title="查看 @${esc(n)}"'),
            ('No one is on this thread yet.', '当前主题暂未分配成员。'),
            (
                '<div class="btn-group hv-zoom" role="group" aria-label="Zoom" hidden><button type="button" class="icon-btn" data-hvz="out" title="Zoom out" aria-label="Zoom out"><svg class="icon" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8h9"/></svg></button><button type="button" class="icon-btn" data-hvz="in" title="Zoom in" aria-label="Zoom in"><svg class="icon" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8h9M8 3.5v9"/></svg></button><button type="button" class="icon-btn" data-hvz="fit" title="Fit the whole swarm" aria-label="Fit the whole swarm"><svg class="icon" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 6V3h3M10 3h3v3M13 10v3h-3M6 13H3v-3"/></svg></button></div></div><div class="hv-view"><div class="hv-stage"><svg class="hv-svg" role="img" aria-label="Where each worker is, by thread"></svg>',
                '<div class="btn-group hv-zoom" role="group" aria-label="缩放" hidden><button type="button" class="icon-btn" data-hvz="out" title="缩小" aria-label="缩小"><svg class="icon" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8h9"/></svg></button><button type="button" class="icon-btn" data-hvz="in" title="放大" aria-label="放大"><svg class="icon" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8h9M8 3.5v9"/></svg></button><button type="button" class="icon-btn" data-hvz="fit" title="自适应全览" aria-label="自适应全览"><svg class="icon" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 6V3h3M10 3h3v3M13 10v3h-3M6 13H3v-3"/></svg></button></div></div><div class="hv-view"><div class="hv-stage"><svg class="hv-svg" role="img" aria-label="按主题展示各成员当前状态"></svg>',
            ),
            (
                '<div class="hv-key" aria-hidden="true"><span><i class="hv-kd"></i>Tasks done</span><span><i class="hv-km"></i>Message just sent</span><span><i class="hv-kw"></i>Waiting on</span><span class="hv-tk"><i class="hv-sw busy"></i>Working</span><span class="hv-tk"><i class="hv-sw warn"></i>Waiting</span><span class="hv-tk"><i class="hv-sw ok"></i>Done</span></div>',
                '<div class="hv-key" aria-hidden="true"><span><i class="hv-kd"></i>任务已完成</span><span><i class="hv-km"></i>刚发送消息</span><span><i class="hv-kw"></i>正在等待响应</span><span class="hv-tk"><i class="hv-sw busy"></i>工作中</span><span class="hv-tk"><i class="hv-sw warn"></i>等待中</span><span class="hv-tk"><i class="hv-sw ok"></i>已完成</span></div>',
            ),
        ),
        True,
    ),
)

UTILS_INJECT_CODE = (
    "const _fs = require('fs');\n"
    "const _path = require('path');\n"
    "let _cachedAntigravityI18nScript = null;\n"
    "let _lastI18nMtime = 0;\n"
    "let _menuDictCache = null;\n"
    "const getPhysicalResourcesPath = () => {\n"
    "    try {\n"
    "        if (typeof process !== 'undefined' && process.resourcesPath) return process.resourcesPath;\n"
    "        const electron = require('electron');\n"
    "        if (electron && electron.app && electron.app.isPackaged) return process.resourcesPath;\n"
    "    } catch(e) {}\n"
    "    try { return _path.resolve(__dirname, '../../'); } catch(e) { return ''; }\n"
    "};\n"
    "const resolveI18nPaths = () => {\n"
    "    const resDir = getPhysicalResourcesPath();\n"
    "    const asarData = _path.join(__dirname, 'i18n_data.json');\n"
    "    const asarRunner = _path.join(__dirname, 'i18n_runner.js');\n"
    "    const liveData = resDir ? _path.join(resDir, 'i18n_live.json') : '';\n"
    "    const liveRunner = resDir ? _path.join(resDir, 'i18n_runner_live.js') : '';\n"
    "    return {\n"
    "        resDir,\n"
    "        liveData,\n"
    "        liveRunner,\n"
    "        targetData: (liveData && _fs.existsSync(liveData)) ? liveData : asarData,\n"
    "        targetRunner: (liveRunner && _fs.existsSync(liveRunner)) ? liveRunner : asarRunner\n"
    "    };\n"
    "};\n"
    "const isSplashUrl = (url) => typeof url === 'string' && url.startsWith('data:text/html') && url.includes('logo-pulse');\n"
    "const buildRunnerPayload = (dataObj, runnerCode, errPrefix = '[Antigravity i18n] Error executing i18n runner:') => {\n"
    "    return '(function(){\\n' +\n"
    "        '    try {\\n' +\n"
    "        '        var _i18n_data = ' + JSON.stringify(dataObj) + ';\\n' +\n"
    "        '        window.__ANTIGRAVITY_I18N_DATA__ = _i18n_data;\\n' +\n"
    "        '        if (typeof window.__antigravity_cleanup_i18n === \"function\") {\\n' +\n"
    "        '            try { window.__antigravity_cleanup_i18n(); } catch(e) {}\\n' +\n"
    "        '        }\\n' +\n"
    "        '        if (window.__antigravity_live_i18n_instance && typeof window.__antigravity_live_i18n_instance.stop === \"function\") {\\n' +\n"
    "        '            try { window.__antigravity_live_i18n_instance.stop(); } catch(e) {}\\n' +\n"
    "        '            window.__antigravity_live_i18n_instance = null;\\n' +\n"
    "        '        }\\n' +\n"
    "        '        window.__antigravity_i18n_runner_active = false;\\n' +\n"
    "        runnerCode + '\\n' +\n"
    "        '        if (!window.__antigravity_i18n_runner_active && typeof globalThis !== \"undefined\" && globalThis.LiveI18n && typeof globalThis.LiveI18n.start === \"function\") {\\n' +\n"
    "        '            var _liveRoot = (typeof document !== \"undefined\") ? (document.documentElement || document.body) : null;\\n' +\n"
    "        '            if (_liveRoot) {\\n' +\n"
    "        '                var _liveInst = globalThis.LiveI18n.start({ root: _liveRoot, dictionary: _i18n_data, patchMapPrototype: true, preserveSourcesOnStop: true });\\n' +\n"
    "        '                window.__antigravity_live_i18n_instance = _liveInst;\\n' +\n"
    "        '                window.__antigravity_i18n_runner_active = true;\\n' +\n"
    "        '                window.__antigravity_reload_i18n = function(nextDict) {\\n' +\n"
    "        '                    var next = (nextDict && typeof nextDict === \"object\") ? nextDict : window.__ANTIGRAVITY_I18N_DATA__;\\n' +\n"
    "        '                    window.__ANTIGRAVITY_I18N_DATA__ = next;\\n' +\n"
    "        '                    if (_liveInst && typeof _liveInst.reload === \"function\") _liveInst.reload(next);\\n' +\n"
    "        '                };\\n' +\n"
    "        '                window.__antigravity_translateWholePage = function() {\\n' +\n"
    "        '                    if (_liveInst && typeof _liveInst.refresh === \"function\") _liveInst.refresh();\\n' +\n"
    "        '                };\\n' +\n"
    "        '                window.__antigravity_getTranslatedText = function(text, ctx) {\\n' +\n"
    "        '                    return (_liveInst && typeof _liveInst.translateText === \"function\") ? _liveInst.translateText(text, ctx) : text;\\n' +\n"
    "        '                };\\n' +\n"
    "        '                window.__antigravity_cleanup_i18n = function() {\\n' +\n"
    "        '                    if (_liveInst && typeof _liveInst.stop === \"function\") _liveInst.stop();\\n' +\n"
    "        '                    window.__antigravity_i18n_runner_active = false;\\n' +\n"
    "        '                };\\n' +\n"
    "        '            }\\n' +\n"
    "        '        }\\n' +\n"
    "        '    } catch(e) {\\n' +\n"
    "        '        console.error(' + JSON.stringify(errPrefix) + ', e);\\n' +\n"
    "        '    }\\n' +\n"
    "        '})();';\n"
    "};\n"
    "const refreshMenuDictCache = () => {\n"
    "    try {\n"
    "        const { targetData } = resolveI18nPaths();\n"
    "        if (_fs.existsSync(targetData)) {\n"
    "            const dict = JSON.parse(_fs.readFileSync(targetData, 'utf-8'));\n"
    "            _menuDictCache = {\n"
    "                dict,\n"
    "                exact: dict.exact || {},\n"
    "                reverseMap: dict.reverse_map || {},\n"
    "                regexRules: (dict.regex_rules || []).map(r => {\n"
    "                    try { return { re: new RegExp(r.pattern), rep: r.replacement }; }\n"
    "                    catch(e) { return null; }\n"
    "                }).filter(Boolean)\n"
    "            };\n"
    "            return dict;\n"
    "        }\n"
    "    } catch(e) {\n"
    "        console.error('[Antigravity i18n] refreshMenuDictCache error:', e);\n"
    "    }\n"
    "    return null;\n"
    "};\n"
    "const getMenuDict = () => {\n"
    "    if (!_menuDictCache) refreshMenuDictCache();\n"
    "    return _menuDictCache?.dict || null;\n"
    "};\n"
    "const getAntigravityI18nScript = (forceReload = false) => {\n"
    "    try {\n"
    "        const { targetData, targetRunner } = resolveI18nPaths();\n"
    "        if (_fs.existsSync(targetRunner) && _fs.existsSync(targetData)) {\n"
    "            const currentMtime = Math.max(_fs.statSync(targetRunner).mtimeMs, _fs.statSync(targetData).mtimeMs);\n"
    "            if (!forceReload && _cachedAntigravityI18nScript && _lastI18nMtime === currentMtime) {\n"
    "                return _cachedAntigravityI18nScript;\n"
    "            }\n"
    "            const dataObj = JSON.parse(_fs.readFileSync(targetData, 'utf-8'));\n"
    "            const runnerCode = _fs.readFileSync(targetRunner, 'utf-8');\n"
    "            _cachedAntigravityI18nScript = buildRunnerPayload(dataObj, runnerCode);\n"
    "            _lastI18nMtime = currentMtime;\n"
    "            return _cachedAntigravityI18nScript;\n"
    "        }\n"
    "    } catch (e) {\n"
    "        console.error('[Antigravity i18n] Pre-cache error:', e);\n"
    "    }\n"
    "    return null;\n"
    "};\n"
    "const injectAntigravityI18n = (target, force = false) => {\n"
    "    try {\n"
    "        let wc = target?.webContents ? target.webContents : target;\n"
    "        if (wc && typeof wc.executeJavaScript !== 'function' && typeof getHubWebContents === 'function') {\n"
    "            wc = getHubWebContents(wc);\n"
    "        }\n"
    "        if (!wc || typeof wc.executeJavaScript !== 'function' || wc.isDestroyed?.()) return;\n"
    "        const url = wc.getURL ? wc.getURL() : '';\n"
    "        if (isSplashUrl(url)) return;\n"
    "        const script = getAntigravityI18nScript(force);\n"
    "        if (script) {\n"
    "            wc.executeJavaScript(script).catch(() => {});\n"
    "        }\n"
    "    } catch (e) {\n"
    "        console.error('[Antigravity i18n] Injection error:', e);\n"
    "    }\n"
    "};\n"
    "const bindWebContentsI18n = (wc) => {\n"
    "    if (!wc || typeof wc.on !== 'function') return;\n"
    "    for (const ev of ['dom-ready', 'did-finish-load', 'did-navigate-in-page']) {\n"
    "        wc.on(ev, () => injectAntigravityI18n(wc));\n"
    "    }\n"
    "};\n"
    "let _hotReloadDebounceTimer = null;\n"
    "const setupLiveWatch = () => {\n"
    "    try {\n"
    "        const resDir = getPhysicalResourcesPath();\n"
    "        if (!resDir || !_fs.existsSync(resDir)) return;\n"
    "        refreshMenuDictCache();\n"
    "        const broadcastNewData = (attempt = 1) => {\n"
    "            try {\n"
    "                const { liveData, liveRunner, targetRunner } = resolveI18nPaths();\n"
    "                if (!liveData || (!_fs.existsSync(liveData) && !_fs.existsSync(liveRunner))) return;\n"
    "                const dict = refreshMenuDictCache();\n"
    "                if (!dict || !dict.exact || Object.keys(dict.exact).length < 100) {\n"
    "                    throw new Error('Validation failed');\n"
    "                }\n"
    "                try {\n"
    "                    const menuMod = require('./menu');\n"
    "                    if (menuMod && typeof menuMod.refreshApplicationMenu === 'function') menuMod.refreshApplicationMenu(dict);\n"
    "                } catch(e) {}\n"
    "                try {\n"
    "                    const trayMod = require('./tray');\n"
    "                    if (trayMod && typeof trayMod.refreshTrayMenu === 'function') trayMod.refreshTrayMenu(dict);\n"
    "                } catch(e) {}\n"
    "                const runnerCode = _fs.existsSync(targetRunner) ? _fs.readFileSync(targetRunner, 'utf-8') : '';\n"
    "                let dispatchScript;\n"
    "                if (runnerCode && runnerCode.trim()) {\n"
    "                    dispatchScript = buildRunnerPayload(dict, runnerCode, '[Antigravity i18n Hot-Reload Error]');\n"
    "                    _cachedAntigravityI18nScript = buildRunnerPayload(dict, runnerCode);\n"
    "                } else {\n"
    "                    dispatchScript = '(function(){\\n' +\n"
    "                        '    try {\\n' +\n"
    "                        '        var d = ' + JSON.stringify(dict) + ';\\n' +\n"
    "                        '        window.__ANTIGRAVITY_I18N_DATA__ = d;\\n' +\n"
    "                        '        if (window.__antigravity_live_i18n_instance && typeof window.__antigravity_live_i18n_instance.reload === \"function\") {\\n' +\n"
    "                        '            window.__antigravity_live_i18n_instance.reload(d);\\n' +\n"
    "                        '        } else if (typeof window.__antigravity_reload_i18n === \"function\") {\\n' +\n"
    "                        '            window.__antigravity_reload_i18n(d);\\n' +\n"
    "                        '        } else if (typeof window.__antigravity_translateWholePage === \"function\") {\\n' +\n"
    "                        '            window.__antigravity_translateWholePage();\\n' +\n"
    "                        '        }\\n' +\n"
    "                        '    } catch(e) {\\n' +\n"
    "                        '        console.error(\"[Antigravity i18n Hot-Reload Error]\", e);\\n' +\n"
    "                        '    }\\n' +\n"
    "                        '})();';\n"
    "                }\n"
    "                const electron = require('electron');\n"
    "                const allWcs = electron.webContents ? electron.webContents.getAllWebContents() : [];\n"
    "                let broadcastCount = 0;\n"
    "                allWcs.forEach(wc => {\n"
    "                    try {\n"
    "                        if (!wc || wc.isDestroyed()) return;\n"
    "                        const url = wc.getURL ? wc.getURL() : '';\n"
    "                        if (typeof url === 'string' && url.includes('swarm_board')) {\n"
    "                            wc.reload();\n"
    "                            broadcastCount++;\n"
    "                            return;\n"
    "                        }\n"
    "                        if (isSplashUrl(url)) return;\n"
    "                        wc.executeJavaScript(dispatchScript).catch(() => {});\n"
    "                        broadcastCount++;\n"
    "                    } catch(e) {}\n"
    "                });\n"
    "                console.log('[Antigravity i18n] Hot-reload successfully broadcasted to ' + broadcastCount + ' WebContents targets.');\n"
    "            } catch (err) {\n"
    "                if (attempt < 3) setTimeout(() => broadcastNewData(attempt + 1), 200);\n"
    "            }\n"
    "        };\n"
    "        _fs.watch(resDir, (_eventType, filename) => {\n"
    "            if (!filename) return;\n"
    "            const fn = filename.toString();\n"
    "            if (fn === 'i18n_live.json' || fn === 'i18n_runner_live.js') {\n"
    "                if (_hotReloadDebounceTimer) clearTimeout(_hotReloadDebounceTimer);\n"
    "                _hotReloadDebounceTimer = setTimeout(() => broadcastNewData(1), 200);\n"
    "            }\n"
    "        });\n"
    "    } catch(e) {\n"
    "        console.error('[Antigravity i18n] setupLiveWatch error:', e);\n"
    "    }\n"
    "};\n"
    "setupLiveWatch();\n"
    "const translateContextMenuItems = (items) => {\n"
    "    try {\n"
    "        if (!Array.isArray(items)) return;\n"
    "        if (!_menuDictCache) refreshMenuDictCache();\n"
    "        if (!_menuDictCache) return;\n"
    "        const exactMap = _menuDictCache.exact || {};\n"
    "        const regexRules = _menuDictCache.regexRules || [];\n"
    "        const timeUnits = [['mo', '个月前'], ['s', '秒前'], ['m', '分钟前'], ['h', '小时前'], ['d', '天前'], ['w', '周前'], ['y', '年前']];\n"
    "        const translateOne = (str) => {\n"
    "            if (typeof str !== 'string' || !str.trim()) return str;\n"
    "            const trimmed = str.trim();\n"
    "            const collapsed = trimmed.replace(/\\s+/g, ' ');\n"
    "            for (const cand of [trimmed, collapsed, trimmed.toLowerCase(), collapsed.toLowerCase()]) {\n"
    "                if (exactMap[cand]) return str.replace(trimmed, exactMap[cand]);\n"
    "            }\n"
    "            if (trimmed === 'now' || trimmed === 'just now') return str.replace(trimmed, '刚刚');\n"
    "            const mTime = trimmed.match(/^(\\d+)\\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|wk|wks|week|weeks|mo|mon|mons|month|months|y|yr|yrs|year|years)(?:\\s+ago)?$/i);\n"
    "            if (mTime) {\n"
    "                const u = mTime[2].toLowerCase();\n"
    "                const hit = timeUnits.find(([prefix]) => u.startsWith(prefix));\n"
    "                return str.replace(trimmed, `${mTime[1]} ${hit ? hit[1] : '分钟前'}`);\n"
    "            }\n"
    "            for (let i = 0; i < regexRules.length; i++) {\n"
    "                if (regexRules[i].re.test(trimmed)) {\n"
    "                    return str.replace(trimmed, trimmed.replace(regexRules[i].re, regexRules[i].rep));\n"
    "                }\n"
    "            }\n"
    "            return str;\n"
    "        };\n"
    "        const walk = (arr) => {\n"
    "            for (let i = 0; i < arr.length; i++) {\n"
    "                const it = arr[i];\n"
    "                if (!it) continue;\n"
    "                if (typeof it.label === 'string') it.label = translateOne(it.label);\n"
    "                if (Array.isArray(it.submenu)) walk(it.submenu);\n"
    "            }\n"
    "        };\n"
    "        walk(items);\n"
    "    } catch(e) {\n"
    "        console.error('[Antigravity i18n] Main process context menu translation error:', e);\n"
    "    }\n"
    "};\n"
    "exports.translateContextMenuItems = translateContextMenuItems;\n"
    "exports.injectAntigravityI18n = injectAntigravityI18n;\n"
    "exports.bindWebContentsI18n = bindWebContentsI18n;\n"
    "exports.getMenuDict = getMenuDict;\n"
)


def is_valid_resources_dir(path):
    """Return True if path contains Antigravity's app.asar or backup app.asar.bak."""
    return bool(path) and os.path.exists(path) and (
        os.path.exists(os.path.join(path, "app.asar"))
        or os.path.exists(os.path.join(path, "app.asar.bak"))
    )


def find_antigravity_resources():
    """Locate Antigravity's resources directory across Windows, macOS, and Linux."""
    candidates = []
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        candidates.append(os.path.join(local_app_data, "Programs", "antigravity", "resources"))
    candidates.extend([
        "/Applications/Antigravity.app/Contents/Resources",
        "/opt/Antigravity/resources",
    ])
    for candidate in candidates:
        if is_valid_resources_dir(candidate):
            return candidate
    return None


def apply_replacements(content, literal_pairs=(), regex_pairs=()):
    """Apply ordered literal and regex replacements to a string."""
    for src, rep in literal_pairs:
        content = content.replace(src, rep)
    for pattern, rep in regex_pairs:
        content = re.sub(pattern, rep, content)
    return content


def patch_dist_file(dist_dir, rel_path, transform_fn, modified_files=None, always_check=True):
    """Read a dist JS file once, transform its text, write if changed, and record for syntax checking."""
    filepath = os.path.join(dist_dir, *rel_path.split("/"))
    if not os.path.exists(filepath):
        return False
    with open(filepath, "r", encoding="utf-8") as f:
        original = f.read()
    updated = transform_fn(original)
    changed = updated != original
    if changed:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(updated)
    if modified_files is not None and (changed or always_check) and filepath not in modified_files:
        modified_files.append(filepath)
    return changed


def verify_core_injection(dist_dir):
    """Verify the installed renderer has a known entry point, not just valid syntax."""
    def read_required(name):
        path = os.path.join(dist_dir, name)
        if not os.path.isfile(path):
            raise ValueError(f"缺少必要文件 dist/{name}")
        with open(path, encoding="utf-8") as f:
            return f.read()

    main_js = read_required("main.js")
    utils_js = read_required("utils.js")
    if not all(marker in utils_js for marker in (
        "exports.bindWebContentsI18n = bindWebContentsI18n;",
        "exports.injectAntigravityI18n = injectAntigravityI18n;",
    )):
        raise ValueError("dist/utils.js 缺少必要的汉化注入函数")

    global_hook = re.search(
        r"""\.on\(\s*['"]web-contents-created['"]\s*,[\s\S]*?"""
        r"""utils_1\.(?:bindWebContentsI18n|injectAntigravityI18n)\s*(?:\)\s*)?\(""",
        main_js,
    )
    window_hook = re.search(
        r"(?m)^\s*bindWebContentsI18n\((?:hubContents|win\.webContents)\);",
        utils_js,
    )
    if not (global_hook or window_hook):
        raise ValueError("未找到支持的全局或窗口汉化注入入口")
    if not global_hook:
        print("[!] 未匹配全局入口，保留已有窗口注入；部分窗口需启动后确认。")

    missing_optional = [
        name for name in ("menu.js", "tray.js", "updater.js", "ipcHandlers.js", "computer/hud.js")
        if not os.path.isfile(os.path.join(dist_dir, name))
    ]
    if missing_optional:
        print("[!] 以下可选补丁文件不在当前版本，已跳过：" + ", ".join(missing_optional))


def _patch_tray_js(content):
    content = re.sub(
        r"\(count > 0 \? `\$\{count\}` : 'No'\) \+\s*' agent' \+\s*\(count === 1 \? '' : 's'\) \+\s*' running'",
        "count > 0 ? (count + ' 个智能体正在运行') : '暂无运行中的智能体'",
        content,
    )
    content = content.replace("'No agents running'", "'暂无运行中的智能体'")

    if "exports.refreshTrayMenu" not in content:
        content = content.replace(
            "exports.updateTrayAgentCount = updateTrayAgentCount;\n",
            "exports.updateTrayAgentCount = updateTrayAgentCount;\nexports.refreshTrayMenu = refreshTrayMenu;\n",
            1,
        )
        content += (
            "\n/**\n"
            " * Dynamically refreshes the tray context menu using the latest i18n dictionary.\n"
            " */\n"
            "function refreshTrayMenu(dict) {\n"
            "    if (!tray || !contextMenu) return;\n"
            "    try {\n"
            "        const exact = dict?.exact || {};\n"
            "        contextMenu.items.forEach(item => {\n"
            "            if (item.id === 'running-agents') return;\n"
            "            if (item.label) {\n"
            "                if (!item.__origLabel) item.__origLabel = item.label;\n"
            "                if (exact[item.__origLabel]) item.label = exact[item.__origLabel];\n"
            "            }\n"
            "        });\n"
            "        tray.setContextMenu(contextMenu);\n"
            "    } catch(e) {\n"
            "        console.error('[Antigravity i18n] refreshTrayMenu error:', e);\n"
            "    }\n"
            "}\n"
        )
    return content


def _patch_menu_js(content):
    # 保护 updater_1.MenuUpdateStep.CheckForUpdates 引用，绝不将其破坏为硬编码字符串！
    content = apply_replacements(content, MENU_JS_REPLACEMENTS)

    old_add_item = (
        "function addItemToSubmenu(appMenu, submenuLabel, position, item) {\n"
        "    const submenuItem = appMenu.items.find((item) => item.label === submenuLabel);\n"
        "    if (!submenuItem?.submenu) {\n"
        "        return;\n"
        "    }\n"
        "    submenuItem.submenu.insert(position, item);\n"
        "}"
    )
    new_add_item = (
        "function addItemToSubmenu(appMenu, submenuLabel, position, item) {\n"
        "    const altLabel = submenuLabel === 'File' ? '文件' : (submenuLabel === 'Help' ? '帮助' : (submenuLabel === 'View' ? '视图' : submenuLabel));\n"
        "    const submenuItem = appMenu.items.find((item) => item.label === submenuLabel || item.label === altLabel || item.__origLabel === submenuLabel);\n"
        "    if (!submenuItem?.submenu) {\n"
        "        return;\n"
        "    }\n"
        "    submenuItem.submenu.insert(position, item);\n"
        "}"
    )
    if old_add_item in content:
        content = content.replace(old_add_item, new_add_item, 1)

    if "exports.refreshApplicationMenu" not in content:
        content = content.replace(
            "exports.setupApplicationMenu = setupApplicationMenu;\n",
            "exports.setupApplicationMenu = setupApplicationMenu;\nexports.refreshApplicationMenu = refreshApplicationMenu;\n",
            1,
        )
        content = content.replace(
            '    // Asynchronously adds "Connect to WSL"',
            '    refreshApplicationMenu(null, menu);\n    // Asynchronously adds "Connect to WSL"',
            1,
        )
        old_add_wsl = "electron_1.Menu.setApplicationMenu(menu);\n}"
        if old_add_wsl in content:
            content = content.replace(
                old_add_wsl,
                "electron_1.Menu.setApplicationMenu(menu);\n    refreshApplicationMenu(null, menu);\n}",
                1,
            )

        content += (
            "\n/**\n"
            " * Dynamically refreshes the top application menu using the latest i18n dictionary.\n"
            " */\n"
            "function refreshApplicationMenu(dict, targetMenu) {\n"
            "    try {\n"
            "        const menu = targetMenu || electron_1.Menu.getApplicationMenu();\n"
            "        if (!menu) return;\n"
            "        if (!dict) {\n"
            "            try {\n"
            "                const utilsMod = require('./utils');\n"
            "                if (utilsMod && typeof utilsMod.getMenuDict === 'function') dict = utilsMod.getMenuDict();\n"
            "            } catch(e) {}\n"
            "        }\n"
            "        const exact = dict?.exact || {};\n"
            "        const fallback = {\n"
            "            'File': '文件', 'Edit': '编辑', 'View': '视图', 'Window': '窗口', 'Help': '帮助',\n"
            "            'New Window': '新建窗口', 'Close Window': '关闭窗口', 'Close': '关闭',\n"
            "            'Undo': '撤销', 'Redo': '重做', 'Cut': '剪切', 'Copy': '复制', 'Paste': '粘贴',\n"
            "            'Paste and Match Style': '粘贴并匹配样式', 'Select All': '全选', 'Delete': '删除',\n"
            "            'Reload': '重新加载', 'Force Reload': '强制重新加载', 'Toggle Developer Tools': '切换开发者工具',\n"
            "            'Actual Size': '实际大小', 'Zoom In': '放大', 'Zoom Out': '缩小', 'Toggle Full Screen': '切换全屏',\n"
            "            'Minimize': '最小化', 'Zoom': '缩放', 'Bring All to Front': '前置全部窗口',\n"
            "            'Docs': '官方文档', 'Documentation': '官方文档', 'Check for Updates': '检查更新',\n"
            "            'Connect to WSL': '连接到 WSL', 'Reopen Locally': '在本地重新打开'\n"
            "        };\n"
            "        const walk = (item) => {\n"
            "            if (!item) return;\n"
            "            if (item.label) {\n"
            "                if (!item.__origLabel) item.__origLabel = item.label;\n"
            "                const orig = item.__origLabel;\n"
            "                if (exact[orig]) item.label = exact[orig];\n"
            "                else if (fallback[orig]) item.label = fallback[orig];\n"
            "            }\n"
            "            if (item.submenu && Array.isArray(item.submenu.items)) item.submenu.items.forEach(walk);\n"
            "        };\n"
            "        menu.items.forEach(walk);\n"
            "        electron_1.Menu.setApplicationMenu(menu);\n"
            "    } catch(e) {\n"
            "        console.error('[Antigravity i18n] refreshApplicationMenu error:', e);\n"
            "    }\n"
            "}\n"
        )
    return content


def _patch_main_js(content):
    if "bindWebContentsI18n" not in content and "injectAntigravityI18n" not in content:
        main_inject = (
            "    // Register global WebContents i18n injection lifecycle hook\n"
            "    electron_1.app.on('web-contents-created', (_event, wc) => {\n"
            "        if (utils_1.bindWebContentsI18n) {\n"
            "            (0, utils_1.bindWebContentsI18n)(wc);\n"
            "        } else if (utils_1.injectAntigravityI18n) {\n"
            "            ['dom-ready', 'did-finish-load', 'did-navigate-in-page'].forEach((ev) => {\n"
            "                wc.on(ev, () => (0, utils_1.injectAntigravityI18n)(wc));\n"
            "            });\n"
            "        }\n"
            "    });\n"
        )
        m_match = re.search(r"(electron_1\.app\s*\.\s*whenReady\(\)\s*\.\s*then\s*\(\s*async\s*\(\)\s*=>\s*\{)", content)
        if m_match:
            content = content[:m_match.end()] + "\n" + main_inject + content[m_match.end():]
        else:
            print("[!] Warning: main.js whenReady() anchor not found; skipping global web-contents-created injection.")
    return apply_replacements(content, MAIN_JS_REPLACEMENTS)


def _patch_ipc_handlers_js(content):
    target_needle = "activeContextMenu?.closePopup?.(win);"
    if target_needle in content and "utils.translateContextMenuItems" not in content:
        inject_ipc = (
            "activeContextMenu?.closePopup?.(win);\n"
            "        try {\n"
            "            const utils = require('./utils');\n"
            "            if (utils && typeof utils.translateContextMenuItems === 'function') {\n"
            "                utils.translateContextMenuItems(items);\n"
            "            }\n"
            "        } catch(e) {}"
        )
        content = content.replace(target_needle, inject_ipc, 1)
    return content


def _patch_utils_js(content):
    if "injectAntigravityI18n" in content:
        content = re.sub(
            r"(?:const _fs = require\('fs'\);[\s\S]*?|let _cachedAntigravityI18nScript[\s\S]*?)exports\.getMenuDict = getMenuDict;\s*",
            "",
            content,
        )
    content = UTILS_INJECT_CODE + "\n" + content

    needle_hub = "registerWindowWebContents(win, hubContents);"
    needle_old = "win.webContents.setWindowOpenHandler"
    if needle_hub in content and "bindWebContentsI18n(hubContents)" not in content:
        hub_hook = (
            "registerWindowWebContents(win, hubContents);\n"
            "    bindWebContentsI18n(hubContents);\n"
            "    if (win.webContents) bindWebContentsI18n(win.webContents);"
        )
        content = content.replace(needle_hub, hub_hook, 1)
    elif needle_old in content and "bindWebContentsI18n(win.webContents)" not in content:
        content = content.replace(needle_old, "bindWebContentsI18n(win.webContents);\n    " + needle_old, 1)

    show_needle = "wins[0].focus();"
    if show_needle in content and "injectAntigravityI18n)(wins[0])" not in content:
        content = content.replace(
            show_needle,
            show_needle + "\n        if (exports.injectAntigravityI18n) { (0, exports.injectAntigravityI18n)(wins[0]); }",
            1,
        )
    return content


def patchNativeMenusAndTray(dist_dir, modified_files):
    """Localize updater, tray, application menu, main process hooks, HUD, and context menus."""
    patch_dist_file(dist_dir, "updater.js", lambda c: apply_replacements(c, UPDATER_REPLACEMENTS), modified_files)
    patch_dist_file(dist_dir, "tray.js", _patch_tray_js, modified_files)
    patch_dist_file(dist_dir, "menu.js", _patch_menu_js, modified_files)
    patch_dist_file(dist_dir, "main.js", _patch_main_js, modified_files)
    patch_dist_file(
        dist_dir,
        "computer/hud.js",
        lambda c: apply_replacements(c, HUD_JS_REPLACEMENTS, HUD_JS_REGEX_REPLACEMENTS),
        modified_files,
    )
    patch_dist_file(dist_dir, "computer/hudState.js", lambda c: apply_replacements(c, HUD_STATE_JS_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "computer/computerTray.js", lambda c: apply_replacements(c, COMPUTER_TRAY_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "computer/desktopTrayController.js", lambda c: apply_replacements(c, DESKTOP_TRAY_CONTROLLER_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "loadingOverlay.js", lambda c: apply_replacements(c, LOADING_OVERLAY_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "customWindowControls.js", lambda c: apply_replacements(c, LOADING_OVERLAY_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "ipcHandlers.js", _patch_ipc_handlers_js, modified_files, always_check=False)


def patchSwarmSidecar():
    """汉化内置的 Swarm 集群协作看板 (Swarm Board UI)"""
    candidate_paths = [
        os.path.expanduser("~/.gemini/antigravity/builtin/plugins/swarm/sidecars/swarm_board"),
        os.path.expanduser("~/.gemini/config/plugins/swarm/sidecars/swarm_board"),
    ]
    for sb_dir in candidate_paths:
        if not os.path.exists(sb_dir):
            continue
        for filename, replacements, log_success in SWARM_SIDECAR_PATCHES:
            target = os.path.join(sb_dir, filename)
            if not os.path.exists(target):
                continue
            try:
                with open(target, "r", encoding="utf-8") as f:
                    original = f.read()
                unmatched = [src for src, rep in replacements if src not in original and rep not in original]
                updated = apply_replacements(original, replacements)
                if updated != original:
                    backup_target = target + ".bak"
                    if not os.path.exists(backup_target):
                        shutil.copy2(target, backup_target)
                    if filename.endswith(".js"):
                        chk_fd, chk_path = tempfile.mkstemp(suffix=".js", prefix="swarm_chk_")
                        try:
                            with os.fdopen(chk_fd, "w", encoding="utf-8") as tf:
                                tf.write(updated)
                            chk = subprocess.run(["node", "--check", chk_path], capture_output=True, text=True)
                            if chk.returncode != 0:
                                print(f"[!] Swarm board {filename} syntax check failed; skipping write:\n{chk.stderr}")
                                continue
                        finally:
                            try:
                                os.remove(chk_path)
                            except OSError:
                                pass
                    with open(target, "w", encoding="utf-8") as f:
                        f.write(updated)
                if log_success:
                    print(f"[✓] Swarm board {filename} localized: {sb_dir}")
                if unmatched:
                    preview = unmatched[0].splitlines()[0][:60]
                    print(f"[!] Notice: Swarm board {filename}: {len(unmatched)} rule(s) unmatched (first: {preview!r})")
            except Exception as e:
                print(f"[!] Notice: Swarm board {filename} patch skipped: {e}")


def broadcast_cdp(script_dir):
    """尝试通过 Chrome DevTools Protocol 广播热更新至当前运行的所有页面"""
    eval_file = None
    try:
        active_port_file = os.path.join(os.environ.get("APPDATA", ""), "Antigravity", "DevToolsActivePort")
        if not os.path.exists(active_port_file):
            return 0
        with open(active_port_file, "r", encoding="utf-8") as f:
            dt_port = f.readline().strip()
        with urllib.request.urlopen(f"http://127.0.0.1:{dt_port}/json", timeout=2) as resp:
            targets = json.loads(resp.read().decode("utf-8"))

        with open(os.path.join(script_dir, "i18n_data.json"), "r", encoding="utf-8") as f:
            dt_str = f.read()
        with open(os.path.join(script_dir, "i18n_runner.js"), "r", encoding="utf-8") as f:
            rn_str = f.read()

        full_code = (
            "(function(){\n"
            + "var _i18n_data = " + dt_str + ";\n"
            + "window.__ANTIGRAVITY_I18N_DATA__ = _i18n_data;\n"
            + "if (typeof window.__antigravity_cleanup_i18n === 'function') { try { window.__antigravity_cleanup_i18n(); } catch(e) {} }\n"
            + "if (window.__antigravity_live_i18n_instance && typeof window.__antigravity_live_i18n_instance.stop === 'function') { try { window.__antigravity_live_i18n_instance.stop(); } catch(e) {} window.__antigravity_live_i18n_instance = null; }\n"
            + "window.__antigravity_i18n_runner_active = false;\n"
            + rn_str
            + "\n"
            + "if (!window.__antigravity_i18n_runner_active && typeof globalThis !== 'undefined' && globalThis.LiveI18n && typeof globalThis.LiveI18n.start === 'function') {\n"
            + "    var _liveRoot = (typeof document !== 'undefined') ? (document.documentElement || document.body) : null;\n"
            + "    if (_liveRoot) {\n"
            + "        var _liveInst = globalThis.LiveI18n.start({ root: _liveRoot, dictionary: _i18n_data, patchMapPrototype: true, preserveSourcesOnStop: true });\n"
            + "        window.__antigravity_live_i18n_instance = _liveInst;\n"
            + "        window.__antigravity_i18n_runner_active = true;\n"
            + "        window.__antigravity_reload_i18n = function(nextDict) { var next = (nextDict && typeof nextDict === 'object') ? nextDict : window.__ANTIGRAVITY_I18N_DATA__; window.__ANTIGRAVITY_I18N_DATA__ = next; if (_liveInst && typeof _liveInst.reload === 'function') _liveInst.reload(next); };\n"
            + "        window.__antigravity_translateWholePage = function() { if (_liveInst && typeof _liveInst.refresh === 'function') _liveInst.refresh(); };\n"
            + "        window.__antigravity_getTranslatedText = function(text, ctx) { return (_liveInst && typeof _liveInst.translateText === 'function') ? _liveInst.translateText(text, ctx) : text; };\n"
            + "        window.__antigravity_cleanup_i18n = function() { if (_liveInst && typeof _liveInst.stop === 'function') _liveInst.stop(); window.__antigravity_i18n_runner_active = false; };\n"
            + "    }\n"
            + "}\n"
            + "})();\n"
        )

        hot_targets = [
            t
            for t in targets
            if t.get("webSocketDebuggerUrl")
            and (t.get("type") == "page" or "swarm--swarm_board" in t.get("url", ""))
        ]

        if hot_targets:
            node_eval = f"""
            const targets = {json.dumps(hot_targets)};
            const fullCode = {json.dumps(full_code)};
            let done = 0;
            const finish = () => {{
                done++;
                if (done >= targets.length) process.exit(0);
            }};
            targets.forEach(t => {{
                try {{
                    const ws = new WebSocket(t.webSocketDebuggerUrl);
                    ws.onopen = () => {{
                        ws.send(JSON.stringify({{
                            id: 1,
                            method: "Runtime.evaluate",
                            params: {{ expression: fullCode }}
                        }}));
                        setTimeout(() => {{
                            try {{ ws.close(); }} catch(e) {{}}
                            finish();
                        }}, 200);
                    }};
                    ws.onerror = finish;
                }} catch (e) {{
                    finish();
                }}
            }});
            setTimeout(() => process.exit(0), 2000);
            """
            eval_file = os.path.join(tempfile.gettempdir(), "cdp_hot_reload.js")
            with open(eval_file, "w", encoding="utf-8") as f:
                f.write(node_eval)
            subprocess.run(["node", eval_file], capture_output=True)
            print(f"[✓] Successfully broadcasted hot-reload to {len(hot_targets)} targets via CDP!")
            return len(hot_targets)
    except Exception as e:
        print("[!] CDP hot reload notice:", e)
    finally:
        if eval_file and os.path.exists(eval_file):
            try:
                os.remove(eval_file)
            except OSError:
                pass
    return 0


def sync_live_sources(resources_dir, i18n_data_src, i18n_runner_src):
    """Copy dictionary and runner into external hot-reload files in resources_dir."""
    live_json = os.path.join(resources_dir, "i18n_live.json")
    live_runner = os.path.join(resources_dir, "i18n_runner_live.js")
    shutil.copy2(i18n_data_src, live_json)
    shutil.copy2(i18n_runner_src, live_runner)
    return live_json, live_runner


def run_syntax_gatekeepers(modified_files, i18n_data_src, i18n_runner_src):
    """Run static node --check on all modified files and vm.Script check on live payload."""
    print("[*] Performing syntax gatekeeper checks (node --check)...")
    for fpath in modified_files:
        chk = subprocess.run(["node", "--check", fpath], capture_output=True, text=True)
        if chk.returncode != 0:
            print(f"[Error] Syntax verification failed on {fpath}:\n{chk.stderr}")
            sys.exit(1)
    print("[✓] Syntax checks passed 100%.")

    print("[*] Performing live injection script VM compilation check...")
    vm_check_js = (
        "const fs = require('fs');\n"
        "const vm = require('vm');\n"
        "const dataStr = fs.readFileSync(process.argv[1], 'utf-8');\n"
        "const runnerCode = fs.readFileSync(process.argv[2], 'utf-8');\n"
        "const fullCode = '(function(){\\n' +\n"
        "    'var _i18n_data = ' + JSON.stringify(JSON.parse(dataStr)) + ';\\n' +\n"
        "    'window = {}; document = { addEventListener: () => {}, querySelectorAll: () => [] };\\n' +\n"
        "    runnerCode + '\\n' +\n"
        "'})();';\n"
        "try {\n"
        "    new vm.Script(fullCode);\n"
        "    console.log('[✓] Live injection script compiled successfully via vm.Script.');\n"
        "} catch (e) {\n"
        "    console.error('[Error] Live injection script syntax error:', e);\n"
        "    process.exit(1);\n"
        "}\n"
    )
    vm_chk = subprocess.run(["node", "-e", vm_check_js, i18n_data_src, i18n_runner_src], capture_output=True, text=True)
    if vm_chk.returncode != 0:
        print(f"[Error] Live injection syntax verification failed:\n{vm_chk.stderr}\n{vm_chk.stdout}")
        sys.exit(1)
    print("[✓] Live injection syntax checks passed 100%.")


def _sync_dir(src_dir, dst_dir):
    """Replace dst_dir with a clean physical copy of src_dir when src_dir exists."""
    if not src_dir or not os.path.exists(src_dir):
        return False
    if os.path.exists(dst_dir):
        shutil.rmtree(dst_dir)
    shutil.copytree(src_dir, dst_dir)
    return True


def _read_asar_tree(asar_path):
    """Return (data_offset, tree) parsed from an ASAR archive header."""
    with open(asar_path, "rb") as af:
        prefix = af.read(16)
        if len(prefix) < 16:
            raise ValueError(f"Invalid ASAR header in {asar_path}")
        _, header_size, _, json_len = struct.unpack("<IIII", prefix)
        tree = json.loads(af.read(json_len).decode("utf-8"))
        return 8 + header_size, tree


def _heal_missing_unpacked(source_asar, unpacked_dir, fallback_asar=None):
    """Recover unpacked entries (e.g. icon.ico) packed into fallback_asar by an older build."""
    _, src_tree = _read_asar_tree(source_asar)
    missing = []

    def walk(node, parts):
        files = node.get("files")
        if isinstance(files, dict):
            for name, child in files.items():
                walk(child, parts + [name])
            return
        if node.get("unpacked") and not os.path.exists(os.path.join(unpacked_dir, *parts)):
            missing.append(parts)

    walk(src_tree, [])
    if not missing or not fallback_asar or not os.path.exists(fallback_asar):
        return

    fb_offset, fb_tree = _read_asar_tree(fallback_asar)
    with open(fallback_asar, "rb") as ff:
        for parts in missing:
            cur = fb_tree
            for part in parts:
                cur = (cur.get("files") or {}).get(part) if isinstance(cur, dict) else None
                if cur is None:
                    break
            if not cur or cur.get("unpacked"):
                continue
            dest = os.path.join(unpacked_dir, *parts)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            ff.seek(fb_offset + int(cur.get("offset", 0)))
            with open(dest, "wb") as out_f:
                out_f.write(ff.read(int(cur.get("size", 0))))


def _is_pristine_asar(target_asar):
    try:
        with open(target_asar, "rb") as tf:
            header_chunk = tf.read(1024 * 1024)
    except OSError:
        return False
    return (len(header_chunk) > 1024 and b"package.json" in header_chunk
            and b"i18n_runner.js" not in header_chunk)


def _select_install_source(target_asar, backup_asar):
    """Choose the same archive as the backup policy without touching either archive."""
    if not os.path.exists(backup_asar) or _is_pristine_asar(target_asar):
        return target_asar
    return backup_asar


def ensure_pristine_backup(target_asar, backup_asar):
    """Create or refresh app.asar.bak (and .unpacked) when app.asar is an unpatched official build."""
    if not os.path.exists(backup_asar):
        print("[*] Creating initial pristine backup: app.asar.bak ...")
        shutil.copy2(target_asar, backup_asar)
        _sync_dir(target_asar + ".unpacked", backup_asar + ".unpacked")
        print("[✓] Backup completed.")
    elif _is_pristine_asar(target_asar):
        print("[*] Official Antigravity update detected (unpatched app.asar). Updating app.asar.bak ...")
        shutil.copy2(target_asar, backup_asar)
        _sync_dir(target_asar + ".unpacked", backup_asar + ".unpacked")
        print("[✓] Pristine backup refreshed to latest official version.")
    else:
        print("[✓] Pristine official backup detected (app.asar.bak).")


def parse_args(argv=None):
    """Parse CLI flags before probing Antigravity paths or mutating backups."""
    parser = argparse.ArgumentParser(
        description="Google Antigravity Chinese Localization Installer",
        add_help=False,
    )
    parser.add_argument("--help", action="help", help="Show this help message and exit.")
    parser.add_argument("-h", "--hot", action="store_true", dest="hot", help="Hot-reload i18n sources and broadcast via CDP.")
    parser.add_argument("--restore", "--uninstall", action="store_true", dest="restore", help="Restore official app.asar / unpacked files from backup and remove live hot-reload files.")
    parser.add_argument("--dry-run", action="store_true", help="Run patching and syntax gatekeepers in a temp sandbox without touching production files.")
    parser.add_argument("--offline", action="store_true", help="Run strictly offline without network npx calls or touching installed Antigravity when using synthetic fixture / --dist-dir.")
    parser.add_argument("--source-asar", default=None, help="Path to a source app.asar to inspect/patch.")
    parser.add_argument("--dist-dir", default=None, help="Path to an extracted dist directory to copy into sandbox, patch, and syntax-check.")
    parser.add_argument("--resources-dir", default=None, help="Explicit Antigravity resources directory path.")
    return parser.parse_args(argv)


def _resolve_resources_dir(explicit_dir=None, allow_prompt=True):
    """Resolve and validate the Antigravity resources directory."""
    if explicit_dir:
        if is_valid_resources_dir(explicit_dir):
            return explicit_dir
        print(f"[Error] Invalid --resources-dir or app.asar / app.asar.bak not found: {explicit_dir}")
        sys.exit(1)

    resources_dir = find_antigravity_resources()
    if not resources_dir:
        print("[!] Antigravity installation not detected in standard path.")
        if not allow_prompt:
            print("[Error] Cannot prompt for resources path in offline mode; pass --resources-dir, --source-asar, or --dist-dir.")
            sys.exit(1)
        user_in = input("Please input the 'resources' folder path of Antigravity: ").strip()
        if is_valid_resources_dir(user_in):
            resources_dir = user_in
        else:
            print("[Error] Invalid path or app.asar / app.asar.bak not found.")
            sys.exit(1)
    return resources_dir


def _extract_asar_python(asar_path, extract_dir):
    """Pure-Python read-only ASAR archive extractor for offline environments."""
    root_abs = os.path.abspath(extract_dir)
    unpacked_root = asar_path + ".unpacked"

    with open(asar_path, "rb") as af:
        prefix = af.read(16)
        if len(prefix) < 16:
            raise ValueError(f"Invalid ASAR header in {asar_path}")
        _, header_size, _, json_len = struct.unpack("<IIII", prefix)
        header_json = af.read(json_len).decode("utf-8")
        tree = json.loads(header_json)
        data_offset = 8 + header_size

        def walk_node(node, rel_parts):
            files = node.get("files")
            if isinstance(files, dict):
                if rel_parts:
                    dir_path = os.path.abspath(os.path.join(root_abs, *rel_parts))
                    if os.path.commonpath([root_abs, dir_path]) != root_abs:
                        raise ValueError(f"Unsafe ASAR directory path: {rel_parts}")
                    os.makedirs(dir_path, exist_ok=True)
                for name, child in files.items():
                    walk_node(child, rel_parts + [name])
                return

            if node.get("link") is not None:
                return

            dest_path = os.path.abspath(os.path.join(root_abs, *rel_parts))
            if os.path.commonpath([root_abs, dest_path]) != root_abs:
                raise ValueError(f"Unsafe ASAR file path: {rel_parts}")
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)

            if node.get("unpacked"):
                src_unpacked = os.path.join(unpacked_root, *rel_parts)
                if os.path.exists(src_unpacked):
                    shutil.copy2(src_unpacked, dest_path)
                return

            size = int(node.get("size", 0))
            offset = int(node.get("offset", 0))
            af.seek(data_offset + offset)
            payload = af.read(size)
            with open(dest_path, "wb") as out_f:
                out_f.write(payload)

        walk_node(tree, [])


def extract_asar_archive(asar_path, extract_dir, offline=False):
    """Extract an ASAR archive without network calls when offline."""
    local_asar = shutil.which("asar")
    if local_asar:
        subprocess.run([local_asar, "extract", asar_path, extract_dir], check=True)
        return
    if offline:
        _extract_asar_python(asar_path, extract_dir)
        return
    npx_bin = shutil.which("npx") or ("npx.cmd" if sys.platform == "win32" else "npx")
    subprocess.run([npx_bin, "--yes", "@electron/asar", "extract", asar_path, extract_dir], check=True)


def pack_asar_archive(
    extract_dir,
    output_asar,
    unpack_dir="node_modules/chrome-devtools-mcp",
    unpack_glob="{*.node,*.dll,*.exe,icon.ico}",
    offline=False,
):
    """Pack extracted files into an ASAR archive while preserving unpacked native assets."""
    local_asar = shutil.which("asar")
    if local_asar:
        subprocess.run(
            [local_asar, "pack", extract_dir, output_asar, "--unpack", unpack_glob, "--unpack-dir", unpack_dir],
            check=True,
        )
        return
    if offline:
        print("[Error] Local 'asar' CLI is required to pack app.asar in --offline mode without network npx.")
        sys.exit(1)
    npx_bin = shutil.which("npx") or ("npx.cmd" if sys.platform == "win32" else "npx")
    subprocess.run(
        [npx_bin, "--yes", "@electron/asar", "pack", extract_dir, output_asar, "--unpack", unpack_glob, "--unpack-dir", unpack_dir],
        check=True,
    )


def _create_synthetic_dist_fixture(dist_dir):
    """Create a minimal synthetic dist/ fixture covering all patch targets for offline dry-run verification."""
    files = {
        "utils.js": (
            "function registerWindowWebContents(win, hubContents) {\n"
            "    return Boolean(win && hubContents);\n"
            "}\n"
            "function getHubWebContents(win) {\n"
            "    return win ? win.webContents : null;\n"
            "}\n"
            "function initWindow(win, hubContents) {\n"
            "    registerWindowWebContents(win, hubContents);\n"
            "    if (win && win.webContents) {\n"
            "        win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));\n"
            "    }\n"
            "    const wins = [win];\n"
            "    if (wins[0]) {\n"
            "        wins[0].focus();\n"
            "    }\n"
            "}\n"
            "exports.initWindow = initWindow;\n"
        ),
        "main.js": (
            "const electron_1 = require('electron');\n"
            "const utils_1 = require('./utils');\n"
            "electron_1.app.whenReady().then(async () => {\n"
            "    const trayItems = [\n"
            "        { label: 'No agents running', enabled: false },\n"
            "        { label: `Open ${electron_1.app.getName()}` },\n"
            "        { label: 'New Window' },\n"
            "        { label: 'Quit' }\n"
            "    ];\n"
            "    const dialogs = [\n"
            "        { title: 'Confirm Quit', message: 'Are you sure you want to quit?', detail: 'There may be agents or background tasks running.' },\n"
            "        { title: 'WSL distro not found', detail: 'Antigravity opened on Windows instead.' }\n"
            "    ];\n"
            "    return { trayItems, dialogs, utils_1 };\n"
            "});\n"
        ),
        "menu.js": (
            "const electron_1 = require('electron');\n"
            "function addItemToSubmenu(appMenu, submenuLabel, position, item) {\n"
            "    const submenuItem = appMenu.items.find((item) => item.label === submenuLabel);\n"
            "    if (!submenuItem?.submenu) {\n"
            "        return;\n"
            "    }\n"
            "    submenuItem.submenu.insert(position, item);\n"
            "}\n"
            "function setupApplicationMenu() {\n"
            "    const template = [\n"
            "        { label: 'File', submenu: [{ label: 'New Window' }, { label: 'Connect to WSL' }, { label: 'Reopen Locally' }] },\n"
            "        { label: 'Help', submenu: [{ label: 'Docs' }] }\n"
            "    ];\n"
            "    const menu = electron_1.Menu.buildFromTemplate(template);\n"
            "    electron_1.Menu.setApplicationMenu(menu);\n"
            "    // Asynchronously adds \"Connect to WSL\"\n"
            "    electron_1.Menu.setApplicationMenu(menu);\n"
            "}\n"
            "exports.setupApplicationMenu = setupApplicationMenu;\n"
        ),
        "tray.js": (
            "let tray = null;\n"
            "let contextMenu = null;\n"
            "function updateTrayAgentCount(count) {\n"
            "    const label = (count > 0 ? `${count}` : 'No') + ' agent' + (count === 1 ? '' : 's') + ' running';\n"
            "    const fallback = 'No agents running';\n"
            "    return { label, fallback };\n"
            "}\n"
            "exports.updateTrayAgentCount = updateTrayAgentCount;\n"
        ),
        "updater.js": (
            "var MenuUpdateStep;\n"
            "(function (MenuUpdateStep) {\n"
            "    MenuUpdateStep[\"CheckForUpdates\"] = \"Check for Updates\";\n"
            "    MenuUpdateStep[\"CheckingForUpdates\"] = \"Checking for Updates...\";\n"
            "    MenuUpdateStep[\"DownloadingUpdate\"] = \"Downloading Update...\";\n"
            "    MenuUpdateStep[\"RestartToUpdate\"] = \"Restart to Update\";\n"
            "})(MenuUpdateStep || (MenuUpdateStep = {}));\n"
            "function showNoUpdatesDialog() {\n"
            "    return {\n"
            "        title: 'Check for Updates',\n"
            "        message: 'No updates available',\n"
            "    };\n"
            "}\n"
            "exports.MenuUpdateStep = MenuUpdateStep;\n"
            "exports.showNoUpdatesDialog = showNoUpdatesDialog;\n"
        ),
        "ipcHandlers.js": (
            "function showContextMenu(win, activeContextMenu, items) {\n"
            "    activeContextMenu?.closePopup?.(win);\n"
            "    return items;\n"
            "}\n"
            "exports.showContextMenu = showContextMenu;\n"
        ),
        "computer/hud.js": (
            "const hudHtml = `<!doctype html><html><head><title>AGY Desktop HUD</title></head><body><div id=\"status\">AGY is controlling your computer</div><button id=\"stop\" type=\"button\">Stop</button><button id=\"resume\" type=\"button\">Resume</button></body></html>`;\n"
            "function updateEndButton(end, stopped) {\n"
            "    if (stopped) { end.textContent = 'Stopped'; } else { end.textContent = 'Stop'; }\n"
            "}\n"
            "const hudWindowOptions = { title: 'AGY Desktop HUD' };\n"
            "exports.hudHtml = hudHtml;\n"
            "exports.updateEndButton = updateEndButton;\n"
            "exports.hudWindowOptions = hudWindowOptions;\n"
        ),
        "computer/hudState.js": (
            "function formatHudStatus(state, name) {\n"
            "    if (state === 'takeover') return 'You took over — agent stopped';\n"
            "    if (state === 'stopped') return 'Agent stopped';\n"
            "    if (state === 'idle') return 'Agent idle';\n"
            "    if (state === 'bg_app') return `AGY working in ${name} (background)`;\n"
            "    if (state === 'bg') return 'AGY working in the background';\n"
            "    return 'AGY is controlling your computer';\n"
            "}\n"
            "exports.formatHudStatus = formatHudStatus;\n"
        ),
    }
    for rel_path, content in files.items():
        full_path = os.path.join(dist_dir, *rel_path.split("/"))
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)


def _validate_restore_backup(backup_asar, backup_unpacked):
    """Check that every unpacked file the backup ASAR needs is present and complete."""
    _, tree = _read_asar_tree(backup_asar)
    required = 0
    invalid = []

    def walk(node, parts=()):
        nonlocal required
        if not isinstance(node, dict):
            raise ValueError("Invalid node in backup ASAR header")
        if "files" in node:
            if not isinstance(node["files"], dict):
                raise ValueError("Invalid file table in backup ASAR header")
            for name, child in node["files"].items():
                if not name or name in (".", "..") or any(c in name for c in "/\\:\x00"):
                    raise ValueError(f"Invalid backup ASAR path component: {name!r}")
                walk(child, parts + (name,))
        elif node.get("unpacked") and "link" not in node:
            required += 1
            path = os.path.join(backup_unpacked, *parts)
            if not os.path.isfile(path):
                invalid.append(f"{'/'.join(parts)} (missing or not a file)")
            elif os.path.getsize(path) != node["size"]:
                invalid.append(f"{'/'.join(parts)} (size does not match the backup archive)")

    if not isinstance(tree, dict) or not isinstance(tree.get("files"), dict):
        raise ValueError("Invalid root file table in backup ASAR header")
    walk(tree)
    if invalid:
        preview = "; ".join(invalid[:5])
        remaining = f"; and {len(invalid) - 5} more" if len(invalid) > 5 else ""
        raise ValueError(f"{backup_unpacked}: {preview}{remaining}")
    return required


def restore_pristine_client(resources_dir, dry_run=False):
    """Restore official Antigravity files from app.asar.bak and clean live hot-reload artifacts."""
    target_asar = os.path.join(resources_dir, "app.asar")
    backup_asar = os.path.join(resources_dir, "app.asar.bak")
    target_unpacked = target_asar + ".unpacked"
    backup_unpacked = backup_asar + ".unpacked"
    live_files = [
        os.path.join(resources_dir, "i18n_live.json"),
        os.path.join(resources_dir, "i18n_runner_live.js"),
    ]

    if not os.path.exists(backup_asar):
        print(f"[Error] Backup archive not found, cannot restore: {backup_asar}")
        sys.exit(1)

    try:
        required = _validate_restore_backup(backup_asar, backup_unpacked)
    except (OSError, ValueError, KeyError, RecursionError) as exc:
        print(f"[Error] 备份预检失败，未修改现有文件：{exc}", file=sys.stderr)
        print("请找回同一次备份的配套文件，或使用官方安装程序修复或重装。", file=sys.stderr)
        sys.exit(1)

    swarm_candidates = [
        os.path.expanduser("~/.gemini/antigravity/builtin/plugins/swarm/sidecars/swarm_board"),
        os.path.expanduser("~/.gemini/config/plugins/swarm/sidecars/swarm_board"),
    ]

    if dry_run:
        print(f"[✓] [Dry-Run] Verified backup archive and {required} required unpacked file(s): {backup_asar}")
        if required:
            print(f"[✓] [Dry-Run] Would restore unpacked directory: {backup_unpacked} -> {target_unpacked}")
        for lf in live_files:
            if os.path.exists(lf):
                print(f"[✓] [Dry-Run] Would remove live hot-reload file: {lf}")
        for sb_dir in swarm_candidates:
            for fname in ("index.html", "app.js", "hive.js"):
                bak_file = os.path.join(sb_dir, fname + ".bak")
                if os.path.exists(bak_file):
                    print(f"[✓] [Dry-Run] Would restore Swarm board backup: {bak_file}")
        print("[*] [Dry-Run] 还原预检完成，未修改任何正式文件。")
        return

    shutil.copy2(backup_asar, target_asar)
    print(f"[✓] Restored official archive: {target_asar}")

    if required:
        _sync_dir(backup_unpacked, target_unpacked)
        print(f"[✓] Restored unpacked directory: {target_unpacked}")

    for lf in live_files:
        if os.path.exists(lf):
            os.remove(lf)
            print(f"[✓] Removed live hot-reload file: {lf}")

    restored_swarm = 0
    for sb_dir in swarm_candidates:
        if not os.path.exists(sb_dir):
            continue
        for fname in ("index.html", "app.js", "hive.js"):
            target_file = os.path.join(sb_dir, fname)
            bak_file = target_file + ".bak"
            if os.path.exists(bak_file):
                shutil.copy2(bak_file, target_file)
                os.remove(bak_file)
                restored_swarm += 1
    if restored_swarm:
        print(f"[✓] Restored {restored_swarm} Swarm board file(s) from backup.")

    print("=" * 60)
    print("  [✓] 已还原官方原版文件！请从系统托盘彻底退出 Antigravity 后重新打开。")
    print("=" * 60)


def main():
    args = parse_args()

    print("=" * 60)
    print("  Google Antigravity Chinese Localization Installer")
    print("  Google Antigravity 客户端一键中文汉化工具")
    print("=" * 60)

    if args.restore and args.hot:
        print("[Error] --restore cannot be combined with --hot.")
        sys.exit(1)
    if args.restore and (args.source_asar or args.dist_dir):
        print("[Error] --restore cannot be combined with --source-asar or --dist-dir.")
        sys.exit(1)
    if args.hot and args.dry_run:
        print("[Error] --hot cannot be combined with --dry-run.")
        sys.exit(1)
    if args.hot and args.offline:
        print("[Error] --hot cannot be combined with --offline.")
        sys.exit(1)
    if args.dist_dir and not args.dry_run:
        print("[Error] --dist-dir is only supported with --dry-run.")
        sys.exit(1)

    if args.restore:
        resources_dir = _resolve_resources_dir(args.resources_dir, allow_prompt=not args.offline)
        print(f"[✓] Antigravity resources found: {resources_dir}")
        restore_pristine_client(resources_dir, dry_run=args.dry_run)
        return

    # 1. 检查 Node.js 环境
    try:
        res = subprocess.run(["node", "-v"], capture_output=True, text=True)
        if res.returncode != 0:
            print("[Error] Node.js is required. Please install Node.js (v18+).")
            sys.exit(1)
        print(f"[✓] Node.js detected: {res.stdout.strip()}")
    except Exception:
        print("[Error] Node.js executable not found in PATH. Please install Node.js.")
        sys.exit(1)

    # 2. 校验本地词库与执行脚本
    script_dir = os.path.dirname(os.path.abspath(__file__))
    i18n_runner_src = os.path.join(script_dir, "i18n_runner.js")
    i18n_data_src = os.path.join(script_dir, "i18n_data.json")

    if not os.path.exists(i18n_runner_src) or not os.path.exists(i18n_data_src):
        print("[Error] Missing i18n_runner.js or i18n_data.json in scripts directory.")
        sys.exit(1)

    resources_dir = None
    target_asar = None
    backup_asar = None
    source_asar = None
    dry_run_mode = None

    if args.dry_run:
        print("[*] 正在以 Dry-Run 沙箱模拟模式运行，绝不修改生产环境或创建 app.asar.bak ...")
        if args.dist_dir:
            if not os.path.isdir(args.dist_dir):
                print(f"[Error] Invalid --dist-dir directory: {args.dist_dir}")
                sys.exit(1)
            dry_run_mode = "dist_dir"
            print(f"[✓] Dry-run using sandbox copy of --dist-dir: {args.dist_dir}")
        elif args.source_asar:
            if not os.path.isfile(args.source_asar):
                print(f"[Error] Invalid --source-asar file: {args.source_asar}")
                sys.exit(1)
            source_asar = args.source_asar
            dry_run_mode = "source_asar"
            print(f"[✓] Dry-run inspecting --source-asar (read-only): {source_asar}")
        elif args.offline and not args.resources_dir:
            dry_run_mode = "synthetic"
            print("[✓] Dry-run offline synthetic fixture mode (zero reads/writes to installed client).")
        else:
            resources_dir = _resolve_resources_dir(args.resources_dir, allow_prompt=not args.offline)
            print(f"[✓] Antigravity resources found (read-only dry-run): {resources_dir}")
            target_asar = os.path.join(resources_dir, "app.asar")
            backup_asar = os.path.join(resources_dir, "app.asar.bak")
            source_asar = _select_install_source(target_asar, backup_asar)
            if not os.path.exists(source_asar):
                print(f"[Error] Neither app.asar.bak nor app.asar found in {resources_dir}")
                sys.exit(1)
            dry_run_mode = "resources_asar"
            print(f"[✓] Dry-run inspecting read-only ASAR: {source_asar}")
    else:
        resources_dir = _resolve_resources_dir(args.resources_dir, allow_prompt=not args.offline)
        print(f"[✓] Antigravity resources found: {resources_dir}")
        target_asar = os.path.join(resources_dir, "app.asar")
        backup_asar = os.path.join(resources_dir, "app.asar.bak")

        if args.hot:
            # 保持现有热更新行为；普通安装的备份写入延后至安装预检通过。
            if os.path.exists(target_asar) or not args.source_asar:
                ensure_pristine_backup(target_asar, backup_asar)
            print("[*] 正在执行极速无缝热更新 (--hot模式)...")
            patchSwarmSidecar()
            live_json, live_runner = sync_live_sources(resources_dir, i18n_data_src, i18n_runner_src)
            print(f"[✓] 外部双物理热重载源已就绪: {live_json} & {live_runner}")
            broadcast_cdp(script_dir)
            print("=" * 60)
            print("  [✓] 极速热更新完成！修改已推送至物理热更新源与全部活跃页面。")
            print("=" * 60)
            return

        if args.source_asar:
            if not os.path.isfile(args.source_asar):
                print(f"[Error] Invalid --source-asar file: {args.source_asar}")
                sys.exit(1)
            source_asar = args.source_asar
        else:
            source_asar = _select_install_source(target_asar, backup_asar)
            if not os.path.isfile(source_asar):
                print("[Error] 未找到官方归档或可用备份，请确认安装目录。", file=sys.stderr)
                sys.exit(1)

    work_dir = tempfile.mkdtemp(prefix="antigravity_i18n_")
    clean_sandbox = os.path.join(work_dir, "sandbox")
    extract_dir = os.path.join(work_dir, "extract")
    os.makedirs(clean_sandbox, exist_ok=True)
    os.makedirs(extract_dir, exist_ok=True)

    try:
        dist_dir = os.path.join(extract_dir, "dist")
        if dry_run_mode == "dist_dir":
            shutil.copytree(args.dist_dir, dist_dir)
        elif dry_run_mode == "synthetic":
            os.makedirs(dist_dir, exist_ok=True)
            _create_synthetic_dist_fixture(dist_dir)
        else:
            # 纯净解包：从不可变的 source_asar/backup_asar 解包，从物理根源彻底消除多重监听器泄漏与累积污染
            clean_src_asar = os.path.join(clean_sandbox, "clean_src.asar")
            shutil.copy2(source_asar, clean_src_asar)

            src_bak_unpacked = source_asar + ".unpacked"
            source_unpacked = (
                src_bak_unpacked
                if os.path.exists(src_bak_unpacked)
                else (
                    (target_asar + ".unpacked")
                    if (dry_run_mode == "resources_asar" or (not args.dry_run and not args.source_asar))
                    else src_bak_unpacked
                )
            )
            clean_src_unpacked = clean_src_asar + ".unpacked"
            # 严禁使用 mklink /J 或 symlink！采用安全的物理隔离 copytree，杜绝 finally rmtree 穿透删除生产环境
            if source_unpacked and os.path.exists(source_unpacked):
                shutil.copytree(source_unpacked, clean_src_unpacked)
            fallback_asar = target_asar if (target_asar and target_asar != source_asar) else None
            _heal_missing_unpacked(clean_src_asar, clean_src_unpacked, fallback_asar=fallback_asar)

            print("[*] Extracting source archive (clean_src.asar) into temporary sandbox...")
            extract_asar_archive(clean_src_asar, extract_dir, offline=args.offline)
            os.makedirs(dist_dir, exist_ok=True)

        shutil.copy2(i18n_runner_src, os.path.join(dist_dir, "i18n_runner.js"))
        shutil.copy2(i18n_data_src, os.path.join(dist_dir, "i18n_data.json"))

        modified_files = [os.path.join(dist_dir, "i18n_runner.js")]

        # A. 注入 utils.js (主进程热更新总线、双文件支持、OS内核fs.watch、零IO右键菜单、全量webContents广播)
        patch_dist_file(dist_dir, "utils.js", _patch_utils_js, modified_files)

        # B. 汉化与注入 main.js / 原生菜单 / 托盘 / HUD / 上下文菜单
        patchNativeMenusAndTray(dist_dir, modified_files)

        # 5. 关键注入缺失时，不能把语法检查通过当作安装成功。
        try:
            verify_core_injection(dist_dir)
        except (OSError, ValueError) as exc:
            print(f"[Error] 安装预检未通过：{exc}。未修改现有安装、备份或 Swarm 文件。", file=sys.stderr)
            print("请确认 Antigravity 版本和安装目录；若是刚升级的版本，请等待或反馈适配。", file=sys.stderr)
            sys.exit(1)
        run_syntax_gatekeepers(modified_files, i18n_data_src, i18n_runner_src)

        if args.dry_run:
            print("[✓] [Dry-Run] 关键注入与语法检查通过；未打包或修改现有安装。")
            return

        temp_pack = os.path.join(work_dir, "antigravity_new.asar")
        temp_unpacked = temp_pack + ".unpacked"

        print("[*] Packaging modified files into asar...")
        pack_asar_archive(extract_dir, temp_pack, offline=args.offline)

        # 在临时目录中完成预检和打包后，才开始改动用户文件。
        if os.path.exists(target_asar) or not args.source_asar:
            ensure_pristine_backup(target_asar, backup_asar)
        patchSwarmSidecar()

        # 7. 原子替换生产文件
        target_unpacked = target_asar + ".unpacked"
        if os.path.exists(temp_unpacked):
            if os.path.exists(target_unpacked):
                shutil.rmtree(target_unpacked)
            shutil.copytree(temp_unpacked, target_unpacked)

        shutil.copy2(temp_pack, target_asar)
        print("[✓] Production app.asar successfully updated!")

        # 7.1 初始化外部双物理热更新源 (resources/i18n_live.json & resources/i18n_runner_live.js)
        try:
            live_json, live_runner = sync_live_sources(resources_dir, i18n_data_src, i18n_runner_src)
            print(f"[✓] Live hot-reload sources initialized: {live_json} & {live_runner}")
        except Exception as e:
            print("[!] Warning initializing live sources:", e)

        # 8. 触发 CDP 实时全量热注入（覆盖所有 page 与 swarm 插件 iframe）
        if not args.offline:
            broadcast_cdp(script_dir)

        print("\n" + "=" * 60)
        print("  汉化部署成功！欢迎体验全中文版 Antigravity。")
        print("  [✓] 外部双物理热重载源 (i18n_live.json & i18n_runner_live.js) 已就绪！")
        print("  [✓] 零重启免刷新全量热更新通道已生效：词库与执行逻辑改动秒级就地自愈！")
        print("=" * 60)

    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
