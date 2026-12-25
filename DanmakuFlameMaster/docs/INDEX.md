---
doc_id: INDEX
title: DanmakuFlameMaster 源码探索 · 总索引
owner: lead
status: done
confidence: high
source_root: /home/edwin/SourceCode/DanmakuFlameMaster
source_rev: e2846461a09e
generated_at: 2026-12-24
---

# DanmakuFlameMaster 源码探索 · 总索引（INDEX）

> 源码根：`/home/edwin/SourceCode/DanmakuFlameMaster`
> 版本：`v0.9.25` · 分支 `master` · commit `e2846461a09e`
> 产出时间：2026-12-24　编排方式：1 总控 + 6 流程 Agent
> 计划与提示词：[`../plan/plan.md`](../plan/plan.md) · [`../plan/prompts/agents.md`](../plan/prompts/agents.md)
> 机械校验：[`../plan/verify_anchors.py`](../plan/verify_anchors.py)

---

## 一、六条链路一览

| ID | 链路 | 文档 | 主入口 | 状态 | 置信度 |
| --- | --- | --- | --- | --- | --- |
| FLOW-00 | 仓库地图与阅读路径（路由） | [00-overview.md](./00-overview.md) | — | done | high |
| FLOW-01 | 三种 View 与 DrawHandler 生命周期 | [01-view-lifecycle.md](./01-view-lifecycle.md) | `IDanmakuView.prepare` [`IDanmakuView.java:76`](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/IDanmakuView.java#L76) | done | high |
| FLOW-02 | 更新线程模型、时钟与每帧绘制 | [02-timer-and-render-loop.md](./02-timer-and-render-loop.md) | `DrawHandler.handleMessage` [`DrawHandler.java:196`](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L196) | done | high |
| FLOW-03 | 弹幕模型、坐标公式与时间轴 | [03-danmaku-model.md](./03-danmaku-model.md) | `DanmakuFactory.createDanmaku` [`DanmakuFactory.java:132`](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L132) | done | high |
| FLOW-04 | 解析器、数据源与 Loader | [04-parser-and-loader.md](./04-parser-and-loader.md) | `BaseDanmakuParser.getDanmakus` [`BaseDanmakuParser.java:90`](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L90) | done | high |
| FLOW-05 | 过滤、碰撞行分配与 Renderer | [05-layout-filter-and-renderer.md](./05-layout-filter-and-renderer.md) | `DanmakuRenderer.draw` [`DanmakuRenderer.java:164`](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L164) | done | high |
| FLOW-06 | AndroidDisplayer 与缓存线程 | [06-drawing-and-cache.md](./06-drawing-and-cache.md) | `AndroidDisplayer.draw` [`AndroidDisplayer.java:409`](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L409) | done | high |

**锚点校验：`verify_anchors.py` —— 295 条锚点（8 篇文档）全部通过，0 失败**（含本索引后重新统计见 `plan/_audit.md`）。

---

## 二、六条核心结论速查

| # | 结论 | 出处 |
| --- | --- | --- |
| 1 | **库内没有具体 Parser**：`BaseDanmakuParser.parse()` 是抽象方法，唯一完整实现是 Sample 的 `BiliDanmukuParser` | [04](./04-parser-and-loader.md) |
| 2 | **`DanmakuView.start()` 必须在 `prepare(parser, context)` 的 `prepared` 回调之后调用**，否则 `DrawHandler` 的 `mParser` 为空会一直延迟重试 `PREPARE` | [01](./01-view-lifecycle.md) |
| 3 | **默认更新模型是 Choreographer**（`updateMethod=0`），API<16 才降级为当前线程；`syncTimer` 会对帧耗时做平滑补偿 | [02](./02-timer-and-render-loop.md) |
| 4 | **弹幕类型常量是 1/4/5/6/7，不是类注释里写的 0/2/3/4**；`DanmakuFactory` switch 以常量为准 | [03](./03-danmaku-model.md) |
| 5 | **滚动弹幕 duration 由 `DanmakuFactory.updateViewportState` 动态计算（4000~9000ms）并共享给同类实例** | [03](./03-danmaku-model.md) |
| 6 | **开启绘制缓存只影响创建 DrawTask 时**：先 `prepare` 后 `enableDanmakuDrawingCache(true)` 不会切换成 `CacheManagingDrawTask` | [01](./01-view-lifecycle.md) / [06](./06-drawing-and-cache.md) |

---

## 三、按场景阅读

| 我想知道 | 去看 |
| --- | --- |
| 为什么没有弹幕/画面不动/生命周期卡住 | [01](./01-view-lifecycle.md) → [02](./02-timer-and-render-loop.md) |
| 弹幕坐标/速度/特殊弹幕动画怎么算 | [03](./03-danmaku-model.md) |
| 自己的 XML/JSON 弹幕格式怎么接入 | [04](./04-parser-and-loader.md) → [03](./03-danmaku-model.md) |
| 同屏太多、重叠、屏蔽词怎么控制 | [05](./05-layout-filter-and-renderer.md) |
| 开启缓存后的线程与 bitmap 回收 | [06](./06-drawing-and-cache.md) |
| 点击弹幕的命中判断 | [01](./01-view-lifecycle.md) §3.5 + [03](./03-danmaku-model.md) |

---

## 四、固定文档结构

6 篇流程文档统一按 `front-matter + 一句话总览 + mermaid 图 + 分阶段详解 + 关键数据结构 +
读源码的坑 + 衔接 + 锚点表` 组织；源码位置统一写成指向 `../../../DanmakuFlameMaster/相对路径#L行号` 的可点击锚点（显示文字保留 `文件名:行号`）。

---

## 五、限制

- 本机无 Android SDK / gradle / ndk-build，未编译、未运行；全部结论为静态阅读。
- 仓库是 2018 年版本（v0.9.25，compileSdk 25，minSdk 9），Gradle 插件/jcenter 源可能
  已不可用；不要将本文当现代 Android 构建指南。
- `Sample` 的 BiliDanmukuParser 是示例，不是 library 发布 API。
