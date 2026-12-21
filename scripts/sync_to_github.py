#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Antigravity Chinese Locale - 一键同步更新到 GitHub 仓库
执行完整离线门禁校验（JS/Python 语法、词库 JSON、规则等价性与离线沙箱预检）后精准暂存并推送到 GitHub。
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys

TRACKED_PATHS = (
    "scripts",
    "tests",
    "skills",
    "assets",
    ".github",
    "README.md",
    "CONTRIBUTING.md",
    "install.bat",
    "install.ps1",
    "install.sh",
    "requirements.txt",
    ".gitignore",
    ".gitattributes",
)


def run_step(cmd, cwd, label):
    res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[X] {label} 失败，中止同步：")
        if res.stdout:
            print(res.stdout)
        if res.stderr:
            print(res.stderr)
        sys.exit(res.returncode or 1)
    print(f"[✓] {label} 通过。")
    return res


def validate_dictionary_and_docs(data_path, readme_path):
    """Validate i18n_data.json structure/invariants and verify README counts stay in sync."""
    with open(data_path, "r", encoding="utf-8") as f:
        d = json.load(f)

    exact = d.get("exact", {})
    reverse_map = d.get("reverse_map", {})
    regex_rules = d.get("regex_rules", [])

    if not isinstance(exact, dict) or not isinstance(reverse_map, dict) or not isinstance(regex_rules, list):
        raise ValueError("i18n_data.json 顶层字段类型不合法 (需要 exact=dict, reverse_map=dict, regex_rules=list)。")

    empty_exact = [k for k, v in exact.items() if not isinstance(k, str) or not isinstance(v, str) or not k.strip() or not v.strip() or k == v]
    if empty_exact:
        raise ValueError(f"i18n_data.json exact 存在空译文或恒等映射: {empty_exact[:5]}")

    for idx, rule in enumerate(regex_rules):
        if not isinstance(rule, dict) or not rule.get("pattern") or not isinstance(rule.get("replacement"), str):
            raise ValueError(f"regex_rules[{idx}] 结构不完整")
        re.compile(rule["pattern"])

    if os.path.exists(readme_path):
        readme_text = open(readme_path, "r", encoding="utf-8").read()
        exact_comma = f"{len(exact):,}"
        for expected in (exact_comma, str(len(reverse_map)), str(len(regex_rules))):
            if expected not in readme_text:
                raise ValueError(
                    f"README.md 词库计数与 i18n_data.json 不一致，未找到最新计数 {expected} "
                    f"(当前应为 {exact_comma} 精确词条 / {len(reverse_map)} 反向映射 / {len(regex_rules)} 正则)。"
                )

    return len(exact), len(reverse_map), len(regex_rules)


def main():
    parser = argparse.ArgumentParser(description="Validate localization files and push to origin/main.")
    parser.add_argument("--dry-run", action="store_true", help="Run all gatekeepers without committing or pushing.")
    parser.add_argument("-m", "--message", default=None, help="Custom git commit message.")
    args = parser.parse_args()

    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    scripts_dir = os.path.join(root_dir, "scripts")
    runner_path = os.path.join(scripts_dir, "i18n_runner.js")
    data_path = os.path.join(scripts_dir, "i18n_data.json")
    deploy_path = os.path.join(scripts_dir, "deploy_chinese.py")
    readme_path = os.path.join(root_dir, "README.md")
    parity_path = os.path.join(root_dir, "tests", "test_rule_parity.js")
    offline_test_path = os.path.join(root_dir, "tests", "i18n_offline_test.py")

    print("=" * 60)
    print("  Antigravity 中文汉化套件 - 门禁自检与 GitHub 同步")
    print("=" * 60)

    run_step(["node", "--check", runner_path], root_dir, "i18n_runner.js 语法门禁 (node --check)")

    py_targets = [p for p in (deploy_path, os.path.abspath(__file__), offline_test_path) if os.path.exists(p)]
    run_step([sys.executable, "-m", "py_compile", *py_targets], root_dir, "Python 脚本字节码校验 (py_compile)")

    try:
        exact_count, reverse_count, regex_count = validate_dictionary_and_docs(data_path, readme_path)
    except Exception as e:
        print(f"[X] i18n_data.json / 文档一致性校验失败：{e}")
        sys.exit(1)
    print(f"[✓] i18n_data.json 与 README 校验通过：{exact_count} 精确词条, {reverse_count} 反向映射, {regex_count} 正则规则。")

    if os.path.exists(parity_path):
        run_step(
            ["node", parity_path, "--optimized", runner_path],
            root_dir,
            "全量规则等价测试 (test_rule_parity.js)",
        )

    run_step(
        [sys.executable, deploy_path, "--offline", "--dry-run"],
        root_dir,
        "部署脚本离线沙箱预检 (--offline --dry-run)",
    )

    tests_dir = os.path.join(root_dir, "tests")
    for test_file in ("test_restore_backup.py", "test_install_preflight.py"):
        if os.path.exists(os.path.join(tests_dir, test_file)):
            run_step(
                [sys.executable, "-m", "unittest", "discover", "-s", tests_dir, "-p", test_file],
                root_dir,
                f"单元测试 ({test_file})",
            )

    if args.dry_run:
        print("\n[*] [Dry-Run] 全套同步前门禁已通过（未执行 git add/commit/push）。")
        return

    today_str = datetime.date.today().strftime("%Y-%m-%d")
    commit_msg = args.message or f"feat(i18n): 同步最新汉化套件 ({exact_count} 词条 / {reverse_count} 映射) [{today_str}]"
    print(f"[*] 提交信息: {commit_msg}")

    existing_paths = [p for p in TRACKED_PATHS if os.path.exists(os.path.join(root_dir, p))]
    subprocess.run(["git", "add", "--", *existing_paths], cwd=root_dir, check=True)

    staged = subprocess.run(["git", "diff", "--cached", "--name-only"], cwd=root_dir, capture_output=True, text=True)
    if not staged.stdout.strip():
        print("[!] 暂存区无新变更，无需创建提交。")
    else:
        print("[*] 正在创建 Git 提交...")
        subprocess.run(["git", "commit", "-m", commit_msg], cwd=root_dir, check=True)

    print("[*] 正在推送到 GitHub 远程仓库 (origin/main)...")
    push_res = subprocess.run(["git", "push", "origin", "main"], cwd=root_dir)
    if push_res.returncode == 0:
        print("\n" + "=" * 60)
        print("  [✓] 恭喜！最新汉化已成功同步到 GitHub 仓库！")
        print("=" * 60)
    else:
        print("\n[!] 推送遇到问题，请检查网络或 GitHub 仓库权限。")
        sys.exit(push_res.returncode or 1)


if __name__ == "__main__":
    main()
