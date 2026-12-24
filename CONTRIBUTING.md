# 贡献指南（Contributing）

感谢你关注智问 ZhiWen。项目遵循「配置驱动、业务无关、确定性优先、可离线、可解释、可治理」的设计原则，欢迎提交 Issue 与 Pull Request。

## 开发环境

- Python 3.11+（已在 3.13 验证）
- Node.js 18+ 与 pnpm（仅前端开发/构建需要）

```bash
# 后端
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt

# 前端
cd ../frontend
pnpm install
pnpm dev        # 开发模式，/api 代理到 127.0.0.1:8000
```

启动完整 Demo：Windows 运行 `.\scripts\start.ps1`，macOS/Linux 运行 `./scripts/start.sh`。

## 提交前检查

```bash
cd backend
python -m pytest tests -q
python -c "from app import evaluation; r = evaluation.run_eval(mode='local'); print(r['accuracy'])"
python -c "from app import evaluation; r = evaluation.run_eval(mode='local', pack_id='pack-retail'); print(r['accuracy'])"
```

涉及前端时，在 `frontend/` 运行 `pnpm build` 确认 TypeScript 与打包通过。

## 代码约定

- **业务无关**：引擎代码（`backend/app/engine.py`、`planner.py`、`retrieval.py`、`conversation.py` 等）不得出现具体行业词汇；行业差异全部放进业务配置包（`demo_pack.py`、`retail_pack.py` 或后台导入的 JSON）。
- **确定性优先**：高频指标走语义层 SQL 编译器；LLM 只做受控增强（Text2SQL、结论润色），必须经过 SQL 护栏与权限校验。
- **安全默认**：只读连接、单条 SELECT、表白名单、自动 LIMIT、超时中断、行级规则注入、列级脱敏、全量审计。
- **测试**：新增路由/检索/权限逻辑时同步补充 `backend/tests/` 用例；不要为了通过测试而弱化既有断言。
- **文档**：行为或接口变化同步更新 `docs/` 对应章节与 `CHANGELOG.md`。

## 新增业务包

1. 参考 `docs/06-管理后台与业务配置包规范.md` 编写配置包 JSON（指标、维度、术语、示例、API、FAQ、路由、角色、实体/知识/功能入口）。
2. 在管理后台「业务配置包」导入并校验，或通过 `POST /api/packs/import`。
3. 补充评测题（`backend/app/benchmark.json` 或独立基准），确保 `evaluation.run_eval` 可复现。
4. 在 `docs/` 中记录业务口径与权限边界。

## 提交信息与 PR

- 提交信息建议使用 `feat:`、`fix:`、`docs:`、`test:`、`refactor:`、`chore:` 前缀。
- PR 请填写模板中的改动说明与验证清单，并关联 Issue。
- 涉及安全问题的改动请先阅读 [SECURITY.md](SECURITY.md)，不要在公开 Issue 中披露细节。

## 安全红线

**绝不提交**：API Key、`.env`、`data/*.db`、`data/app.db*`、真实企业/车辆/人员/交易数据、内网地址或凭据。演示数据全部为程序生成的合成数据。

## 许可证

提交贡献即表示你同意以 [Apache License 2.0](LICENSE) 授权你的贡献。
