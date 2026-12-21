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
    ("await electron_1.dialog.showErrorBox('Binary not found', msg);", "await electron_1.dialog.showErrorBox('未找到可执行文件', msg);"),
    ("title: 'WSL distro not found'", "title: '未找到 WSL 发行版'"),
    ("message: `The WSL distro \"${WSL_DISTRO}\" is no longer installed.`,", "message: `WSL 发行版“${WSL_DISTRO}”已不再安装。`,"),
    ("detail: 'Antigravity opened on Windows instead.'", "detail: 'Antigravity 已改为在 Windows 原生环境中打开。'"),
    ("await electron_1.dialog.showErrorBox('WSL setup failed', msg);", "await electron_1.dialog.showErrorBox('WSL 环境初始化失败', msg);"),
    ("await electron_1.dialog.showErrorBox('Startup failed', msg);", "await electron_1.dialog.showErrorBox('启动失败', msg);"),
)

MENU_JS_REPLACEMENTS = (
    ("label: 'New Window'", "label: '新建窗口'"),
    ("label: 'Docs'", "label: '官方文档'"),
    ("label: 'Connect to WSL'", "label: '连接到 WSL'"),
    ("label: 'Reopen Locally'", "label: '在本地重新打开'"),
    ("label: item.label || 'Toggle Developer Tools',", "label: item.label || '切换开发者工具',"),
    ("label: item.label || 'Actual Size',", "label: item.label || '实际大小',"),
    ("label: item.label || 'Zoom In',", "label: item.label || '放大',"),
    ("label: 'Zoom In',", "label: '放大',"),
    ("label: item.label || 'Zoom Out',", "label: item.label || '缩小',"),
)

IPC_HANDLERS_REPLACEMENTS = (
    ("electron_1.dialog.showErrorBox('Cannot open folder', t.error);", "electron_1.dialog.showErrorBox('无法打开文件夹', t.error);"),
    ("message: 'Folder is on the Windows filesystem',", "message: '文件夹位于 Windows 文件系统中',"),
    ("title: 'Open workspaces',", "title: '打开工作区',"),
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
    ("label: sanitizeTrayLabel(a.actor.label) || 'Agent',", "label: sanitizeTrayLabel(a.actor.label) || '智能体',"),
    ("label: 'Agent',", "label: '智能体',"),
    ("items.push({ label: 'Review in Hub',", "items.push({ label: '在 Hub 中查看',"),
    ("label: r.status === 'needs_confirmation' ? 'Deny && Stop' : 'Stop',", "label: r.status === 'needs_confirmation' ? '拒绝并停止' : '停止',"),
    ("label: 'Stop all desktop agents',", "label: '停止所有桌面智能体',"),
)

LOADING_OVERLAY_REPLACEMENTS = (
    ("    minimize: 'Minimize',\n    maximize: 'Maximize',\n    close: 'Close',", "    minimize: '最小化',\n    maximize: '最大化',\n    close: '关闭',"),
)

REMOTE_MANAGER_REPLACEMENTS = (
    ("title: 'Choose an SSH config file',", "title: '选择 SSH 配置文件',"),
    ("message: `${name} can't be the SSH config file`,", "message: `${name} 不能用作 SSH 配置文件`,"),
    ("title: 'Choose another SSH config file',", "title: '选择其他 SSH 配置文件',"),
    ("buttons: ['Choose Another File…', 'Cancel'],", "buttons: ['选择其他文件…', '取消'],"),
    ("title: 'SSH connection failed',", "title: 'SSH 连接失败',"),
    ("buttons: ['Stop Server', 'Cancel'],", "buttons: ['停止服务', '取消'],"),
    ("title: 'Stop SSH server',", "title: '停止 SSH 服务',"),
    ("message: `Stop the Antigravity server on ${entry.label}?`,", "message: `是否停止 ${entry.label} 上的 Antigravity 服务？`,"),
    ("detail: 'Agents running on this host will stop and its window will close. ' +\n                        'The server starts again the next time you connect.',", "detail: '该主机上运行中的智能体将停止，对应窗口也会关闭。' +\n                        '下次连接时服务将重新启动。',"),
    ("message: `Not connected to ${label}`,", "message: `尚未连接到 ${label}`,"),
    ("detail: 'Reconnect first, then stop its server.',", "detail: '请先重新连接，再停止其服务。',"),
    ("buttons: ['Allow', \"Don't Allow\"],", "buttons: ['允许', '不允许'],"),
    ("title: 'Microphone access',", "title: '麦克风权限',"),
    ("message: `Allow ${label} to use your microphone?`,", "message: `是否允许 ${label} 使用您的麦克风？`,"),
    ("detail: `The page in this window comes from ${label}. If you allow it, that ` +\n                \"host can use this computer's microphone for voice whenever one of \" +\n                'its windows is open. Antigravity asks again after you quit it.',", "detail: `当前窗口页面来自 ${label}。允许后，只要其窗口处于打开状态，该` +\n                '主机即可使用本机麦克风进行语音交互。退出 Antigravity 后将重新询问。',"),
    ("buttons: ['Sign In', 'Cancel'],", "buttons: ['登录', '取消'],"),
    ("title: 'Sign in',", "title: '登录',"),
    ("message: `Sign in to your organization for ${entry.label}?`,", "message: `是否为 ${entry.label} 登录您的组织账号？`,"),
    ("detail: 'Continue only if you just chose to sign in with your organization ' +\n                `in this window. ${entry.label} will get access to your ` +\n                \"organization's Google Cloud account.\\n\" +\n                (names\n                    ? `Workforce pool: ${names[1]}  Provider: ${names[2]}`\n                    : `Identity provider: ${provider}`),", "detail: '仅当您刚刚在此窗口中选择使用组织账号登录时才继续。' +\n                `${entry.label} 将获得您组织 Google Cloud 账号的访问权限。\\n` +\n                (names\n                    ? `员工身份池：${names[1]}  身份提供方：${names[2]}`\n                    : `身份提供方：${provider}`),"),
    ("buttons: ['Continue', 'Cancel'],", "buttons: ['继续', '取消'],"),
    ("message: `Finish this sign-in on ${entry.label}?`,", "message: `是否在 ${entry.label} 上完成此次登录？`,"),
    ("detail: `Continue only if you just chose to sign in from the ${entry.label} ` +\n                'window. Your browser opens the sign-in page; once you sign in, ' +\n                `${entry.label} gets access to that account.\\n` +\n                `Sign-in page: ${(0, types_1.sanitizeRemoteText)(new URL(origin).host, 200)}`,", "detail: `仅当您刚刚从 ${entry.label} 窗口发起登录时才继续。` +\n                '浏览器将打开登录页面；完成登录后，' +\n                `${entry.label} 将获得该账号的访问权限。\\n` +\n                `登录页面：${(0, types_1.sanitizeRemoteText)(new URL(origin).host, 200)}`,"),
    ("buttons: ['Take Over', 'Cancel'],", "buttons: ['接管', '取消'],"),
    ("title: 'Shared home directory',", "title: '共享主目录',"),
    ("? `This window's Antigravity server runs on ${host}, another machine that shares your home directory.`", "? `此窗口的 Antigravity 服务运行在另一台共享您主目录的机器 ${host} 上。`"),
    ("? `Your Antigravity server runs on ${host}, another machine that shares your home directory.`", "? `您的 Antigravity 服务运行在另一台共享您主目录的机器 ${host} 上。`"),
    (": `${host}, another machine that shares your home directory, started your Antigravity server.`,", ": `另一台共享您主目录的机器 ${host} 已启动您的 Antigravity 服务。`,"),
    ("? `${label} reached ${here} this time. Cancel and reconnect to try again for ${host}, or take over to stop the server on ${host}, and its agents, and run it on ${here} instead.`", "? `${label} 本次连接到了 ${here}。您可取消后重连以尝试连接 ${host}，或选择接管以停止 ${host} 上的服务及其智能体，改为在 ${here} 上运行。`"),
    ("? `${label} reached ${here}. Take over to stop the server on ${host}, and its agents, and run it on ${here} instead. To keep it running, connect to ${host}.`", "? `${label} 已连接到 ${here}。选择接管将停止 ${host} 上的服务及其智能体，并改为在 ${here} 上运行。如需保持其运行，请连接至 ${host}。`"),
    (": `${label} reached ${here}. Take over only if that server no longer runs, for example if ${host} was shut down or replaced: if it still runs, both servers would write the same files. To check, connect to ${host}.`,", ": `${label} 已连接到 ${here}。仅当原服务确认已不再运行（例如 ${host} 已关机或被替换）时才选择接管；否则两个服务可能同时写入同一批文件。如需确认，请连接至 ${host}。`,"),
)

WEBAUTHN_REPLACEMENTS = (
    ("title: 'Choose a Passkey',", "title: '选择通行密钥',"),
    ("message: `Sign in to ${rpLabel}`,", "message: `登录到 ${rpLabel}`,"),
    ("detail: 'Select a passkey account to continue:',", "detail: '请选择一个通行密钥账号以继续：',"),
    ("buttons: [...accountLabels, 'Cancel'],", "buttons: [...accountLabels, '取消'],"),
)

DEVICE_CHOOSER_REPLACEMENTS = (
    ("d.name?.trim() || 'Unknown device'", "d.name?.trim() || '未知设备'"),
    ("d.productName ?? 'Unknown device'", "d.productName ?? '未知设备'"),
    ("title: 'Connect a device',", "title: '连接设备',"),
    ("message: `${origin} wants to connect to a ${KIND_NOUNS[kind]}`,", "message: `${origin} 请求连接到 ${KIND_NOUNS[kind]}`,"),
    ("? 'Select a device:'", "? '请选择设备：'"),
    (": 'No compatible devices found.',", ": '未找到兼容设备。',"),
    ("buttons: [...snapshot.map(({ label }) => label), 'Cancel'],", "buttons: [...snapshot.map(({ label }) => label), '取消'],"),
)

WEBVIEW_POPUP_SECURITY_REPLACEMENTS = (
    ("'Connection is secure',", "'连接安全',"),
    ("'Your information (for example, passwords or credit card numbers) is ' +\n            'private when it is sent to this site.',", "'您发送到此网站的信息（例如密码或信用卡号）将受到隐私保护。',"),
    ("['Connection security information is not available for this page']", "['此页面无可用的连接安全信息']"),
    ("state.level === 'secure' ? 'Certificate is valid' : 'Certificate details'", "state.level === 'secure' ? '证书有效' : '证书详情'"),
    ("`Issued to: ${certificate.subjectName}`", "`颁发给：${certificate.subjectName}`"),
    ("`Issued by: ${certificate.issuer}`", "`颁发者：${certificate.issuer}`"),
    ("`Valid from: ${formatDate(certificate.validFromMs)}`", "`生效时间：${formatDate(certificate.validFromMs)}`"),
    ("`Valid until: ${formatDate(certificate.validToMs)}`", "`过期时间：${formatDate(certificate.validToMs)}`"),
    ("`Protocol: ${certificate.protocol}`", "`协议：${certificate.protocol}`"),
    ("label: 'Connection info…',", "label: '连接信息…',"),
    ("title: 'Connection info',", "title: '连接信息',"),
    ("buttons: ['OK'],", "buttons: ['确定'],"),
)

PROVISION_SPLASH_REPLACEMENTS = (
    ("<div>Setting up WSL: ${escapeHtml(distro)}</div>", "<div>正在初始化 WSL：${escapeHtml(distro)}</div>"),
)

IDE_WIZARD_HTML_REPLACEMENTS = (
    ('style="font-size: 13px; opacity: 0.6; letter-spacing: 0.03em;">Setting up…</div>', 'style="font-size: 13px; opacity: 0.6; letter-spacing: 0.03em;">正在准备…</div>'),
    ('alt="Antigravity Icon"', 'alt="Antigravity 图标"'),
    ('<h1>Welcome to the new Antigravity!</h1>', '<h1>欢迎使用全新 Antigravity！</h1>'),
    ("<p>Antigravity has been redesigned to put agents first with new capabilities. If you'd still like a code editor, you can download it as a separate app named <b>Antigravity IDE</b>.</p>", '<p>Antigravity 已围绕智能体优先理念重构并带来全新能力。如果您仍需要代码编辑器，可单独下载名为 <b>Antigravity IDE</b> 的独立应用。</p>'),
    ('<span>Download the Antigravity IDE</span>', '<span>下载 Antigravity IDE</span>'),
    ('>Explore the new Antigravity</button>', '>开始体验新版 Antigravity</button>'),
)

CABLEV2_REPLACEMENTS = (
    ("title: 'Passkeys',", "title: '通行密钥',"),
    ('<h1 class="sheet-title">Passkeys</h1>', '<h1 class="sheet-title">通行密钥</h1>'),
    ('<p class="mechanism-header">Use your phone or tablet</p>', '<p class="mechanism-header">使用手机或平板电脑</p>'),
    ('<p id="status" class="mechanism-desc">Scan this QR code with the camera on the device that has your passkey for ${safeRpId}</p>', '<p id="status" class="mechanism-desc">请使用保存有 ${safeRpId} 通行密钥的设备相机扫描此二维码</p>'),
    ('<button type="button" class="cancel-btn" onclick="window.close()">Cancel</button>', '<button type="button" class="cancel-btn" onclick="window.close()">取消</button>'),
)

SIGN_IN_CALLBACK_REPLACEMENTS = (
    ("const SIGNED_IN = page('You have successfully authenticated.', 'You can close this tab and return to Antigravity.');", "const SIGNED_IN = page('您已完成身份验证。', '您可以关闭此标签页并返回 Antigravity。');"),
    ("page(\"Sign-in didn't finish\", `Antigravity couldn't reach ${host} to finish signing in. ` +\n        'Sign in again from Antigravity.');", "page('登录未完成', `Antigravity 无法连接 ${host} 以完成登录。` +\n        '请从 Antigravity 重新发起登录。');"),
    ("page(\"Sign-in didn't finish\", 'This sign-in came back from another server than the sign-in page you ' +\n        `agreed to, so Antigravity didn't pass it on to ${host}.`);", "page('登录未完成', `此次登录回调来自与您授权页面不同的服务器，Antigravity 未将其转发给 ${host}。`);"),
    ("page(\"Sign-in didn't finish\", `Antigravity on ${host} couldn't finish signing in (HTTP ${status}). ` +\n        'Sign in again from Antigravity.');", "page('登录未完成', `${host} 上的 Antigravity 无法完成登录（HTTP ${status}）。` +\n        '请从 Antigravity 重新发起登录。');"),
)

SSH_PROMPTS_REPLACEMENTS = (
    ("(who) => (isAccount(who) ? ['Password', who] : undefined),", "(who) => (isAccount(who) ? ['密码', who] : undefined),"),
    ("(who) => (isAccount(who) ? ['Current password', who] : undefined),", "(who) => (isAccount(who) ? ['当前密码', who] : undefined),"),
    ("(who) => (isAccount(who) ? ['New password', who] : undefined),", "(who) => (isAccount(who) ? ['新密码', who] : undefined),"),
    ("(who) => (isAccount(who) ? ['Confirm new password', who] : undefined),", "(who) => (isAccount(who) ? ['确认新密码', who] : undefined),"),
    ("(key) => ['Passphrase', baseName(key)]", "(key) => ['私钥口令', baseName(key)]"),
    ("`Trust ${hostName(host.split(' (')[0])}?`", "`是否信任 ${hostName(host.split(' (')[0])}？`"),
    ("`Connect to ${hostName(host)} anyway?`", "`是否仍要连接到 ${hostName(host)}？`"),
    ("return 'Accept updated host keys?';", "return '是否接受更新后的主机密钥？';"),
    ("return `Question from ${who}`;", "return `来自 ${who} 的询问`;"),
    ("return `Verification code for ${who}`;", "return `${who} 的验证码`;"),
    ("return `Password for ${who}`;", "return `${who} 的密码`;"),
    ("return /\\bpin\\b/i.test(text) ? `PIN for ${who}` : `Sign in to ${who}`;", "return /\\bpin\\b/i.test(text) ? `${who} 的 PIN 码` : `登录到 ${who}`;"),
    ('<p class="context">Connecting to <span id="label"></span></p>', '<p class="context">正在连接到 <span id="label"></span></p>'),
    ('<div id="retry" class="note" hidden>Asked again: your last answer may not have worked.</div>', '<div id="retry" class="note" hidden>再次询问：您上次的输入可能未通过验证。</div>'),
    ('<div id="long" class="note" role="alert" hidden>That\'s too long.</div>', '<div id="long" class="note" role="alert" hidden>输入内容过长。</div>'),
    ('<div class="buttons"><button id="cancel" class="secondary">Cancel</button><button id="continue" class="primary">Continue</button></div>', '<div class="buttons"><button id="cancel" class="secondary">取消</button><button id="continue" class="primary">继续</button></div>'),
    ("buttons: confirm ? ['Yes', 'No'] : ['Cancel'],", "buttons: confirm ? ['是', '否'] : ['取消'],"),
)

DISCONNECTED_PAGE_REPLACEMENTS = (
    ("    reconnect: 'Reconnect',\n    stop: 'Stop Server',\n    close: 'Close',", "    reconnect: '重新连接',\n    stop: '停止服务',\n    close: '关闭',"),
    ("? 'Restarting…'", "? '正在重启…'"),
    ("? 'Reconnecting…'", "? '正在重新连接…'"),
    (": 'Disconnected';", ": '已断开连接';"),
    ("? `Restarting the Antigravity server on ${host}…`", "? `正在重启 ${host} 上的 Antigravity 服务…`"),
    ("? `Reconnecting to ${host}…`", "? `正在重新连接至 ${host}…`"),
    (": `Disconnected from ${host}`;", ": `已与 ${host} 断开连接`;"),
)

SWARM_SIDECAR_PATCHES = (
    (
        "index.html",
        (
            ('<html lang="en">', '<html lang="zh-CN">'),
            ('<title>Swarm</title>', '<title>智能体集群协作看板</title>'),
            ('title="Updates automatically"', 'title="自动更新"'),
            ('aria-label="Swarm views"', 'aria-label="集群视图"'),
            ('aria-label="System alerts"', 'aria-label="系统告警"'),
            ('aria-label="Channels"', 'aria-label="频道"'),
            ('aria-label="Filter by poster" title="Show posts by one member"', 'aria-label="按发言者筛选" title="仅显示指定成员的发言"'),
            ('aria-label="Filter by recipient" title="Show posts that call on one member"', 'aria-label="按接收者筛选" title="仅显示提及指定成员的发言"'),
            ('aria-label="Filter by channel" title="Show posts in one channel"', 'aria-label="按频道筛选" title="仅显示指定频道内的发言"'),
            ('aria-label="Show or hide each member\'s posts"', 'aria-label="显示或隐藏各成员发言"'),
            ('</svg>Latest', '</svg>最新'),
            ('aria-label="Replay"', 'aria-label="回放"'),
            ('aria-label="File"', 'aria-label="文件"'),
            ('aria-label="Close preview" title="Close"', 'aria-label="关闭预览" title="关闭"'),
            ('alt="Exported swarm graph replay"', 'alt="导出的集群关系图回放"'),
            ('Right-click image to save, or open in a new tab.', '右键图片即可保存，或在新标签页中打开。'),
            ('>Open in new tab</a>', '>在新标签页中打开</a>'),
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
        "智能体集群协作看板",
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
            # 7 runtime overrides of index.html
            (
                "live.title = stale ? 'Lost contact with the swarm sidecar; retrying' : 'Updates automatically';",
                "live.title = stale ? '与集群伴生服务断开连接，正在重试' : '自动更新';",
            ),
            (
                "fill('f-agent', 'From anyone', posters.map((n) => [n, `From ${n}`]));",
                "fill('f-agent', '全部发言者', posters.map((n) => [n, `来自 ${n}`]));",
            ),
            (
                "fill('f-mention', 'To anyone', [['@none', 'To no one'], ['@all', 'To @all'], ...names.map((n) => [n, `To ${n}`])]);",
                "fill('f-mention', '提及任何人', [['@none', '未提及他人'], ['@all', '提及 @all'], ...names.map((n) => [n, `提及 ${n}`])]);",
            ),
            (
                "const opts = `<option value=\"\">All channels</option>` +\n"
                "        names.map((n) => `<option value=\"${esc(n)}\">#${esc(n)}${byName.get(n)?.archived ? ' (archived)' : ''}</option>`).join('');",
                "const opts = `<option value=\"\">所有频道</option>` +\n"
                "        names.map((n) => `<option value=\"${esc(n)}\">#${esc(n)}${byName.get(n)?.archived ? '（已归档）' : ''}</option>`).join('');",
            ),
            (
                "t.title = hidden ? 'Filters (active)' : 'Filters';",
                "t.title = hidden ? '筛选（已启用）' : '筛选';",
            ),
            (
                "play.setAttribute('aria-label', replay.playing ? 'Pause replay' : 'Play replay');",
                "play.setAttribute('aria-label', replay.playing ? '暂停回放' : '播放回放');",
            ),
            (
                "label.querySelector('.ov-label-text').textContent = plain ?\n"
                "      `overview · from the narrator's notes${reason && !prefs.plain ? ` · ${reason}` : ''}` : 'narrator\\'s page · AI-generated';",
                "label.querySelector('.ov-label-text').textContent = plain ?\n"
                "      `概览 · 提取自记录员笔记${reason && !prefs.plain ? ` · ${reason}` : ''}` : '记录员页面 · AI 生成';",
            ),
            ("label.textContent = 'Copy failed';", "label.textContent = '复制失败';"),
            ("setTimeout(() => { label.textContent = 'Copy'; }, 1200);", "setTimeout(() => { label.textContent = '复制'; }, 1200);"),
            # Core board, channels, feed, toast, graph, GIF, raw, narrator overview
            ("const tip = c.archived ? `#${c.name} is archived: this addresses nobody` : `Everyone in #${c.name}`;", "const tip = c.archived ? `#${c.name} 已归档：此提及不会通知任何人` : `#${c.name} 中的所有成员`;"),
            ("const tip = target ? `Go to #${seq} (${target.agent})` : `Go to #${seq}`;", "const tip = target ? `跳转到 #${seq}（${target.agent}）` : `跳转到 #${seq}`;"),
            ("toast(`${remote.name} runs on ${remote.owner?.label || 'another machine'}; open it there.`);", "toast(`${remote.name} 运行在 ${remote.owner?.label || '其他机器'} 上，请在对应机器中打开。`);"),
            ("if (req?.userAction) toast('Could not load earlier posts');", "if (req?.userAction) toast('无法加载更早的发言');"),
            ("else toast(`Post #${jumpSeq} was not found`);", "else toast(`未找到发言 #${jumpSeq}`);"),
            ("toast(`Post #${req.fromSeq} was not found`);", "toast(`未找到发言 #${req.fromSeq}`);"),
            ("$('swarm-title').textContent = s.title || 'Untitled swarm';", "$('swarm-title').textContent = s.title || '未命名集群';"),
            ("$('swarm-title').title = `${s.title || 'Untitled swarm'}\\nswarm ${s.id}\\n${s.dir || ''}`;", "$('swarm-title').title = `${s.title || '未命名集群'}\\nswarm ${s.id}\\n${s.dir || ''}`;"),
            ("${m.name === state.me ? ' (you)' : ''}", "${m.name === state.me ? '（你）' : ''}"),
            ("${hidden ? 'Hidden from the board; click to show' : 'Click to hide from the board'}", "${hidden ? '已从看板隐藏；点击显示' : '点击从看板隐藏'}"),
            ("const html = tab('', 'All', 'Posts in every channel')", "const html = tab('', '全部', '所有频道的发言')"),
            ("const tip = n === 'main' ? 'main: the whole swarm reads it' :\n        `${n}${c?.topic ? ` · ${c.topic}` : ''}${c?.created_by ? `\\ncreated by ${c.created_by}` : ''}${c?.archived ? '\\narchived' : ''}`;", "const tip = n === 'main' ? 'main：整个集群成员均可见' :\n        `${n}${c?.topic ? ` · ${c.topic}` : ''}${c?.created_by ? `\\n由 ${c.created_by} 创建` : ''}${c?.archived ? '\\n已归档' : ''}`;"),
            ("title=\"Posted in #${esc(ch)}; click to show only #${esc(ch)}\"", "title=\"发布于 #${esc(ch)}；点击仅查看 #${esc(ch)}\""),
            ('title="Not on the roster"', 'title="不在当前花名册中"'),
            ('<span class="msg-note">not on roster</span>', '<span class="msg-note">不在花名册中</span>'),
            ("more.textContent = open ? 'Show less' : 'Show more';", "more.textContent = open ? '收起' : '展开更多';"),
            (">${open ? 'Show less' : 'Show more'}</button>", ">${open ? '收起' : '展开更多'}</button>"),
            ("if (loading) return `Loading earlier posts… (${hiddenCount} older)`;", "if (loading) return `正在加载更早的发言…（还有 ${hiddenCount} 条更早）`;"),
            ("if (error) return `Retry loading ${plural(hiddenCount, 'earlier post')}`;", "if (error) return `重试加载 ${hiddenCount} 条更早的发言`;"),
            ("return `Show ${plural(Math.min(FEED_PAGE_SIZE, hiddenCount), 'earlier post')} (${hiddenCount} older)`;", "return `显示更早的 ${Math.min(FEED_PAGE_SIZE, hiddenCount)} 条发言（还有 ${hiddenCount} 条）`;"),
            ('data-testid="swarm-unread-divider">New</div>', 'data-testid="swarm-unread-divider">新消息</div>'),
            ('<div class="feed-empty-title">Searching earlier posts…</div>', '<div class="feed-empty-title">正在搜索更早的发言…</div>'),
            ('<div>Loading ${plural(state.messagesOffset, \'earlier post\')}.</div>', '<div>正在加载 ${state.messagesOffset} 条更早的发言。</div>'),
            ('<div class="feed-empty-title">No loaded posts match</div>', '<div class="feed-empty-title">已加载的发言中无匹配项</div>'),
            ('<div>${plural(state.messagesOffset, \'earlier post\')} could not be loaded.</div>', '<div>有 ${state.messagesOffset} 条更早的发言加载失败。</div>'),
            ('data-testid="swarm-load-earlier">Retry loading earlier posts</button>', 'data-testid="swarm-load-earlier">重试加载更早的发言</button>'),
            ('<div class="feed-empty-title">No posts match</div>', '<div class="feed-empty-title">无匹配发言</div>'),
            ('<div>Try a different search or member filter.</div>', '<div>请尝试更换搜索词或调整成员筛选条件。</div>'),
            ('data-testid="swarm-clear-filters">Clear filters</button>', 'data-testid="swarm-clear-filters">清除筛选</button>'),
            ('<div class="feed-empty-title">No posts yet</div>', '<div class="feed-empty-title">暂无发言</div>'),
            ('<div>Posts to the swarm board will appear here as members talk.</div>', '<div>成员开始交流后，集群看板上的发言将显示在此处。</div>'),
            ("><title>${esc(from)} → ${esc(to)}: ${e.direct} direct` +\n        `${e.viaAll ? `, ${e.viaAll} via @all` : ''}</title></path>", "><title>${esc(from)} → ${esc(to)}：${e.direct} 次直接提及` +\n        `${e.viaAll ? `，${e.viaAll} 次通过 @all` : ''}</title></path>"),
            ("${n.m.steps || 0} steps · ${n.m.posts} posts · ${n.m.unread} unread${ring ? ` · ${ring} unaddressed` : ''}", "${n.m.steps || 0} 步 · ${n.m.posts} 条发言 · ${n.m.unread} 条未读${ring ? ` · ${ring} 条未处理` : ''}"),
            ("'\\nClick to open conversation'", "'\\n点击打开会话'"),
            ("`${n.id} (not on the roster)`", "`${n.id}（不在花名册中）`"),
            ("img.alt = `${title} graph replay`;", "img.alt = `${title} 关系图回放`;"),
            ("const summary = `${plural(totalPosts, 'post')} · ${plural(memberCount, 'member')}` +", "const summary = `${totalPosts} 条发言 · ${memberCount} 位成员` +"),
            ("`Swarm start · ${plural(memberCount, 'member')}`", "`集群启动 · ${memberCount} 位成员`"),
            ("toast('Nothing to export yet.');", "toast('暂无可导出内容。');"),
            ("stepLabel: 'Overview',", "stepLabel: '概览',"),
            ("doc.title = `Exporting ${filename}…`;", "doc.title = `正在导出 ${filename}…`;"),
            ("doc.body.textContent = `Rendering ${filename}…`;", "doc.body.textContent = `正在渲染 ${filename}…`;"),
            ("toast(`Exported ${filename} (${metaSummary})`);", "toast(`已导出 ${filename}（${metaSummary}）`);"),
            ("link.textContent = `Download ${filename}`;", "link.textContent = `下载 ${filename}`;"),
            ("meta.textContent = `${plural(plan.length, 'frame')} · ${fmtBytes(bytes.length)}`;", "meta.textContent = `${plan.length} 帧 · ${fmtBytes(bytes.length)}`;"),
            ("const metaText = `${plural(plan.length, 'frame')} · ${fmtBytes(bytes.length)}`;", "const metaText = `${plan.length} 帧 · ${fmtBytes(bytes.length)}`;"),
            ("toast(`GIF ready (${metaSummary}) — right-click image to save.`);", "toast(`GIF 已就绪（${metaSummary}）— 右键图片即可保存。`);"),
            ("toast('Could not download GIF from embedded pane.');", "toast('无法从内嵌面板直接下载 GIF。');"),
            ("toast('Could not export GIF.');", "toast('无法导出 GIF。');"),
            ("${plural(lines, 'line')}", "${lines} 行"),
            ("const shown = text || (loading ? 'Loading…' : '(empty)');", "const shown = text || (loading ? '正在加载…' : '（空）');"),
            ("label: label || `Open ${m.name}`", "label: label || `打开 ${m.name}`"),
            ("if (s.narratorState === 'absent') return 'No narrator in this swarm. Ask the coordinator to add one.';", "if (s.narratorState === 'absent') return '当前集群暂无记录员，可请协调员添加一个。';"),
            ("return `The narrator (<b>${esc(n.name)}</b>) was stopped. Ask the coordinator to add a new one ` +\n          `(<code>${esc(nextNarratorName())}</code>).`;", "return `记录员（<b>${esc(n.name)}</b>）已停止。可请协调员添加新的记录员 ` +\n          `（<code>${esc(nextNarratorName())}</code>）。`;"),
            ("if (s.view?.jsonError === 'too_large') return 'The narrator\\'s view.json is over 64 KB, so it isn\\'t shown.';", "if (s.view?.jsonError === 'too_large') return '记录员的 view.json 超过 64 KB，暂不显示。';"),
            ("if (s.view?.jsonError === 'invalid') return 'The narrator\\'s view.json isn\\'t valid JSON yet.';", "if (s.view?.jsonError === 'invalid') return '记录员的 view.json 尚不是有效的 JSON。';"),
            ("return 'The narrator hasn\\'t published an overview yet.';", "return '记录员尚未发布概览。';"),
            ("? [`paused: ${n.reason === 'quota' ? 'quota' : 'error'}`, `The narrator's last step failed: ${n.detail}`]", "? [`已暂停：${n.reason === 'quota' ? '额度耗尽' : '出错'}`, `记录员上一步执行失败：${n.detail}`]"),
            ("${esc(`${plural(lag, 'post')} since the view was updated`)}", "${esc(`视图更新后新增了 ${lag} 条发言`)}"),
            ('>stale</span>', '>已滞后</span>'),
            ("title=\"${esc(`Narrator read up to #${read} of ${s.head}`)}\"", "title=\"${esc(`记录员已读至 #${read} / ${s.head}`)}\""),
            ("`read #${read}${updated ? ` · updated ${esc(updated)}` : ''}</span>`", "`已读 #${read}${updated ? ` · 更新于 ${esc(updated)}` : ''}</span>`"),
            ('<span class="ov-sys-text"><b>system:</b>', '<span class="ov-sys-text"><b>系统：</b>'),
            ('data-open="${esc(it.conversation_id)}">Open</button>', 'data-open="${esc(it.conversation_id)}">打开</button>'),
            ("'Showing the last good view.json; the current file is ' + (s.view.jsonError === 'too_large' ? 'over 64 KB.' : 'not valid JSON.')", "'当前显示的是上一份有效的 view.json；最新文件' + (s.view.jsonError === 'too_large' ? '超过 64 KB。' : '不是有效的 JSON。')"),
            ("`Last change: “${esc(ack.text)}”", "`上次修改：“${esc(ack.text)}”"),
            ("view?.htmlError === 'too_large' ? 'view.html is over 64 KB' : 'no view.html yet'", "view?.htmlError === 'too_large' ? 'view.html 超过 64 KB' : '暂无 view.html'"),
            ("return `the narrator's view failed (${frame.failed.reason})`;", "return `记录员视图加载失败（${frame.failed.reason}）`;"),
            ("if (!ov.bootstrap) return 'loading the narrator view';", "if (!ov.bootstrap) return '正在加载记录员视图';"),
            ("toast('That link isn\\'t allowed here.');", "toast('此处不允许打开该链接。');"),
            ("else toast(`Opening ${a.target}'s conversation needs the app.`);", "else toast(`需要在桌面客户端中才能打开 ${a.target} 的会话。`);"),
            ("else toast('Opening files needs the app.');", "else toast('需要在桌面客户端中才能打开文件。');"),
            ("toast(`${copied ? `Copied “${text.trim()}”. Paste it` : `Tell it “${text.trim()} …”`} to the coordinator on ${remote.owner?.label || 'its machine'}.`);", "toast(`${copied ? `已复制“${text.trim()}”，请粘贴` : `请转告“${text.trim()} …”`}给 ${remote.owner?.label || '对应机器'} 上的协调员。`);"),
            ("toast(copied ? `Copied “${text.trim()}”. Paste it to the coordinator and say what you want changed.` :\n      `Tell the coordinator: “${text.trim()} …”`);", "toast(copied ? `已复制“${text.trim()}”，请粘贴给协调员并说明您希望做的调整。` :\n      `请告知协调员：“${text.trim()} …”`);"),
            ("f.setAttribute('title', 'Narrator view (AI-generated)');", "f.setAttribute('title', '记录员视图（AI 生成）');"),
            ("frameFail('it navigated away');", "frameFail('视图发生了跳转');"),
            ("frameFail(`no ${what} within ${WATCHDOG_MS / 1000}s`)", "frameFail(`${WATCHDOG_MS / 1000} 秒内未收到 ${what}`)"),
            ("toast('Click a link in the view to open it.')", "toast('请点击视图中的链接以打开。')"),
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
        "活跃中",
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
            ("const waitOn = n => `Waiting on @${n}`;", "const waitOn = n => `等待 @${n} 响应`;"),
            ("const liveTip = live => `${live.kind==='thinking' ? 'Thinking' : 'Latest action'}: ${live.text}`;", "const liveTip = live => `${live.kind==='thinking' ? '思考中' : '最近动作'}：${live.text}`;"),
            ('title="${esc(lbl)} done"', 'title="已完成 ${esc(lbl)}"'),
            ("if(stuck > 0) out.push(`<span class=\"o2-pchip bad\"><i></i>${stuck} stuck</span>`);", "if(stuck > 0) out.push(`<span class=\"o2-pchip bad\"><i></i>${stuck} 项卡滞</span>`);"),
            (
                "const LABEL = {needs:ui('needs'), stuck:ui('stuck'), running:'Moving', queued:'Not started', done:'Done'};",
                "const LABEL = {needs:ui('needs'), stuck:ui('stuck'), running:'推进中', queued:'未开始', done:'已完成'};",
            ),
            ("if(openAsks > 0) chips.push(`<span class=\"o2-pchip warn\"><i></i>${openAsks} need${openAsks===1?'s':''} you</span>`);", "if(openAsks > 0) chips.push(`<span class=\"o2-pchip warn\"><i></i>${openAsks} 项需您处理</span>`);"),
            # Fixed rule #3 for v2.42.0 (includes tot.stopped)
            (
                '<span class="o2-progt"><b>${tot.done} of ${totalCount}</b> tasks done${tot.stopped ? ` · ${tot.stopped} stopped` : \'\'}</span>',
                '<span class="o2-progt">已完成 <b>${tot.done} / ${totalCount}</b> 项任务${tot.stopped ? ` · ${tot.stopped} 项已停止` : \'\'}</span>',
            ),
            # Reel card & lightbox + regression bug fix at hive.js:766-767
            ("${state.o2reelCmp ? 'Hide compare' : ui('compare')}", "${state.o2reelCmp ? '隐藏对比' : ui('compare')}"),
            ('aria-label="Compare then and now"', 'aria-label="对比历史与当前"'),
            ('aria-label="Scrub through progress"', 'aria-label="拖动查看进度演变"'),
            (
                "r.querySelector('.o2-rmeta').textContent = r.querySelector('.o2-rmeta').textContent.replace(/^\\d+/, f.done);",
                "r.querySelector('.o2-rmeta').textContent = `已完成 ${f.done} / ${f.total} 项任务`;",
            ),
            (
                "r.querySelector('.o2-rtag').textContent = i === F.length - 1 ? 'Now' : `${i + 1} / ${F.length}`;",
                "r.querySelector('.o2-rtag').textContent = i === F.length - 1 ? '当前' : `${i + 1} / ${F.length}`;",
            ),
            ("cmp.textContent = on ? 'Hide compare' : 'Compare with now';", "cmp.textContent = on ? '隐藏对比' : '与当前对比';"),
            ('aria-label="Close">\\u2715</button>', 'aria-label="关闭">\\u2715</button>'),
            ('aria-label="Previous">\\u2039</button>', 'aria-label="上一帧">\\u2039</button>'),
            ('aria-label="Next">\\u203a</button>', 'aria-label="下一帧">\\u203a</button>'),
            ('aria-label="Frames">', 'aria-label="关键帧列表">'),
            ("title: TM.threads.length ? 'Other' : 'Tasks'", "title: TM.threads.length ? '其他' : '任务'"),
            (
                "const labelOf = r => r.state==='done' && r.n.stopped ? `${r.n.stopped} stopped` : r.state!=='waiting' ? LABEL[r.state] : r.waiters.size===1 ? waitOn([...r.waiters][0]) : r.waiters.size>1 ? `Waiting on ${r.waiters.size}` : 'Waiting';",
                "const labelOf = r => r.state==='done' && r.n.stopped ? `${r.n.stopped} 项已停止` : r.state!=='waiting' ? LABEL[r.state] : r.waiters.size===1 ? waitOn([...r.waiters][0]) : r.waiters.size>1 ? `等待 ${r.waiters.size} 方响应` : '等待中';",
            ),
            # sourceChip & stallBanner & memberTags
            ("const label = src.label || 'Remote';", "const label = src.label || '远端';"),
            (
                "const text = {live:`${label} · ${owners.length} machine${owners.length===1?'':'s'}`, stale:`${label} · reconnecting`, connecting:`${label} · connecting`, error:`${label} · unavailable`}[src.state] || label;",
                "const text = {live:`${label} · ${owners.length} 台机器`, stale:`${label} · 重连中`, connecting:`${label} · 连接中`, error:`${label} · 不可用`}[src.state] || label;",
            ),
            (
                "const tip = [`Shared ${label} board ${src.swarm_id||''}`, src.db||'', ...owners.map(o=>o&&o.label?String(o.label):''), src.error?`Error: ${src.error}`:''].filter(Boolean).join('\\n');",
                "const tip = [`共享 ${label} 看板 ${src.swarm_id||''}`, src.db||'', ...owners.map(o=>o&&o.label?String(o.label):''), src.error?`错误：${src.error}`:''].filter(Boolean).join('\\n');",
            ),
            ('<b>Swarm stalled — no agents working</b>', '<b>集群已停滞 — 暂无智能体在运行</b>'),
            ("title=\"${esc(`Go to #${s.seq} on the Board`)}\"", "title=\"${esc(`在看板中跳转到 #${s.seq}`)}\""),
            (
                "const agoText = ms => { const m=Math.round(ms/60000); if(m<1) return 'seen just now'; if(m<60) return `last seen ${m}m ago`; const hr=Math.round(m/60); return hr<48 ? `last seen ${hr}h ago` : `last seen ${Math.round(hr/24)}d ago`; };",
                "const agoText = ms => { const m=Math.round(ms/60000); if(m<1) return '刚刚在线'; if(m<60) return `${m} 分钟前在线`; const hr=Math.round(m/60); return hr<48 ? `${hr} 小时前在线` : `${Math.round(hr/24)} 天前在线`; };",
            ),
            ("title=\"${esc(`Runs on ${x.owner.label}`)}\"", "title=\"${esc(`运行在 ${x.owner.label}`)}\""),
            ("chans.includes('*') ? 'all channels' : chans.map(c=>'#'+c).join(' ')", "chans.includes('*') ? '所有频道' : chans.map(c=>'#'+c).join(' ')"),
            # Members view
            ('placeholder="Search members" aria-label="Search members"', 'placeholder="搜索成员" aria-label="搜索成员"'),
            ("else if(x.posts) metaParts.push(x.posts + (x.posts===1?' post':' posts'));", "else if(x.posts) metaParts.push(x.posts + ' 条发言');"),
            ("statTag = `<span class=\"o2-mstat bad\">${x.issue.kind==='stuck' ? 'Stuck' : 'Error'}</span>`;", "statTag = `<span class=\"o2-mstat bad\">${x.issue.kind==='stuck' ? '卡滞' : '出错'}</span>`;"),
            ("<span>Retired</span>", "<span>已离队</span>"),
            ("${groupHtml('Active', activeWorkers)}", "${groupHtml('活跃中', activeWorkers)}"),
            ("${groupHtml(sc.finished ? 'Team' : 'Standing by', standbyWorkers)}", "${groupHtml(sc.finished ? '集群团队' : '待命中', standbyWorkers)}"),
            # Onboarding empty view
            ('<h2 class="o2-onb-h">Your swarm is starting</h2>', '<h2 class="o2-onb-h">智能体集群正在启动</h2>'),
            ("<div><b>One goal</b><span>The coordinator splits it into tasks.</span></div>", "<div><b>一个目标</b><span>由协调员拆分为具体任务。</span></div>"),
            ("<div><b>Many workers</b><span>Each takes a task, and they run in parallel.</span></div>", "<div><b>多名成员</b><span>各自领任务并并行协作推进。</span></div>"),
            ("<div><b>One board</b><span>Updates land here. You step in only when asked.</span></div>", "<div><b>一张看板</b><span>进展实时汇总于此，仅在需要时请您介入。</span></div>"),
            ("shimmerHtml('Waiting for the first update')", "shimmerHtml('正在等待首条进展更新')"),
            ('title="All workers" data-o2who=""><span class="o2-tile sm all bees">${swarmArt}</span><span>All</span>', 'title="全部成员" data-o2who=""><span class="o2-tile sm all bees">${swarmArt}</span><span>全部</span>'),
            ('aria-label="Filter by worker"', 'aria-label="按成员筛选"'),
            # Error/system strings
            ("title: s.kind==='quota'?`@${s.member} ran out of quota`:s.kind==='stuck'?`@${s.member} looks stuck`:`@${s.member} hit an error`", "title: s.kind==='quota'?`@${s.member} 额度已耗尽`:s.kind==='stuck'?`@${s.member} 似乎已卡滞`:`@${s.member} 遇到错误`"),
            (": (lp ? stripLead(lp.x) : 'No posts yet');", ": (lp ? stripLead(lp.x) : '暂无发言');"),
            ("const trouble = m.failure ? (m.failure.kind==='quota' ? 'Out of quota' : `Error: ${m.failure.text}`) : stuck.has(m.name) ? 'Stuck: no recent progress' : '';", "const trouble = m.failure ? (m.failure.kind==='quota' ? '额度耗尽' : `错误：${m.failure.text}`) : stuck.has(m.name) ? '卡滞：近期无进展' : '';"),
            ("title: n==='coordinator' ? 'Coordinator' :", "title: n==='coordinator' ? '协调员' :"),
            ("title:'Coordinator', model:'', status:'parked'", "title:'协调员', model:'', status:'parked'"),
            ("title:m.role||'role'", "title:m.role||'角色'"),
            ("why:'The coordinator asked. Answer it in its chat.'", "why:'协调员向您发起了询问，请在对应对话中回复。'"),
            ("return { title: snap.title||'Untitled swarm',", "return { title: snap.title||'未命名集群',"),
            ("{label: finished?'Done':'In progress', index:1, total:1}", "{label: finished?'已完成':'进行中', index:1, total:1}"),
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
            # Fixed rule #16 for v2.42.0 (includes Stopped)
            (
                "      [['Working', n => hs.st[n].st === 'working'], ['Waiting', n => ['wait', 'issue'].includes(hs.st[n].st)],\n"
                "       ['Resting', n => hs.st[n].st === 'idle'], ['Stopped', stopped], ['Done', settled]].forEach(([title, pick]) => {\n"
                "        const bees = workers.filter(pick); if (bees.length) cells.push({id: '_' + title, title, bees, total: bees.length, done: title === 'Done' ? bees.length : 0, count: bees.length}); });",
                "      [['Working', '工作中', n => hs.st[n].st === 'working'], ['Waiting', '等待中', n => ['wait', 'issue'].includes(hs.st[n].st)],\n"
                "       ['Resting', '空闲待命', n => hs.st[n].st === 'idle'], ['Stopped', '已停止', stopped], ['Done', '已完成', settled]].forEach(([key, title, pick]) => {\n"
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
        "集群团队",
    ),
    (
        "narrator_bootstrap.js",
        (
            ("btn.title = 'Give feedback on this item';", "btn.title = '针对此条目提供反馈';"),
            ("btn.setAttribute('aria-label', 'Give feedback on this item');", "btn.setAttribute('aria-label', '针对此条目提供反馈');"),
        ),
        True,
        "针对此条目提供反馈",
    ),
    (
        "main.mjs",
        (
            ("swarm_wait: 'Waiting for posts',", "swarm_wait: '正在等待新发言',"),
            ("read_board: 'Reading the board',", "read_board: '正在读取看板',"),
            ("post_message: 'Posting to the board',", "post_message: '正在发布发言',"),
            ("const verb = { read_file: 'Read', write_file: 'Write', edit_file: 'Edit' }[name];", "const verb = { read_file: '读取', write_file: '写入', edit_file: '编辑' }[name];"),
            ("return oneLine(`Search ${unquote(args.Query)}`);", "return oneLine(`搜索 ${unquote(args.Query)}`);"),
            ("const text = last.error || (modelError ? 'model error' : 'step failed');", "const text = last.error || (modelError ? '模型错误' : '步骤失败');"),
            ("text: `${m.name}: last step failed (${m.failure.kind === 'quota' ? 'quota' : 'error'})`,", "text: `${m.name}：上一步执行失败（${m.failure.kind === 'quota' ? '额度耗尽' : '错误'}）`,"),
            ("text: `${m.name}: no progress, and not waiting on the board`,", "text: `${m.name}：无新进展，且未在看板等待`,"),
            ("w.error = why?.code === 'ENOENT' ? `board CLI not found (${swarmCLI()})${REMOTE.cliEnv ? `; set ${REMOTE.cliEnv}` : ''}` :\n      tail || (why ? String(why.message || why) : 'swarm watcher exited');", "w.error = why?.code === 'ENOENT' ? `未找到看板 CLI（${swarmCLI()}）${REMOTE.cliEnv ? `；请设置 ${REMOTE.cliEnv}` : ''}` :\n      tail || (why ? String(why.message || why) : '集群监听器已退出');"),
            ("new Error(`swarm watcher exited (${signal || code})`)", "new Error(`集群监听器已退出（${signal || code}）`)"),
            ("const notFound = () => new Response('not found', { status: 404 });", "const notFound = () => new Response('未找到', { status: 404 });"),
        ),
        True,
        "正在等待新发言",
    ),
    (
        "sidecar.json",
        (
            ('"description": "Live view of the native swarm board, roster and @mention graph for the current conversation\'s swarm.",', '"description": "当前会话原生智能体集群的实时协作看板、成员名册与 @提及关系图。",'),
        ),
        True,
        "实时协作看板",
    ),
    (
        "../../plugin.json",
        (
            ('"description": "Unlock the power of agent swarms.",', '"description": "释放智能体集群的多智能体协作能力。",'),
        ),
        True,
        "释放智能体集群",
    ),
)

UTILS_INJECT_CODE = (
    "const _fs = require('fs');\n"
    "const _path = require('path');\n"
    "const _vm = require('vm');\n"
    "let _cachedAntigravityI18nScript = null;\n"
    "let _cachedRunnerCode = null;\n"
    "let _lastI18nMtime = 0;\n"
    "let _lastDataMtime = 0;\n"
    "let _lastRunnerMtime = 0;\n"
    "let _menuDictCache = null;\n"
    "const _boundWebContents = new WeakSet();\n"
    "const _injectedFrameState = new WeakMap();\n"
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
    "const _getOptionalActiveLsPort = () => {\n"
    "    try {\n"
    "        const ab = require('./authBootstrap');\n"
    "        if (ab && typeof ab.getActiveLsPort === 'function') return ab.getActiveLsPort() || 0;\n"
    "    } catch(e) {}\n"
    "    return 0;\n"
    "};\n"
    "const _isRemoteWc = (wc) => {\n"
    "    if (!wc || wc.isDestroyed?.()) return false;\n"
    "    try {\n"
    "        const wb = require('./remote/windowBackends');\n"
    "        if (wb && typeof wb.remoteBackendOf === 'function' && wb.remoteBackendOf(wc)) return true;\n"
    "    } catch(e) {}\n"
    "    try {\n"
    "        const rws = require('./remote/remoteWindowSecurity');\n"
    "        if (rws && typeof rws.isRemoteContents === 'function' && rws.isRemoteContents(wc)) return true;\n"
    "    } catch(e) {}\n"
    "    return false;\n"
    "};\n"
    "const isAllowedI18nUrl = (url, wc = null) => {\n"
    "    if (typeof url !== 'string' || !url || isSplashUrl(url)) return false;\n"
    "    if (/^(?:about:|devtools:|chrome:|chrome-extension:|data:|blob:|javascript:)/i.test(url)) return false;\n"
    "    let parsed;\n"
    "    try { parsed = new URL(url); } catch(e) { return false; }\n"
    "    if (parsed.protocol === 'plugin:') return true;\n"
    "    if (parsed.protocol === 'agy-mcp-app:') return parsed.hostname.startsWith('a-');\n"
    "    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return false;\n"
    "    if (parsed.pathname === '/auth/callback') return false;\n"
    "    const devUrl = typeof process !== 'undefined' && process.env ? process.env.DEV_URL : '';\n"
    "    if (devUrl) {\n"
    "        try { if (parsed.origin === new URL(devUrl).origin) return true; } catch(e) {}\n"
    "    }\n"
    "    const isLoopback = parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost';\n"
    "    if (!isLoopback) return false;\n"
    "    if (_isRemoteWc(wc)) {\n"
    "        if (!parsed.port) return false;\n"
    "        try {\n"
    "            const ownerUrl = wc && typeof wc.getURL === 'function' ? wc.getURL() : '';\n"
    "            return Boolean(ownerUrl) && parsed.origin === new URL(ownerUrl).origin;\n"
    "        } catch(e) { return false; }\n"
    "    }\n"
    "    const activePort = _getOptionalActiveLsPort();\n"
    "    if (activePort > 0) return parsed.port === String(activePort);\n"
    "    return true;\n"
    "};\n"
    "const isExcludedWebContents = (wc) => {\n"
    "    if (!wc || wc.isDestroyed?.()) return true;\n"
    "    const ses = wc.session;\n"
    "    if (ses) {\n"
    "        try {\n"
    "            const sj = require('./scriptJail');\n"
    "            if (sj && typeof sj.isScriptJailSession === 'function' && sj.isScriptJailSession(ses)) return true;\n"
    "        } catch(e) {}\n"
    "        try {\n"
    "            const cw = require('./browserStream/captureWindow');\n"
    "            if (cw && typeof cw.isBrowserStreamSession === 'function' && cw.isBrowserStreamSession(ses)) return true;\n"
    "        } catch(e) {}\n"
    "    }\n"
    "    if (typeof wc.id === 'number') {\n"
    "        try {\n"
    "            const reg = require('./wcvBrowserRegistry');\n"
    "            if (reg?.wcvBrowserRegistry && typeof reg.wcvBrowserRegistry.isRegisteredWcv === 'function' && reg.wcvBrowserRegistry.isRegisteredWcv(wc.id)) return true;\n"
    "        } catch(e) {}\n"
    "    }\n"
    "    return false;\n"
    "};\n"
    "const validateRunnerSyntax = (runnerCode) => {\n"
    "    if (typeof runnerCode !== 'string' || !runnerCode.trim()) return false;\n"
    "    try {\n"
    "        new _vm.Script('(function(){\\n' + runnerCode + '\\n})();');\n"
    "        return true;\n"
    "    } catch(e) {\n"
    "        console.warn('[Antigravity i18n] Runner syntax validation failed; keeping previous instance:', e?.message || e);\n"
    "        return false;\n"
    "    }\n"
    "};\n"
    "const buildLightReloadPayload = (dataObj) => {\n"
    "    return '(function(){\\n' +\n"
    "        '    try {\\n' +\n"
    "        '        if (!window.__antigravity_i18n_runner_active) return false;\\n' +\n"
    "        '        var d = ' + JSON.stringify(dataObj) + ';\\n' +\n"
    "        '        window.__ANTIGRAVITY_I18N_DATA__ = d;\\n' +\n"
    "        '        if (typeof window.__antigravity_reload_i18n === \"function\") {\\n' +\n"
    "        '            window.__antigravity_reload_i18n(d); return true;\\n' +\n"
    "        '        }\\n' +\n"
    "        '        if (window.__antigravity_live_i18n_instance && typeof window.__antigravity_live_i18n_instance.reload === \"function\") {\\n' +\n"
    "        '            window.__antigravity_live_i18n_instance.reload(d); return true;\\n' +\n"
    "        '        }\\n' +\n"
    "        '        if (typeof window.__antigravity_translateWholePage === \"function\") {\\n' +\n"
    "        '            window.__antigravity_translateWholePage(); return true;\\n' +\n"
    "        '        }\\n' +\n"
    "        '        return false;\\n' +\n"
    "        '    } catch(e) {\\n' +\n"
    "        '        console.error(\"[Antigravity i18n Light-Reload Error]\", e);\\n' +\n"
    "        '        return false;\\n' +\n"
    "        '    }\\n' +\n"
    "        '})();';\n"
    "};\n"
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
    "        '                window.__antigravity_enable_miss_sampler = function(on) {\\n' +\n"
    "        '                    return (_liveInst && typeof _liveInst.enableMissSampler === \"function\") ? _liveInst.enableMissSampler(on) : false;\\n' +\n"
    "        '                };\\n' +\n"
    "        '                window.__antigravity_dump_missed = function() {\\n' +\n"
    "        '                    return (_liveInst && typeof _liveInst.dumpMissed === \"function\") ? _liveInst.dumpMissed() : [];\\n' +\n"
    "        '                };\\n' +\n"
    "        '                window.__antigravity_clear_missed = function() {\\n' +\n"
    "        '                    if (_liveInst && typeof _liveInst.clearMissed === \"function\") _liveInst.clearMissed();\\n' +\n"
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
    "                exact: Object.assign(Object.create(null), dict.exact || {}),\n"
    "                reverseMap: Object.assign(Object.create(null), dict.reverse_map || {}),\n"
    "                regexRules: (dict.regex_rules || []).map(r => {\n"
    "                    try {\n"
    "                        const safeFlags = (typeof r.flags === 'string' && r.flags.includes('i')) ? 'i' : '';\n"
    "                        return { re: new RegExp(r.pattern, safeFlags), rep: r.replacement };\n"
    "                    } catch(e) { return null; }\n"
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
    "const getI18nMtimes = (targetData, targetRunner) => {\n"
    "    let dataMtime = 0;\n"
    "    let runnerMtime = 0;\n"
    "    try { if (targetData && _fs.existsSync(targetData)) dataMtime = _fs.statSync(targetData).mtimeMs; } catch (e) {}\n"
    "    try { if (targetRunner && _fs.existsSync(targetRunner)) runnerMtime = _fs.statSync(targetRunner).mtimeMs; } catch (e) {}\n"
    "    return { dataMtime, runnerMtime, maxMtime: Math.max(dataMtime, runnerMtime) };\n"
    "};\n"
    "const getCurrentI18nMtime = (targetData, targetRunner) => getI18nMtimes(targetData, targetRunner).maxMtime;\n"
    "const getAntigravityI18nScript = (forceReload = false) => {\n"
    "    try {\n"
    "        const { targetData, targetRunner } = resolveI18nPaths();\n"
    "        const { dataMtime, runnerMtime, maxMtime } = getI18nMtimes(targetData, targetRunner);\n"
    "        if (dataMtime > 0 && runnerMtime > 0) {\n"
    "            if (!forceReload && _cachedAntigravityI18nScript && _lastI18nMtime === maxMtime && _lastDataMtime === dataMtime && _lastRunnerMtime === runnerMtime) {\n"
    "                return _cachedAntigravityI18nScript;\n"
    "            }\n"
    "            const needRunner = forceReload || !_cachedRunnerCode || _lastRunnerMtime !== runnerMtime;\n"
    "            const nextRunner = needRunner ? _fs.readFileSync(targetRunner, 'utf-8') : _cachedRunnerCode;\n"
    "            if (needRunner && !validateRunnerSyntax(nextRunner)) {\n"
    "                return _cachedAntigravityI18nScript;\n"
    "            }\n"
    "            const dataObj = JSON.parse(_fs.readFileSync(targetData, 'utf-8'));\n"
    "            _cachedRunnerCode = nextRunner;\n"
    "            _cachedAntigravityI18nScript = buildRunnerPayload(dataObj, nextRunner);\n"
    "            _lastDataMtime = dataMtime;\n"
    "            _lastRunnerMtime = runnerMtime;\n"
    "            _lastI18nMtime = maxMtime;\n"
    "            return _cachedAntigravityI18nScript;\n"
    "        }\n"
    "    } catch (e) {\n"
    "        console.error('[Antigravity i18n] Pre-cache error:', e);\n"
    "    }\n"
    "    return _cachedAntigravityI18nScript;\n"
    "};\n"
    "const resolveTargetWebContents = (target) => {\n"
    "    let wc = target?.webContents ? target.webContents : target;\n"
    "    if (wc && typeof wc.executeJavaScript !== 'function' && typeof getHubWebContents === 'function') {\n"
    "        wc = getHubWebContents(wc);\n"
    "    }\n"
    "    if (!wc || typeof wc.executeJavaScript !== 'function' || wc.isDestroyed?.() || isExcludedWebContents(wc)) return null;\n"
    "    return wc;\n"
    "};\n"
    "const getAllowlistedFrames = (wc) => {\n"
    "    if (!wc || wc.isDestroyed?.() || isExcludedWebContents(wc)) return [];\n"
    "    const rawFrames = Array.isArray(wc.mainFrame?.framesInSubtree) && wc.mainFrame.framesInSubtree.length > 0\n"
    "        ? wc.mainFrame.framesInSubtree\n"
    "        : [wc.mainFrame || wc];\n"
    "    const out = [];\n"
    "    for (let i = 0; i < rawFrames.length; i++) {\n"
    "        const f = rawFrames[i];\n"
    "        if (!f || f.isDestroyed?.() || typeof f.executeJavaScript !== 'function') continue;\n"
    "        const fUrl = (typeof f.url === 'string' && f.url) ? f.url : ((f === wc.mainFrame || f === wc) && wc.getURL ? wc.getURL() : '');\n"
    "        if (isAllowedI18nUrl(fUrl, wc)) out.push({ frame: f, url: fUrl });\n"
    "    }\n"
    "    return out;\n"
    "};\n"
    "const resolveFrameFromIds = (wc, isMainFrame, frameProcessId, frameRoutingId) => {\n"
    "    try {\n"
    "        const electron = require('electron');\n"
    "        if (typeof frameProcessId === 'number' && typeof frameRoutingId === 'number' && electron?.webFrameMain?.fromId) {\n"
    "            const f = electron.webFrameMain.fromId(frameProcessId, frameRoutingId);\n"
    "            if (f && !f.isDestroyed?.()) return f;\n"
    "        }\n"
    "    } catch(e) {}\n"
    "    return isMainFrame === false ? null : (wc?.mainFrame || wc || null);\n"
    "};\n"
    "const injectFrameI18n = (frame, wc, force = false) => {\n"
    "    try {\n"
    "        if (!frame || frame.isDestroyed?.() || typeof frame.executeJavaScript !== 'function') return false;\n"
    "        if (wc && isExcludedWebContents(wc)) return false;\n"
    "        const url = (typeof frame.url === 'string' && frame.url) ? frame.url : ((wc && (frame === wc.mainFrame || frame === wc) && wc.getURL) ? wc.getURL() : '');\n"
    "        if (!isAllowedI18nUrl(url, wc)) return false;\n"
    "        const script = getAntigravityI18nScript(force);\n"
    "        if (!script) return false;\n"
    "        const prev = _injectedFrameState.get(frame);\n"
    "        if (!force && prev && prev.url === url && prev.mtime === _lastI18nMtime) return false;\n"
    "        _injectedFrameState.set(frame, { url, mtime: _lastI18nMtime });\n"
    "        frame.executeJavaScript(script).catch(() => {\n"
    "            if (_injectedFrameState.get(frame)?.mtime === _lastI18nMtime) _injectedFrameState.delete(frame);\n"
    "        });\n"
    "        return true;\n"
    "    } catch (e) {\n"
    "        console.error('[Antigravity i18n] Frame injection error:', e);\n"
    "        return false;\n"
    "    }\n"
    "};\n"
    "const injectAntigravityI18n = (target, force = false) => {\n"
    "    try {\n"
    "        const wc = resolveTargetWebContents(target);\n"
    "        if (!wc) return;\n"
    "        const frames = getAllowlistedFrames(wc);\n"
    "        for (let i = 0; i < frames.length; i++) {\n"
    "            injectFrameI18n(frames[i].frame, wc, force);\n"
    "        }\n"
    "    } catch (e) {\n"
    "        console.error('[Antigravity i18n] Injection error:', e);\n"
    "    }\n"
    "};\n"
    "const refreshAntigravityI18nIfReady = (target, wcOverride = null) => {\n"
    "    try {\n"
    "        const wc = wcOverride ? resolveTargetWebContents(wcOverride) : resolveTargetWebContents(target);\n"
    "        if (!wc) return;\n"
    "        const frame = wcOverride ? target : (wc.mainFrame || wc);\n"
    "        if (!frame || frame.isDestroyed?.() || typeof frame.executeJavaScript !== 'function') return;\n"
    "        const url = (typeof frame.url === 'string' && frame.url) ? frame.url : ((frame === wc.mainFrame || frame === wc) && wc.getURL ? wc.getURL() : '');\n"
    "        if (!isAllowedI18nUrl(url, wc)) return;\n"
    "        const { targetData, targetRunner } = resolveI18nPaths();\n"
    "        const { dataMtime, runnerMtime } = getI18nMtimes(targetData, targetRunner);\n"
    "        if (!_cachedAntigravityI18nScript || (dataMtime > 0 && _lastDataMtime !== dataMtime) || (runnerMtime > 0 && _lastRunnerMtime !== runnerMtime)) {\n"
    "            injectFrameI18n(frame, wc, false);\n"
    "            return;\n"
    "        }\n"
    "        const script = _cachedAntigravityI18nScript;\n"
    "        const mtimeSnap = _lastI18nMtime;\n"
    "        frame.executeJavaScript('(function(){if(window.__antigravity_i18n_runner_active&&typeof window.__antigravity_translateWholePage===\"function\"){window.__antigravity_translateWholePage();return true;}return false;})()')\n"
    "            .then((ok) => {\n"
    "                if (!ok && !frame.isDestroyed?.()) {\n"
    "                    _injectedFrameState.set(frame, { url, mtime: mtimeSnap });\n"
    "                    frame.executeJavaScript(script).catch(() => { _injectedFrameState.delete(frame); });\n"
    "                }\n"
    "            })\n"
    "            .catch(() => {});\n"
    "    } catch (e) {\n"
    "        console.error('[Antigravity i18n] In-page refresh error:', e);\n"
    "    }\n"
    "};\n"
    "const bindWebContentsI18n = (wc) => {\n"
    "    if (!wc || typeof wc.on !== 'function' || _boundWebContents.has(wc) || isExcludedWebContents(wc)) return;\n"
    "    _boundWebContents.add(wc);\n"
    "    wc.on('did-frame-navigate', (_event, _url, _httpCode, _httpText, isMainFrame, frameProcessId, frameRoutingId) => {\n"
    "        const frame = resolveFrameFromIds(wc, isMainFrame, frameProcessId, frameRoutingId);\n"
    "        if (frame) _injectedFrameState.delete(frame);\n"
    "    });\n"
    "    wc.on('did-frame-finish-load', (_event, isMainFrame, frameProcessId, frameRoutingId) => {\n"
    "        const frame = resolveFrameFromIds(wc, isMainFrame, frameProcessId, frameRoutingId);\n"
    "        if (frame) injectFrameI18n(frame, wc, false);\n"
    "    });\n"
    "    wc.on('dom-ready', () => injectAntigravityI18n(wc, false));\n"
    "    wc.on('did-finish-load', () => injectAntigravityI18n(wc, false));\n"
    "    wc.on('did-navigate-in-page', (_event, _url, isMainFrame, frameProcessId, frameRoutingId) => {\n"
    "        const frame = resolveFrameFromIds(wc, isMainFrame, frameProcessId, frameRoutingId);\n"
    "        if (frame) refreshAntigravityI18nIfReady(frame, wc);\n"
    "    });\n"
    "};\n"
    "let _hotReloadDebounceTimer = null;\n"
    "const setupLiveWatch = () => {\n"
    "    try {\n"
    "        const resDir = getPhysicalResourcesPath();\n"
    "        if (!resDir || !_fs.existsSync(resDir)) return;\n"
    "        refreshMenuDictCache();\n"
    "        const broadcastNewData = (attempt = 1) => {\n"
    "            try {\n"
    "                const { targetData, liveData, liveRunner, targetRunner } = resolveI18nPaths();\n"
    "                if (!liveData || (!_fs.existsSync(liveData) && !_fs.existsSync(liveRunner))) return;\n"
    "                const { dataMtime, runnerMtime, maxMtime } = getI18nMtimes(targetData, targetRunner);\n"
    "                const dict = refreshMenuDictCache();\n"
    "                if (!dict || !dict.exact || Object.keys(dict.exact).length < 100) {\n"
    "                    throw new Error('Validation failed');\n"
    "                }\n"
    "                const runnerChanged = !_cachedRunnerCode || (runnerMtime > 0 && runnerMtime !== _lastRunnerMtime);\n"
    "                let runnerCode = _cachedRunnerCode || '';\n"
    "                if (runnerChanged) {\n"
    "                    if (!_fs.existsSync(targetRunner)) throw new Error('Runner missing');\n"
    "                    const candidate = _fs.readFileSync(targetRunner, 'utf-8');\n"
    "                    if (!validateRunnerSyntax(candidate)) throw new Error('Runner syntax invalid');\n"
    "                    runnerCode = candidate;\n"
    "                }\n"
    "                try {\n"
    "                    const menuMod = require('./menu');\n"
    "                    if (menuMod && typeof menuMod.refreshApplicationMenu === 'function') menuMod.refreshApplicationMenu(dict);\n"
    "                } catch(e) {}\n"
    "                try {\n"
    "                    const trayMod = require('./tray');\n"
    "                    if (trayMod && typeof trayMod.refreshTrayMenu === 'function') trayMod.refreshTrayMenu(dict);\n"
    "                } catch(e) {}\n"
    "                const fullPayload = buildRunnerPayload(dict, runnerCode, '[Antigravity i18n Hot-Reload Error]');\n"
    "                const lightPayload = runnerChanged ? null : buildLightReloadPayload(dict);\n"
    "                _cachedRunnerCode = runnerCode;\n"
    "                _cachedAntigravityI18nScript = fullPayload;\n"
    "                if (dataMtime > 0) _lastDataMtime = dataMtime;\n"
    "                if (runnerMtime > 0) _lastRunnerMtime = runnerMtime;\n"
    "                if (maxMtime > 0) _lastI18nMtime = maxMtime;\n"
    "                const electron = require('electron');\n"
    "                const allWcs = electron.webContents ? electron.webContents.getAllWebContents() : [];\n"
    "                let broadcastCount = 0;\n"
    "                allWcs.forEach(wc => {\n"
    "                    try {\n"
    "                        const frames = getAllowlistedFrames(wc);\n"
    "                        for (let i = 0; i < frames.length; i++) {\n"
    "                            const { frame, url } = frames[i];\n"
    "                            if (lightPayload) {\n"
    "                                frame.executeJavaScript(lightPayload)\n"
    "                                    .then((ok) => {\n"
    "                                        _injectedFrameState.set(frame, { url, mtime: _lastI18nMtime });\n"
    "                                        if (!ok && !frame.isDestroyed?.()) {\n"
    "                                            frame.executeJavaScript(fullPayload).catch(() => { _injectedFrameState.delete(frame); });\n"
    "                                        }\n"
    "                                    })\n"
    "                                    .catch(() => {});\n"
    "                            } else {\n"
    "                                _injectedFrameState.set(frame, { url, mtime: _lastI18nMtime });\n"
    "                                frame.executeJavaScript(fullPayload).catch(() => { _injectedFrameState.delete(frame); });\n"
    "                            }\n"
    "                            broadcastCount++;\n"
    "                        }\n"
    "                    } catch(e) {}\n"
    "                });\n"
    "                console.log('[Antigravity i18n] Hot-reload (' + (lightPayload ? 'dict-light' : 'full-runner') + ') broadcasted to ' + broadcastCount + ' allowlisted frame(s).');\n"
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
        name for name in ("menu.js", "tray.js", "updater.js", "ipcHandlers.js")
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
    """Localize updater, tray, application menu, main process hooks, auxiliary windows, and native dialogs."""
    patch_dist_file(dist_dir, "updater.js", lambda c: apply_replacements(c, UPDATER_REPLACEMENTS), modified_files)
    patch_dist_file(dist_dir, "tray.js", _patch_tray_js, modified_files)
    patch_dist_file(dist_dir, "menu.js", _patch_menu_js, modified_files)
    patch_dist_file(dist_dir, "main.js", _patch_main_js, modified_files)
    patch_dist_file(dist_dir, "computer/computerTray.js", lambda c: apply_replacements(c, COMPUTER_TRAY_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "computer/desktopTrayController.js", lambda c: apply_replacements(c, DESKTOP_TRAY_CONTROLLER_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "customWindowControls.js", lambda c: apply_replacements(c, LOADING_OVERLAY_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "ipcHandlers.js", lambda c: apply_replacements(_patch_ipc_handlers_js(c), IPC_HANDLERS_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "remote/remoteManager.js", lambda c: apply_replacements(c, REMOTE_MANAGER_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "webauthn.js", lambda c: apply_replacements(c, WEBAUTHN_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "deviceChooser.js", lambda c: apply_replacements(c, DEVICE_CHOOSER_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "webviewPopupSecurity.js", lambda c: apply_replacements(c, WEBVIEW_POPUP_SECURITY_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "provisionSplash.js", lambda c: apply_replacements(c, PROVISION_SPLASH_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "ideInstall/wizardHtml.js", lambda c: apply_replacements(c, IDE_WIZARD_HTML_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "cablev2.js", lambda c: apply_replacements(c, CABLEV2_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "remote/signInCallback.js", lambda c: apply_replacements(c, SIGN_IN_CALLBACK_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "remote/sshPrompts.js", lambda c: apply_replacements(c, SSH_PROMPTS_REPLACEMENTS), modified_files, always_check=False)
    patch_dist_file(dist_dir, "remote/disconnectedPage.js", lambda c: apply_replacements(c, DISCONNECTED_PAGE_REPLACEMENTS), modified_files, always_check=False)


def patchSwarmSidecar():
    """汉化内置的 Swarm 集群协作看板 (Swarm Board UI 及插件元数据)"""
    candidate_paths = [
        os.path.expanduser("~/.gemini/antigravity/builtin/plugins/swarm/sidecars/swarm_board"),
        os.path.expanduser("~/.gemini/config/plugins/swarm/sidecars/swarm_board"),
    ]
    for sb_dir in candidate_paths:
        if not os.path.exists(sb_dir):
            continue
        for entry in SWARM_SIDECAR_PATCHES:
            filename, replacements, log_success = entry[0], entry[1], entry[2]
            sentinel_zh = entry[3] if len(entry) > 3 else ""
            target = os.path.normpath(os.path.join(sb_dir, *filename.split("/")))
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
                    elif sentinel_zh and sentinel_zh not in original:
                        # Upstream replaced the file with a fresh unlocalized version; refresh stale .bak
                        with open(backup_target, "r", encoding="utf-8", errors="replace") as bf:
                            old_bak = bf.read()
                        if old_bak != original:
                            shutil.copy2(target, backup_target)
                    if filename.endswith((".js", ".mjs")):
                        ext = ".mjs" if filename.endswith(".mjs") else ".js"
                        chk_fd, chk_path = tempfile.mkstemp(suffix=ext, prefix="swarm_chk_")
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
                    elif filename.endswith(".json"):
                        try:
                            json.loads(updated)
                        except ValueError as je:
                            print(f"[!] Swarm board {filename} JSON check failed; skipping write: {je}")
                            continue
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
            + "        window.__antigravity_enable_miss_sampler = function(on) { return (_liveInst && typeof _liveInst.enableMissSampler === 'function') ? _liveInst.enableMissSampler(on) : false; };\n"
            + "        window.__antigravity_dump_missed = function() { return (_liveInst && typeof _liveInst.dumpMissed === 'function') ? _liveInst.dumpMissed() : []; };\n"
            + "        window.__antigravity_clear_missed = function() { if (_liveInst && typeof _liveInst.clearMissed === 'function') _liveInst.clearMissed(); };\n"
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
            for entry in SWARM_SIDECAR_PATCHES:
                fname = entry[0]
                bak_file = os.path.normpath(os.path.join(sb_dir, *fname.split("/"))) + ".bak"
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
        for entry in SWARM_SIDECAR_PATCHES:
            fname = entry[0]
            target_file = os.path.normpath(os.path.join(sb_dir, *fname.split("/")))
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
