# Antigravity 中文汉化项目参与指南

非常欢迎你参与完善 Antigravity 中文汉化！为了让大家用得顺畅、不闪退、不卡死，提交修改时请留意以下几点：

---

### 一、词库添加说明 (`scripts/i18n_data.json`)

1. **精确词条 (`exact`)**：
   - 英文原文作为 Key，中文翻译作为 Value；
   - 尽量提供完整准确的英文句子；
   - 如果原文包含句号或点，建议同时提供带句号与不带句号的版本；
   - 若拆分片段在 DOM 中自带前后空格（由执行器 `wrapWhitespace` 自动保留），译文末尾不要额外加多余空格。
2. **高频多义单词防误伤**：
   - 若新增通用英文单词（例如 `None`、`Open`、`Close`、`Edit`、`Save` 等），需同时检查 `scripts/i18n_runner.js` 中的 `HIGH_AMBIGUITY_SINGLE_WORDS` 列表，避免聊天正文或代码片段中出现误译。
3. **下拉选项与单选框 (`reverse_map`)**：
   - 凡是属于 **下拉选择框 (Select)**、**单选/多选框** 的选项，**必须**在 `reverse_map` 中补上：`"中文选项": ["英文原生值", "小写/变体值"]`，并确认 `exact` 或 `regex_rules` 能产出对应的中文译文；
   - 这样能保证用户选中中文选项后，通过宿主键桥接或 `lookupLabel(map, label)` 适配器正常识别对应的英文设置项，避免点击后没反应或卡死。
4. **动态句子规则 (`regex_rules`)**：
   - 遇到带动态数字、时长、日期的句子，可以在 `regex_rules` 中添加正则表达式与替换规则。

---

### 二、本地验证、热调试与离线回归测试

修改词库后，如需在本地运行的 Antigravity 客户端中即时查看效果，可执行免重启热更新：

```bash
python scripts/deploy_chinese.py --hot
```

提交代码前，请先在本地跑通以下只读/离线门禁测试（不会改写本机客户端安装目录）：

```bash
# 一键运行全套静态与词库/文档一致性门禁（等价于以下分步命令）
python scripts/sync_to_github.py --dry-run

# 分步检查：
node --check scripts/i18n_runner.js
python -m py_compile scripts/deploy_chinese.py scripts/sync_to_github.py tests/i18n_offline_test.py
node tests/test_rule_parity.js --optimized scripts/i18n_runner.js
python scripts/deploy_chinese.py --offline --dry-run

# 如本机已安装 Python Playwright 与 Chromium，可加跑离线回归与性能基准：
# python tests/i18n_offline_test.py scripts/i18n_runner.js scripts/i18n_runner.js scripts/i18n_data.json --repeats 3 --hide-insertion
```

---

### 三、提交 Pull Request

1. Fork 本仓库并新建分支（例如：`git checkout -b fix/settings-urls`）；
2. 提交清晰的说明（例如：`fix: 补全网络设置界面漏译`）；
3. 提交 PR，我们会第一时间测试并合并。

再次感谢你对中文开源生态的支持！
