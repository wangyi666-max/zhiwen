# data/ 运行时数据目录

本目录存放运行时生成的 SQLite 数据库，**不纳入 Git 版本控制**（见根目录 `.gitignore`）：

| 文件 | 说明 | 是否自动生成 |
|---|---|---|
| `app.db` | 应用库：业务配置包、数据源、评测集、会话、审计、反馈、缺口、模型设置（含本地 LLM Key） | 首次启动自动创建并写入内置配置包 |
| `demo_transport.db` | 交通演示库：6 张表、10 个地市、60 家运输企业、1,500 辆重点车辆、1,500 名驾驶员、52,553 条报警、34,500 条车辆月度事实（2025-01 至 2026-11，合成数据） | 首次启动自动生成 |
| `demo_retail.db` | 零售演示库：12 家门店、30 个商品、约 3 万条销售明细（2025-01 至 2026-11，合成数据） | 首次启动自动生成 |

## 为什么没有提交数据库？

1. **密钥安全**：`app.db` 的 `settings` 表会保存本地填写的 LLM API Key，绝不能进入版本库。
2. **可复现**：演示库由 `backend/app/seed_demo.py`、`seed_retail.py` 确定性生成，克隆后首次启动即可重建。
3. **体积**：交通库约 19 MB、零售库约 4 MB，属于可再生的运行时产物。

## 重置演示数据

```powershell
# Windows：停止服务并删除 app.db / demo_transport.db / demo_retail.db，再重启
.\scripts\reset-demo.ps1

# 或手动删除本目录下的 *.db 后重启后端
```

```bash
# macOS / Linux
rm -f data/app.db data/app.db-wal data/app.db-shm data/demo_transport.db data/demo_retail.db
./scripts/start.sh
```

> 所有演示数据均为程序生成的合成数据，不包含任何真实企业、车辆、驾驶员或交易信息。
