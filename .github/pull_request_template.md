## 本次改动说明
简要说明本次修复了哪个界面的漏译，或者新增了哪些词条：

## 关联 Issue
Fixes #

## 提交前自测清单
- [ ] 已在 `scripts/i18n_data.json` 中添加精确翻译或选项反查
- [ ] 已运行 `node --check scripts/i18n_runner.js` 与 `python -m py_compile scripts/deploy_chinese.py tests/i18n_offline_test.py`
- [ ] 已运行 `node tests/test_rule_parity.js --optimized scripts/i18n_runner.js` 验证零规则回归
- [ ] 已运行 `python scripts/deploy_chinese.py --offline --dry-run` 验证离线沙箱门禁通过
- [ ] 若改动涉及下拉菜单选项，已在 `reverse_map` 中补齐英文对应，防止点击卡死
