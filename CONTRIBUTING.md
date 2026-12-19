# 参与贡献

用 Python 3.12 创建和激活虚拟环境，运行 `pip install -r requirements.txt`。提交前用新的临时数据目录跑完整测试。

```bash
DATA_DIR="$(mktemp -d)" python -m pytest -q
```

提交标题用 `类型(范围): 简述`，例如 `fix(calendar): 修正跨月统计`。类型可用 `feat`、`fix`、`docs`、`test` 或 `chore`。每个提交聚焦一项改动。调整食物种子库时，请在 `docs/` 记录营养值来源。提交中请排除本地配置、数据库和照片。
