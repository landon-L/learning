# 车机系统智能化 UI & 语音测试 Agent 方案

本文档给出车机 UI&语音智能测试 Agent 的设计思路与使用指南，重点解决：
- **多品牌车机快速接入**：图标易变、桌面布局差异大。
- **智能路径规划**：像人一样“找应用”，自动组合入口点击、下拉列表、分页等动作。
- **非预期画面兜底**：登陆拦截、网络阻塞等异常可被识别并恢复。
- **语音链路验证**：统一的语音触发接口与后置 UI 校验步骤。

## 1. 架构概览
- `DeviceRegistry` + `IconCatalog`：保持设备多屏信息与图标库版本，支撑跨品牌兼容。
- `KnowledgeBase`：保存“如何找到一个 App”与“出现异常时如何恢复”的知识条目。
- `SmartTestAgent`：基于知识库生成计划、调用 `PlanExecutor` 执行动作，并可注入语音适配器。
- `VoiceAdapter`：抽象语音下发实现，内置 `DummyVoiceAdapter` 便于离线联调，后续可替换为 TTS 播放、麦克风注入等实现。

## 2. 多车机接入思路
1. **统一设备建模**：沿用 `DeviceProfile`/`Screen` 记录分辨率、偏移与屏幕命名，保证坐标换算正确。
2. **图标版本化**：借助 `IconCatalog` 持续合并 OTA 版本的图标坐标，避免每次适配都重录坐标。
3. **注册 App 策略**：为同一个 App 写下多组 `icon_aliases`（例：腾讯视频可能叫 `tencent_video`、`qqlive`），再配合不同桌面的 `discovery_paths`（如：点击“全部应用”或“三个点”）。

示例策略（Python）：
```python
from carui_automation.smart_agent import KnowledgeBase, AppSearchStrategy
from carui_automation.plan import ActionStep

kb = KnowledgeBase()
kb.register_app_strategy(
    AppSearchStrategy(
        app_name="腾讯视频",
        icon_aliases=["tencent_video", "qqlive"],
        discovery_paths=[
            [ActionStep(type="tap_icon", screen="main", icon="all_apps")],
            [ActionStep(type="tap", screen="main", x=1820, y=60)],  # 点击三个点
        ],
        fallback_steps=[ActionStep(type="swipe", screen="main", x=1800, y=900, x2=1800, y2=200)],
    )
)
```

## 3. 智能路径规划
`SmartTestAgent.plan_for_app` 会依据知识库生成“先进入列表/抽屉，再点击多组候选图标，最后做兜底操作”的计划：
1. 遍历 `discovery_paths`，每个路径是一串可重复的入口操作。
2. 在每条路径下尝试所有 `icon_aliases`，适配不同品牌/主题的图标命名。
3. 追加 `fallback_steps`，用于翻页、下拉或搜索栏输入等兜底尝试。

执行示例：
```python
from carui_automation import DeviceRegistry, IconCatalog, DummyDriver
from carui_automation.smart_agent import SmartTestAgent

agent = SmartTestAgent(registry, IconCatalog.load(icon_path), DummyDriver(), knowledge_base=kb)
agent.open_app(device_id="demo", app_name="腾讯视频")
```

## 4. 非预期画面处理
通过注册 `UnexpectedScreenHandler` 可对登录/网络/弹窗等异常进行模式化恢复：
```python
from carui_automation.smart_agent import UnexpectedScreenHandler, ScreenContext

kb.add_handler(
    UnexpectedScreenHandler(
        name="login_block",
        keywords=["登录", "账号"],
        recovery_steps=[ActionStep(type="tap", screen="main", x=1860, y=80)],  # 关闭或返回
    )
)

context = ScreenContext(text="请登录账号后继续")
agent.recover_if_needed(device_id="demo", context=context)
```
关键词匹配可以来自 OCR/埋点/日志解析，将 `tags` 中加入页面标识也可以触发对应处理逻辑。

## 5. 语音链路
- 使用 `VoiceTestCase` 描述指令文本与期望关键字、后置动作。
- 通过 `BaseVoiceAdapter` 扩展不同厂商的语音下发方式（如 ADB 播放音频、蓝牙话筒等）。
- `run_voice_case` 支持在语音下发后执行 UI 校验或兜底步骤。

示例：
```python
from carui_automation.smart_agent import VoiceTestCase

case = VoiceTestCase(
    phrase="打开腾讯视频",
    post_actions=[ActionStep(type="tap_icon", screen="main", icon="play_confirm")],
)
agent.run_voice_case(device_id="demo", case=case)
```

## 6. 使用流程总结
1. 准备好设备与屏幕信息，更新最新图标版本（`update-icons`）。
2. 在知识库中配置各 App 的入口路径与候选图标，按需新增异常处理器。
3. 初始化 `SmartTestAgent`，调用 `open_app`、`recover_if_needed`、`run_voice_case` 执行测试。
4. 将知识库版本与图标版本一起存档，可随 OTA 迭代增量更新，逐步形成“人类经验库”。
