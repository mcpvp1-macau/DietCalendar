# 饮食日历

一句话：单用户本地饮食记录 PWA，用照片、视觉模型和成分表整理每日饮食。

目录：`app/` 为后端与静态前端，`tests/` 为测试，`scripts/` 为运维脚本，`docs/` 为规划与决策。

本地运行：复制 `.env.example` 为 `.env`，安装 `requirements.txt` 后执行 `./scripts/dev.sh`。

Docker 运行：复制 `.env.example` 为 `.env`，执行 `docker compose up -d --build`，访问 `http://127.0.0.1:8790`。

约定：所有数据写入 `/data`；单 worker；时区为 `Asia/Shanghai`；业务逻辑与后续实现以 `docs/PLAN.md` 为准。
