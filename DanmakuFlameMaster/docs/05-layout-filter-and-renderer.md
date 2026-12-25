---
doc_id: FLOW-05
title: 过滤链、碰撞行分配与 DanmakuRenderer
owner: layout-filter
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/DanmakuFlameMaster
source_rev: e2846461a09e
---

# FLOW-05 · 过滤链、碰撞行分配与 DanmakuRenderer

## 1. 一句话总览

一帧里 `DanmakuRenderer.draw` 用 `IDanmakus.forEachSync(Consumer)` 遍历候选弹幕；`Consumer.accept`
按固定顺序完成：超时回收 → 偏移弹幕延迟 → 第一次过滤 → 按开始时间/priority 跳过 →
late/缓存回调 → 计数 → 测量 → prepare → `DanmakusRetainer.fix` 分配坐标 → `drawItem.draw(disp)`。
其中 `DanmakusRetainer` 内部再次调用 verifier（MaximumLines/Overlapping 二次过滤），
`DanmakuContext` 的配置修改通过回调通知 `DrawTask` 调整 retainer/verifier/alignBottom。
本文不讲弹幕坐标公式（FLOW-03）和 Android Displayer 的缓存实现（FLOW-06）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant DT as DrawTask.drawDanmakus
    participant R as DanmakuRenderer.draw
    participant C as Consumer.accept
    participant F as DanmakuFilters
    participant RET as DanmakusRetainer
    participant V as Verifier
    participant M as BaseDanmaku
    participant D as AndroidDisplayer

    DT->>R: draw(disp, screenDanmakus, startRenderTime, state)
    R->>R: danmakus.forEachSync(mConsumer)
    loop 每条候选 danmaku
        C->>M: isTimeOut()
        C->>M: isOffset()/hasPassedFilter()/isFiltered()
        C->>F: filter(...) (首次)
        C->>M: isLate() -> cacheManager.addDanmaku
        C->>M: measure()/prepare()
        C->>RET: fix(drawItem, disp, mVerifier)
        RET->>M: layout(disp, x, topPos)
        RET->>V: skipLayout? -> F.filterSecondary
        C->>D: drawItem.draw(disp)
        C->>C: state.addCount/addTotalCount/appendRunning
    end
```

## 3. 分阶段详解

### 3.1 `DanmakuRenderer.draw` 与 `Consumer.accept` 的顺序

`DanmakuRenderer` 继承 `Renderer implements IRenderer`；`draw` 设置 `mStartTimer`、
`mConsumer` 的 disp/renderingState/startRenderTime，然后调用
`danmakus.forEachSync(mConsumer)`：
[DanmakuRenderer.java:164-170](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L164-L170)。

`Consumer.accept` 的关键判断（按代码顺序）：

1. `drawItem.isTimeOut()`：调用 `disp.recycle(drawItem)`；如果是运行中集合返回
   `ACTION_REMOVE`，否则 `ACTION_CONTINUE`；
2. 非 running 且 `drawItem.isOffset()`（同步时间偏移弹幕）：跳过；
3. `!hasPassedFilter()` 时调用
   `mContext.mDanmakuFilters.filter(drawItem, indexInScreen, totalSizeInScreen, timer, false, context)`；
4. `getActualTime() < startRenderTime || (priority==0 && isFiltered())`：跳过；
5. `isLate()`：若在缓存模式且该弹幕无 drawing cache，则 `mCacheManager.addDanmaku(drawItem)`，
   然后 `ACTION_BREAK`（截断本帧后续更晚的弹幕）；
6. R2L 弹幕递增 `indexInScreen`（只有滚动弹幕参与同屏密度）；
7. 未测量则 `measure(disp,false)`，未 prepared 则 `prepare(disp,false)`；
8. `mDanmakusRetainer.fix(drawItem, disp, mVerifier)`（见 3.2）；
9. `isShown()` 后：跳过底部越界的无换行弹幕；`drawItem.draw(disp)` 根据返回的
   `CACHE_RENDERING/TEXT_RENDERING` 调整 cache hit/miss，若 miss 且有 cacheManager 则
   加入缓存队列；`addCount`/`addTotalCount`/`appendToRunningDanmakus`；首次显示触发
   `OnDanmakuShownListener`：
   [DanmakuRenderer.java:32-115](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L32-L115)。

### 3.2 `DanmakusRetainer.fix` 的行分配

- 入口 `fix(BaseDanmaku, IDisplayer, Verifier)` 按 `getType()` 分派给 rldr/lrdr/ftdr/fbdr
  四个 `IDanmakusRetainer`，type=7 直接 `danmaku.layout(disp,0,0)`：
  [DanmakusRetainer.java:50-72](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakusRetainer.java#L50-L72)。
- `AlignTopRetainer`（滚动默认）维护按 y 排序的 `mVisibleDanmakus`；对未显示的弹幕遍历
  屏幕内可见弹幕，用 `DanmakuUtils.willHitInDuration` 检查冲突，选择可插入位置/最小 right
  行，越界则回到底部或标记 `isOutOfVerticalEdge`；最后调用 `verifier.skipLayout`（若失败
  则 return），最后 `drawItem.layout(disp, left, topPos)` 并加入 `mVisibleDanmakus`：
  [DanmakusRetainer.java:115-287](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakusRetainer.java#L115-L287)。
- `FTDanmakusRetainer` 只改垂直边界判断（`topPos+paintHeight > disp.getHeight()` 才算越界）；
  `AlignBottomRetainer` 按倒序 ypos 集合从底部向上排，`alignBottom` 为 true 时滚动/固定顶
  弹幕使用 AlignBottomRetainer：
  [DanmakusRetainer.java:295-451](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakusRetainer.java#L295-L451)、
  [DanmakusRetainer.java:35-48](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakusRetainer.java#L35-L48)。
- verifier 的实现在 `DanmakuRenderer.verifier`：`priority==0` 且
  `filterSecondary(danmaku, lines, 0, mStartTimer, willHit, mContext)` 为 true 时
  `danmaku.setVisibility(false)` 并返回 true：
  [DanmakuRenderer.java:121-132](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L121-L132)。

### 3.3 `DanmakuFilters`：filter 位与两阶段

过滤器以 tag 字符串保存在两个 `TreeMap`（`filters` 主过滤、`filtersSecondary` 二次过滤），
`mFilterArray`/`mFilterArraySecondary` 是排序后的快照；`filter()` 遍历主过滤并在第一个返回
true 时 break，同时写入 `danmaku.filterResetFlag = FILTER_RESET_FLAG`；`filterSecondary()`
遍历第二组并返回是否过滤：
[DanmakuFilters.java:553-578](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DanmakuFilters.java#L553-L578)。

| 位 / tag | 过滤类 | 条件（按代码） |
| --- | --- | --- |
| `FILTER_TYPE_TYPE` / 1010 | `TypeDanmakuFilter` | `mFilterTypes.contains(danmaku.getType())` |
| `FILYER_TYPE_QUANTITY` / 1011 | `QuantityDanmakuFilter` | 仅 R2L；按 `mMaximumSize`/`mFilterFactor` 与上次跳过时间比较 |
| `FILTER_TYPE_ELAPSED_TIME` / 1012 | `ElapsedTimeFilter` | 仅 isOutside 且 `uptime - timer.currMillisecond >= 20ms` |
| `FILTER_TYPE_TEXTCOLOR` / 1013 | `TextColorFilter` | 颜色白名单反转（见源码） |
| `FILTER_TYPE_USER_ID` / 1014 | `UserIdFilter` | 用户 id 黑名单 |
| `FILTER_TYPE_USER_HASH` / 1015 | `UserHashFilter` | 用户 hash 黑名单 |
| `FILTER_TYPE_USER_GUEST` / 1016 | `GuestFilter` | `mBlockGuestDanmaku && danmaku.isGuest` |
| `FILTER_TYPE_DUPLICATE_MERGE` / 1017 | `DuplicateMergingFilter` | 同屏同 text 去重，带 passed/blocked/current 三集合 |
| `FILTER_TYPE_MAXIMUM_LINES` / 1018 | `MaximumLinesFilter` | `lines >= maxLines.get(type)`（在 verifier 的 secondary 阶段） |
| `FILTER_TYPE_OVERLAPPING` / 1019 | `OverlappingFilter` | `enabled.get(type)` 且 `willHit`（secondary 阶段） |

证据：过滤位与类定义见 [DanmakuFilters.java:24-35](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DanmakuFilters.java#L24-L35)，各类
`filter` 实现见 [DanmakuFilters.java:65-527](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DanmakuFilters.java#L65-L527)；
`registerFilter`/`unregisterFilter` 变更数组见
[DanmakuFilters.java:647-680](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DanmakuFilters.java#L647-L680)。

### 3.4 `DanmakuContext` 配置如何传到 DrawTask

`DanmakuContext` 持有 `mDisplayer`、`mGlobalFlagValues`、`mDanmakuFilters`、
`mDanmakuFactory`、`cachingPolicy`；`registerConfigChangedCallback` 用
`WeakReference<ConfigChangedCallback>` 列表保存回调，所有 setter 最终调用
`notifyConfigureChanged(tag, values...)`：
[DanmakuContext.java:70-107](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuContext.java#L70-L107)、
[DanmakuContext.java:645-689](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuContext.java#L645-L689)。

`DrawTask` 构造时注册回调，`handleOnDanmakuConfigChanged` 对 tag 的响应：

- `MAXIMUM_NUMS_IN_SCREEN`/null：直接视为 handled；
- `DUPLICATE_MERGING_ENABLED`：注册/注销 duplicate filter；
- `SCALE_TEXTSIZE`/`SCROLL_SPEED_FACTOR`/`DANMAKU_MARGIN`：`requestClearRetainer()` 并返回
  false（让 listener 继续触发 redraw）；
- `MAXIMUN_LINES`/`OVERLAPPING_ENABLE`：重新设置 renderer 的 verifier enabled；
- `ALIGN_BOTTOM`：`mRenderer.alignBottom(enable)`：
  [DrawTask.java:455-488](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L455-L488)。

### 3.5 `RenderingState` 的作用

`IRenderer.RenderingState` 保存 `timer`、`indexInScreen/totalSizeInScreen`、各类型计数、
`totalDanmakuCount/lastTotalDanmakuCount`、`consumingTime`、`beginTime/endTime`、
`nothingRendered`、`cacheHitCount/cacheMissCount` 及 `runningDanmakus`：
[IRenderer.java:43-147](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/IRenderer.java#L43-L147)。
`DrawTask.beginTracing/endTracing` 在每次渲染前后 reset/收尾并把 `lastDanmaku` 和 endTime
写回状态：
[DrawTask.java:499-514](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L499-L514)。

## 4. 关键数据结构

| 结构/字段 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `DanmakuRenderer.mVerifier` | [DanmakuRenderer.java:121](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L121) | secondary 过滤的 verifier |
| `Consumer` | [DanmakuRenderer.java:32](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L32) | 遍历单条弹幕的渲染状态 |
| `RetainerState` | [DanmakusRetainer.java:106](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakusRetainer.java#L106) | 行分配中间结果 |
| `mVisibleDanmakus` | [DanmakusRetainer.java:188](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakusRetainer.java#L188) | 当前可见集合（按 y 排序） |
| `mFilterArray` | [DanmakuFilters.java:585](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DanmakuFilters.java#L585) | 主过滤数组快照 |
| `ConfigChangedCallback` | [DanmakuContext.java:645](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuContext.java#L645) | 弱引用配置回调 |

## 5. 读源码时的坑

1. **`Consumer.accept` 的 `isFiltered()` 只在 `priority == 0` 时生效**：priority>0 的弹幕
   即使 `filter` 标记了 `mFilterParam` 也会继续走测量/排版/绘制；但 `filterSecondary`
   同样只在 `DanmakuRenderer.verifier` 里检查 `danmaku.priority == 0`。因此高优先级弹幕
   可能绕过所有主/次过滤。
   证据：[DanmakuRenderer.java:50-58](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L50-L58)、
   [DanmakuRenderer.java:121-130](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L121-L130)。
2. **`filter()` 只执行到第一个过滤掉它的 filter，但所有 filter 的 `mFilterParam` 是位掩码**；
   同时 `filterResetFlag` 只在 `hasPassedFilter()` 为 false 时重新计算一次。重置 flag 的
   责任在 `GlobalFlagValues.updateFilterFlag()`，不是渲染器。
   证据：[DanmakuFilters.java:553-564](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DanmakuFilters.java#L553-L564)、
   [BaseDanmaku.java:282-296](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L282-L296)。
3. **`drawDanmakus` 的窗口不是屏幕范围**：`screenDanmakus` 来自 ±`MAX_DANMAKU_DURATION`
   的时间窗口；`isLate()` 触发时渲染器直接 `ACTION_BREAK`，不是 `CONTINUE`，因此排在它
   后面的弹幕这一帧也不会被处理。
   证据：[DrawTask.java:350-372](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L350-L372)、
   [DanmakuRenderer.java:59-67](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L59-L67)。
4. **`DanmakuContext.setMaximumLines/setOverlapping` 只保存 `Map` 并通知，不直接创建 filter**：
   filter 的实际注册/数据设置要看 `DrawTask` 对 config 回调的处理以及
   `registerFilter` 的 `filter.setData(null)`；README 中的用法与代码不是一一自动完成。
   证据：[DanmakuContext.java:576-611](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuContext.java#L576-L611)、
   [DanmakuContext.java:680-689](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuContext.java#L680-L689)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| in | FLOW-02 | `DrawTask.drawDanmakus` 的时间窗口和 `RenderingState` | H-TASK-DRAW |
| in | FLOW-04 | 候选集合来自 `DrawTask.danmakuList`（parser 产出） | H-PARSER-DANMAKUS |
| out | FLOW-06 | `Consumer` 最后 `drawItem.draw(disp)` 的调用 | H-DISPLAYER-DRAW |
| out | FLOW-02 | `RenderingState` 被写回 `mRenderingState` 供 `DrawHandler.draw` 使用 | H-TASK-DRAW |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `DanmakuRenderer.draw` | [DanmakuRenderer.java:164](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L164) | 一帧遍历入口 |
| `DanmakuRenderer.Consumer.accept` | [DanmakuRenderer.java:39](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakuRenderer.java#L39) | 单条弹幕处理顺序 |
| `DanmakusRetainer.fix` | [DanmakusRetainer.java:50](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakusRetainer.java#L50) | 按类型分发行分配 |
| `AlignTopRetainer.fix` | [DanmakusRetainer.java:193](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakusRetainer.java#L193) | 顶部对齐行分配 |
| `AlignBottomRetainer.fix` | [DanmakusRetainer.java:375](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/renderer/android/DanmakusRetainer.java#L375) | 底部对齐行分配 |
| `DanmakuFilters.filter` | [DanmakuFilters.java:553](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DanmakuFilters.java#L553) | 主过滤遍历 |
| `DanmakuFilters.filterSecondary` | [DanmakuFilters.java:566](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DanmakuFilters.java#L566) | 排版后二次过滤 |
| `DrawTask.onDanmakuConfigChanged` | [DrawTask.java:455](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L455) | 配置变化响应 |
