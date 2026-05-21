# CSSD 风险预警器

手术开台风险预警器（CSSD-to-OR Scheduling Risk Forecaster） — 基于排队论仿真的手术器械包到位风险预测系统。

## 产品说明

本系统面向**手术室护士长**和**CSSD（消毒供应中心）管理员**，解决手术器械包到位时间不可预测的核心痛点。

### 核心功能

- **排队论仿真引擎**：基于 SimPy 离散事件仿真，模拟 CSSD 灭菌炉队列 + 手术时间窗约束
- **风险评估规则引擎**：多约束风险等级计算（高/中/低）+ 建议处理措施
- **FastAPI REST API**：接受手术排班和包状态输入，返回风险预警列表
- **Node.js/TypeScript 前端看板**：轻量 Web 界面展示风险状态
- **企业微信推送**：高风险包自动推送至 CSSD 管理员

### 技术栈

- **后端**：Python（SimPy + FastAPI）
- **前端**：Node.js / TypeScript（Vite + React）
- **仿真**：SimPy 离散事件仿真（蒙特卡洛方法）

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
cd frontend && npm install
```

### 运行演示

```bash
# 启动后端服务
python -m uvicorn src.api_server:app --reload --port 8000

# 启动前端（另一个终端）
cd frontend && npm run dev

# 或使用 CLI 进行批量评估
python src/cli.py risk-assessment --input data/mock_surgeries.csv --packages data/mock_packages.csv --output report.json
```

### API 端点

- `POST /api/risk-assessment` — 批量风险评估
- `GET /api/surgeries/{surgery_id}/risk` — 查询单个手术风险
- `GET /api/health` — 健康检查

## 数据格式

### 手术排班 CSV

| 字段 | 类型 | 说明 |
|------|------|------|
| surgery_id | string | 手术唯一标识 |
| surgery_room | string | 手术间编号 |
| scheduled_time | datetime | 计划开台时间 |
| priority | int | 优先级（1=急诊，2=高，3=普通） |

### 器械包状态 CSV

| 字段 | 类型 | 说明 |
|------|------|------|
| package_id | string | 器械包唯一标识 |
| surgery_id | string | 关联的手术ID |
| submitted_time | datetime | 提交到 CSSD 的时间 |
| estimated_processing_time | float | 预计处理时长（分钟） |

## 工作原理

1. **数据加载**：解析手术排班和器械包状态 CSV
2. **排队论仿真**：SimPy 模拟灭菌炉队列，计算包到位概率
3. **风险评估**：基于超时概率、缓冲时间、手术优先级计算风险等级
4. **结果输出**：JSON/CSV 报告 + 可选企业微信推送

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |