---
doc_id: 00-overview
title: DanmakuFlameMaster 源码总览与阅读地图
owner: lead
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/DanmakuFlameMaster
source_rev: e2846461a09e
---

# DanmakuFlameMaster 源码总览（00-overview）

> 路由文档：把 6 条流程串起来，不产生新结论；细节请点对应文档。
> 版本 `v0.9.25` / `master` @ `e2846461a09e`。

## 1. 一句话总览

DanmakuFlameMaster 是 Bilibili 的 Android 弹幕引擎。它把「弹幕数据」拆成三层处理：
**View 的绘制生命周期**（`DanmakuView`/`SurfaceView`/`TextureView`）统一交给 `DrawHandler`
状态机，`DrawHandler` 驱动 `DrawTask`（或其缓存子类 `CacheManagingDrawTask`）按时间轴
取弹幕，经 `DanmakuFilters`/`DanmakuRenderer`/`DanmakusRetainer` 过滤和排版后，
由 `AndroidDisplayer` 与 `BaseCacheStuffer` 画到 Canvas 上。

## 2. 全景衔接图

```mermaid
flowchart TD
    VIEW["FLOW-01 视图与 DrawHandler"]
    LOOP["FLOW-02 时钟与渲染循环"]
    MODEL["FLOW-03 弹幕模型与时间轴"]
    PARSER["FLOW-04 解析与 Loader"]
    LAYOUT["FLOW-05 过滤/排版/渲染"]
    CACHE["FLOW-06 绘制与缓存"]

    VIEW -->|H-HANDLER-TASK| LOOP
    LOOP -->|H-TASK-DRAW| LAYOUT
    PARSER -->|H-PARSER-DANMAKUS| MODEL
    MODEL -->|H-MODEL-FACTORY| PARSER
    LAYOUT -->|H-DISPLAYER-DRAW| CACHE
    CACHE -->|H-CACHE-MANAGER| LOOP
```

## 3. 架构分层与源码地图

| 层 | 主要类 | 源码位置 | 负责 |
| --- | --- | --- | --- |
| View | `IDanmakuView`、`DanmakuView`、`DanmakuSurfaceView`、`DanmakuTextureView` | [IDanmakuView.java:12](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/IDanmakuView.java#L12) | 对外生命周期 API、Canvas 锁与刷新 |
| Controller | `DrawHandler`、`DrawTask`、`CacheManagingDrawTask`、`UpdateThread` | [DrawHandler.java:43](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L43) | 状态机、帧节拍、渲染任务 |
| Model | `BaseDanmaku`、`R2LDanmaku`、`FTDanmaku`、`SpecialDanmaku`、`DanmakuFactory` | [BaseDanmaku.java:21](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L21) | 弹幕数据、位置公式、时间轴 |
| Parser | `BaseDanmakuParser`、`IDataSource`、`BiliDanmakuLoader`、`AcFunDanmakuLoader` | [BaseDanmakuParser.java:28](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L28) | 输入源抽象与数据加载 |
| Renderer | `DanmakuRenderer`、`DanmakusRetainer`、`DanmakuFilters` | [DanmakuRenderer.java:30](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L30) | 单帧遍历、过滤、碰撞行分配 |
| Displayer | `AndroidDisplayer`、`BaseCacheStuffer`、`DrawingCache`、`CacheManager` | [AndroidDisplayer.java:37](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L37) | 测量、文字绘制、离屏 Bitmap 缓存 |

## 4. 六条流程速查

| ID | 链路 | 文档 | 入口 |
| --- | --- | --- | --- |
| FLOW-01 | 三种 View 生命周期 → DrawHandler 状态机 | [01-view-lifecycle.md](./01-view-lifecycle.md) | `IDanmakuView.prepare` |
| FLOW-02 | 更新线程模型、时钟同步、每帧绘制 | [02-timer-and-render-loop.md](./02-timer-and-render-loop.md) | `DrawHandler.handleMessage` |
| FLOW-03 | 弹幕类型、坐标公式、Factory、Danmakus | [03-danmaku-model.md](./03-danmaku-model.md) | `BaseDanmaku.layout` |
| FLOW-04 | Loader → DataSource → Parser → Danmakus | [04-parser-and-loader.md](./04-parser-and-loader.md) | `BaseDanmakuParser.getDanmakus` |
| FLOW-05 | 过滤、碰撞、行分配、配置传播 | [05-layout-filter-and-renderer.md](./05-layout-filter-and-renderer.md) | `DanmakuRenderer.draw` |
| FLOW-06 | Displayer 测量/绘制与缓存线程 | [06-drawing-and-cache.md](./06-drawing-and-cache.md) | `AndroidDisplayer.draw` |

## 5. 先记住的 6 个反直觉事实

| # | 事实 | 证据 |
| --- | --- | --- |
| 1 | **库本身不提供现成 Parser**：`BaseDanmakuParser.parse()` 是抽象方法，仓库里唯一完整实现是 `Sample` 里的 `BiliDanmukuParser` | [BaseDanmakuParser.java:106](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L106)、[BiliDanmukuParser.java:47](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/BiliDanmukuParser.java#L47) |
| 2 | **View 的 `prepare(parser, context)` 与 `DrawHandler.prepare()` 不是同一件事**：前者创建/配置 handler，后者发送 `PREPARE` 并等待 View ready | [DanmakuView.java:216](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L216)、[DrawHandler.java:667](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L667) |
| 3 | **默认刷新方式是 Choreographer**（`updateMethod=0`）；只有 API<16 才自动降级为当前线程 `UPDATE` | [DanmakuContext.java:130](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuContext.java#L130)、[DrawHandler.java:667](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L667) |
| 4 | **是否启用缓存任务在创建 DrawTask 时决定**：`DanmakuView.enableDanmakuDrawingCache(true)` 只是设标志，之后如果没有重新 prepare，不会把现有 `DrawTask` 换成 `CacheManagingDrawTask` | [DrawHandler.java:616](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L616)、[DanmakuView.java:444](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L444) |
| 5 | **滚动弹幕的存活时长不是常量**：`DanmakuFactory.updateViewportState` 按 `viewportSizeFactor * width / 682` 计算，再夹在 4000~9000ms；屏幕/密度变化会修改所有滚动弹幕共享的 `Duration` | [DanmakuFactory.java:192](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L192) |
| 6 | **过滤是每条弹幕的一次性缓存结果**，通过 `GlobalFlagValues.FILTER_RESET_FLAG` 控制失效；`priority>0` 的弹幕绕过过滤 | [BaseDanmaku.java:282](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L282)、[DanmakuRenderer.java:52](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L52) |

## 6. 按场景阅读

| 想解决的问题 | 读这些 |
| --- | --- |
| 为什么画面不动/黑屏/没有弹幕 | 01 → 02（状态机 + 时钟） |
| 为什么弹幕不在预期位置或速度不对 | 03（坐标公式）→ 05（Retainer 碰撞） |
| 我自己的弹幕格式怎么接入 | 04 → 03（Factory/模型字段） |
| 卡顿/掉帧/开启绘制缓存 | 02（帧节拍）→ 06（缓存线程） |
| 弹幕遮挡/同屏数量/屏蔽词 | 05（Filters + Retainer） |
| 触摸点击命中为什么不准 | 01 的 `DanmakuTouchHelper` 与 03 的 rect 计算 |

## 7. 限制与未验证项

- 本仓库是 2018 年的 Android 库（compileSdk 25 / minSdk 9），当前机器没有 Android SDK、
  gradle 与 `ndk-build`，**未做编译、单元测试或真机运行**；所有运行时行为均为静态推断。
- 预编译 `libndkbitmap.so` 仅在 `ndkbitmap-*` 模块中，具体 NDK 源码在 README 指向的外部
  仓库，本树无法检查其内部实现。
- `Sample/src/main/java/com/sample/BiliDanmukuParser.java` 是**示例代码**，不属于 library 的
  发布 API；它的 XML 字段解释不代表所有 B 站客户端版本。

## 8. 与计划/校验的关系

- [plan/plan.md](../plan/plan.md) 给硬数据、切分原则与 6 个 Agent 分工；
- [plan/prompts/agents.md](../plan/prompts/agents.md) 给每个 Agent 的完整提示词；
- `plan/verify_anchors.py` 机械校验 docs 中所有 `../../../DanmakuFlameMaster/` 锚点。
