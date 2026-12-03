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
import subprocess
import sys

TRACKED_PATHS = (
    "scripts",
    "tests",
    "skills",
    ".github",
    "README.md",
    "CONTRIBUTING.md",
    "install.bat",
    "install.ps1",
    "install.sh",
    "requirements.txt",
    ".gitignore",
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


def main():
    parser = argparse.ArgumentParser(description="Validate localization files and push to origin/main.")
    parser.add_argument("--dry-run", action="store_true", help="Run all gatekeepers without committing or pushing.")
    args = parser.parse_args()

    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    scripts_dir = os.path.join(root_dir, "scripts")
    runner_path = os.path.join(scripts_dir, "i18n_runner.js")
    data_path = os.path.join(scripts_dir, "i18n_data.json")
    deploy_path = os.path.join(scripts_dir, "deploy_chinese.py")
    parity_path = os.path.join(root_dir, "tests", "test_rule_parity.js")
    offline_test_path = os.path.join(root_dir, "tests", "i18n_offline_test.py")

    print("=" * 60)
    print("  Antigravity 中文汉化套件 - 门禁自检与 GitHub 同步")
    print("=" * 60)

    run_step(["node", "--check", runner_path], root_dir, "i18n_runner.js 语法门禁 (node --check)")

    py_targets = [p for p in (deploy_path, os.path.abspath(__file__), offline_test_path) if os.path.exists(p)]
    run_step([sys.executable, "-m", "py_compile", *py_targets], root_dir, "Python 脚本字节码校验 (py_compile)")

    try:
        with open(data_path, "r", encoding="utf-8") as f:
            d = json.load(f)
        exact_count = len(d.get("exact", {}))
        reverse_count = len(d.get("reverse_map", {}))
        regex_count = len(d.get("regex_rules", []))
    except Exception as e:
        print(f"[X] i18n_data.json 解析失败：{e}")
        sys.exit(1)
    print(f"[✓] i18n_data.json 校验通过：{exact_count} 精确词条, {reverse_count} 反向映射, {regex_count} 正则规则。")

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

    if args.dry_run:
        print("\n[*] [Dry-Run] 全套同步前门禁已通过（未执行 git add/commit/push）。")
        return

    today_str = datetime.date.today().strftime("%Y-%m-%d")
    commit_msg = f"feat(i18n): 同步最新汉化套件 ({exact_count} 词条 / {reverse_count} 映射) [{today_str}]"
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
