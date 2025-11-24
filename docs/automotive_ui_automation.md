# 车机中控系统 UI 自动化工具

本工具基于 Python 构建，提供可运行的后端（FastAPI 服务 + CLI）和前端控制台，支持多屏幕车机的 UI 自动化、ADB 操作和图标版本管理。

## 目录结构
- `carui_automation/`：核心 Python 模块（设备驱动、图标管理、测试计划执行、API 和前端）。
- `automation_data/`：运行时持久化目录（设备与图标数据）。
- `carui_automation/frontend/index.html`：简易 Web 控制台。
- `carui_automation/cli.py`：命令行工具。
- `docs/automotive_ui_automation.md`：使用说明。
- `requirements.txt`：后端运行依赖。

## 安装依赖
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 设备与多屏幕建模
- 通过 `DeviceProfile` + `Screen` 对象描述车机设备及每个屏幕的分辨率、索引与偏移（便于拼接大屏或副屏）。
- ADB 驱动会依据屏幕偏移自动换算点击坐标，确保多屏幕操作落点正确。

### 注册设备（CLI）
```bash
python -m carui_automation.cli register demo-device screens.json
```
`screens.json` 示例：
```json
[
  {"name": "main", "width": 1920, "height": 1080, "index": 0},
  {"name": "copilot", "width": 1280, "height": 720, "index": 1, "offset_x": 1920}
]
```

## 图标版本管理
- `IconCatalog` 持有版本号与坐标元数据，可通过 `/icons/update` 或 `update-icons` CLI 合并远端 JSON（兼容车机 OTA 版本演进）。
- 每次更新都会同步刷新设备记录中的图标版本号，便于在流水线中校验一致性。

### 更新图标（CLI）
```bash
python -m carui_automation.cli update-icons icons_v1.json
```
`icons_v1.json` 示例：
```json
{
  "version": "1.0.0",
  "icons": [
    {"name": "nav", "screen": "main", "x": 100, "y": 100, "description": "导航"},
    {"name": "ev", "screen": "main", "x": 400, "y": 980, "description": "能源"}
  ]
}
```

## 编写与执行测试计划
计划文件使用 YAML，支持 `tap`、`tap_icon`、`swipe`、`text`、`wait`、`launch` 操作。
示例 `plans/demo.yaml`：
```yaml
name: smoke
device_id: demo-device
steps:
  - {type: launch, activity: com.demo/.MainActivity}
  - {type: tap_icon, screen: main, icon: nav}
  - {type: swipe, screen: main, x: 1500, y: 800, x2: 1600, y2: 200, duration_ms: 600}
  - {type: text, text: "目的地"}
  - {type: wait, duration_ms: 500}
```

### 通过 CLI 执行
```bash
python -m carui_automation.cli run plans/demo.yaml --adb /path/to/adb
```

### 干跑模式（无硬件，用于调试计划）
```bash
python -m carui_automation.cli dry-run plans/demo.yaml
```

## 启动后端服务
```bash
uvicorn carui_automation.backend:app --host 0.0.0.0 --port 8000
```
- `GET /devices`：列出已注册设备。
- `POST /devices`：注册设备（包含屏幕列表、元数据、图标版本）。
- `POST /icons/update`：更新图标目录。
- `GET /icons`：查看当前图标目录。
- `POST /plans/run`：执行测试计划（请求体包含 `device_id` 与 `steps` 列表）。
- `GET /frontend/ui`：打开简易 Web 控制台，可注册设备、更新图标、触发计划。

## 前端使用
1. 启动 `uvicorn` 后访问 `http://localhost:8000/frontend/ui`。
2. 先注册设备，填入屏幕 JSON。
3. 更新图标目录（支持 OTA 版本）。
4. 在 “Run Plan” 区域粘贴步骤 JSON，执行后可查看结果。

## 集成建议
- 在 CI/CD 中，利用 `update-icons` 同步最新车机版本的图标坐标，再触发 `run` 执行全量冒烟。
- 屏幕偏移字段可用于横向拼接（主驾+副驾）或竖向叠加（仪表+中控）。
- 若未来接入非 ADB 工具，只需实现新的 Driver（继承 `BaseDriver`）并注入 `PlanExecutor` 即可。
