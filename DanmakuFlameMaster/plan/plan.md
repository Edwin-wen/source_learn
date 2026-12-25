---
doc_id: PLAN-DFM
title: DanmakuFlameMaster 源码探索计划
owner: lead
status: done
confidence: high
generated_at: 2026-12-24
repo: /home/edwin/SourceCode/DanmakuFlameMaster
version: v0.9.25
commit: e2846461a09e33720a049f628f09c653f55531f0
---

# DanmakuFlameMaster 源码探索计划（plan.md）

> 目标：把 `/home/edwin/SourceCode/DanmakuFlameMaster`（Bilibili Android 弹幕引擎，
> `v0.9.25` / `master` @ `e2846461`）用多 Agent 拆分并输出互相衔接的流程文档。
> 规则来源：[source_learn/prompt.md](../../prompt.md)；文档落地位置
> `source_learn/DanmakuFlameMaster/{plan,docs}`。

---

## 一、先给硬数据（总控实测，非估计）

| 指标 | 数值 | 怎么来的 |
| --- | ---: | --- |
| 仓库体积（不含 `.git`） | 1.7 MB | `du -sh --exclude=.git .` |
| 非 `.git` 文件数 | 143 | `find . -path ./.git -prune -o -type f -print \| wc -l` |
| Java 文件数 / 行数 | 78 / 13,897 | `find . -name '*.java'` |
| 主库 Java（不含 Sample/NDK 壳） | 12,334 行 | `DanmakuFlameMaster/src/main/java` |
| Sample Java | 1,355 行 | `Sample/src/main/java` |
| Controller 层 | 3,580 行 | `controller/*.java` |
| Model 层 | 4,753 行 | `danmaku/model/**` |
| Renderer | 848 行 | `danmaku/renderer/**` |
| Parser / Loader / Util | 309 / 209 / 227 行 | 对应目录 |
| UI Widget | 2,072 行 | `ui/widget/*.java` |

本机没有 Android SDK、`gradle`、`ndk-build`，也没有编译产物；本仓库使用 2018 年版本的
Gradle/Android 插件（`compileSdk 25`、`minSdk 9`），**本轮只做静态阅读，不做编译/真机实测**。
所有结论均以 `master` @ `e2846461` 为准。

---

## 二、这个仓库的主干是什么

DanmakuFlameMaster（DFM）是一个**Android 弹幕解析、排版与绘制引擎**，代码形状是典型的分层单线程渲染：

```
View (DanmakuView / SurfaceView / TextureView)
  → DrawHandler（Handler 状态机；决定更新线程模型）
    → IDrawTask（DrawTask / CacheManagingDrawTask）
      → BaseDanmakuParser + IDataSource + ILoader（解析弹幕数据）
      → DanmakuRenderer + DanmakusRetainer + DanmakuFilters（筛选、碰撞、排版）
      → AndroidDisplayer + BaseCacheStuffer + DrawingCache（测量/绘制/离屏缓存）
```

最重要的两个边界：

1. **Views 只负责「何时绘制」**：`IDanmakuView` 把生命周期方法转发给 `DrawHandler`，
   真正的时间推进和重绘节拍在 `DrawHandler`；`DrawHandler` 又通过 `IDrawTask` 把
   「读取数据—筛选排版—绘制」交给 `DrawTask` 或其缓存子类。
2. **弹幕对象是不可变时间轴 + 可变显示状态的混合体**：`BaseDanmaku` 在
   `R2L/FT/FB/L2R/SpecialDanmaku` 中各自实现 `layout/getRectAtTime`；渲染器每帧
   按时间窗口从 `Danmakus` 中取出候选，先过滤、再测量/prepare、再由
   `DanmakusRetainer` 分配行位置，最后交给 `AndroidDisplayer`。

---

## 三、Agent 编制：1 总控 + 6 流程 Agent

| ID | Agent 代号 | 负责链路 | 主文档 | 主要源码 |
| --- | --- | --- | --- | --- |
| FLOW-00 | `lead` | 仓库地图、分层、路由与阅读路径 | `docs/00-overview.md`、`docs/INDEX.md` | 全仓 |
| FLOW-01 | `view-lifecycle` | View/SurfaceView/TextureView → DrawHandler 生命周期与状态机 | `docs/01-view-lifecycle.md` | `ui/widget/*`、`controller/DrawHandler.java`、`controller/IDanmakuView.java` |
| FLOW-02 | `timer-render-loop` | 更新线程模型、时钟同步、暂停/恢复/seek、每帧绘制 | `docs/02-timer-and-render-loop.md` | `controller/DrawTask.java`、`controller/UpdateThread.java`、`util/SystemClock.java`、`model/DanmakuTimer.java` |
| FLOW-03 | `danmaku-model` | BaseDanmaku 家族、时间轴、Duration、工厂、集合排序 | `docs/03-danmaku-model.md` | `danmaku/model/**`（除 Android 缓存实现） |
| FLOW-04 | `parse-loader` | 数据源、Loader、Parser、Bili XML 示例解析 | `docs/04-parser-and-loader.md` | `danmaku/parser/**`、`danmaku/loader/**`、`Sample/.../BiliDanmukuParser.java` |
| FLOW-05 | `layout-filter` | 过滤链、碰撞判定、行分配、Retainer、Context 配置 | `docs/05-layout-filter-and-renderer.md` | `controller/DanmakuFilters.java`、`danmaku/renderer/**`、`danmaku/model/android/DanmakuContext.java`、`Danmakus.java` |
| FLOW-06 | `drawing-cache` | Displayer 测量/绘制、CacheStuffer 家族、离屏缓存线程 | `docs/06-drawing-and-cache.md` | `model/android/AndroidDisplayer.java`、`model/android/*CacheStuffer*.java`、`controller/CacheManagingDrawTask.java`、`DrawingCache*.java`、`tv/cjump/jni/NativeBitmapFactory.java` |

**为什么是 6 条而不是按包切：**

- Views 与 DrawHandler 是同一状态机的两半；`DanmakuView` 的每个生命周期方法都直接落到
  `DrawHandler` 的 Message（[DrawHandler.java:196](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L196)），合写才能看全。
- `DrawTask`（普通）与 `CacheManagingDrawTask`（绘制缓存）共享大部分渲染流，但缓存子类
  多了一个 HandlerThread 驱动的缓存池，必须把「绘制」与「缓存」分成两篇，否则核心
  渲染流程会被 1102 行的缓存线程淹没。
- 过滤、碰撞、行分配均发生在 `DanmakuRenderer.Consumer.accept` 的同一次遍历中
  （[DanmakuRenderer.java:39](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L39)），拆开会让读者误以为它们是独立阶段。
- 解析器只依赖 `BaseDanmakuParser`/`IDataSource`/`ILoader` 三层抽象；`Sample/BiliDanmukuParser`
  是唯一完整的 B 站 XML 解析示例，必须单列以便回答「文档的 p 属性如何变成 BaseDanmaku」。

---

## 四、冻结的跨流程接口锚点（handoff）

| anchor_id | 符号 | 位置 | 产出方 → 消费方 |
| --- | --- | --- | --- |
| H-VIEW-HANDLER | `IDanmakuView.prepare` | [IDanmakuView.java:76](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/IDanmakuView.java#L76) | 01 → 02 |
| H-HANDLER-MSG | `DrawHandler.handleMessage` | [DrawHandler.java:196](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L196) | 01 → 02 |
| H-HANDLER-TASK | `DrawHandler.createDrawTask` | [DrawHandler.java:616](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L616) | 01 → 02/06 |
| H-TASK-DRAW | `DrawTask.drawDanmakus` | [DrawTask.java:345](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L345) | 02 → 05 |
| H-DRAW-RENDERER | `DanmakuRenderer.draw` | [DanmakuRenderer.java:164](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L164) | 05 → 02 |
| H-RENDERER-RETAINER | `DanmakusRetainer.fix` | [DanmakusRetainer.java:50](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakusRetainer.java#L50) | 05 → 05 |
| H-PARSER-DANMAKUS | `BaseDanmakuParser.getDanmakus` | [BaseDanmakuParser.java:90](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L90) | 04 → 03/05 |
| H-MODEL-FACTORY | `DanmakuFactory.createDanmaku` | [DanmakuFactory.java:132](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L132) | 03 → 04/05 |
| H-DISPLAYER-DRAW | `AndroidDisplayer.draw` | [AndroidDisplayer.java:409](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L409) | 05 → 06 |
| H-CACHE-MANAGER | `CacheManagingDrawTask.CacheManager` | [CacheManagingDrawTask.java:190](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L190) | 06 → 02/05 |

---

## 五、文档格式契约

每份 `docs/NN-*.md` 必须满足：

1. YAML front-matter 字段齐：`doc_id / title / owner / status / confidence / generated_at /
   source_root / source_rev`。
2. 固定章节：一句话定位、mermaid 时序图/流程图、分阶段详解、关键数据结构表、
   读源码的坑、与其他流程的衔接、锚点表。
3. 所有源码位置必须写成相对当前 Markdown 文档可点击的 VSCode 锚点：
   `[文件名:行号](../../../DanmakuFlameMaster/相对路径#L行号)`，行段写 `#L32-L45`。
4. 行号必须是实际读代码确认的；拿不准的写「未确认」，不要编造。
5. 本仓库**无法编译/运行**（没有 Android SDK/ndk-build，Gradle 插件版本也很旧），
   所有结论均为静态阅读；涉及运行时行为的结论要标 `confidence: medium` 并在坑中说明。

---

## 六、校验脚本

| 脚本 | 作用 |
| --- | --- |
| `plan/verify_anchors.py` | 校验 `docs/*.md` 中所有 `../../../DanmakuFlameMaster/` 链接：目标文件存在、行号在范围内、行段有序，输出统计与 `plan/_audit.md` |

要求 100% 通过后才算完成。

---

## 七、执行顺序

1. 批次 0（总控）：冻结契约与本计划，写 `00-overview.md` / `INDEX.md`。
2. 批次 1（并行）：FLOW-03（模型）、FLOW-04（解析）—— 先建立数据与输入词汇表。
3. 批次 2（并行）：FLOW-01（视图与 Handler）、FLOW-02（时钟与循环）、FLOW-05（过滤排版）—— 依赖批次 1 的模型与接口。
4. 批次 3（并行）：FLOW-06（绘制与缓存）—— 收尾在渲染器之后。
5. 批次 4（总控）：跑 `verify_anchors.py`，`plan/_audit.md` 0 失败；抽查时序图与源码一致。
