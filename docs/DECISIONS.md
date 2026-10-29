# 本轮骨架决策

- 不使用 Node.js，也不使用前端构建工具；前端采用原生静态文件。
- 数据库采用 SQLite，并预留 WAL 模式。
- 服务采用单 worker，匹配单用户部署场景。
- 默认时区为 `Asia/Shanghai`。
