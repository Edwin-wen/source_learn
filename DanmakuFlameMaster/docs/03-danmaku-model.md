---
doc_id: FLOW-03
title: 弹幕模型、坐标公式与时间轴数据结构
owner: danmaku-model
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/DanmakuFlameMaster
source_rev: e2846461a09e
---

# FLOW-03 · 弹幕模型、坐标公式与时间轴数据结构

## 1. 一句话总览

DFM 用 `BaseDanmaku` 作为所有弹幕的公共状态容器，用 `R2LDanmaku`、`FTDanmaku`、
`FBDanmaku`、`L2RDanmaku`、`SpecialDanmaku` 分别实现不同运动公式的
`layout()/getRectAtTime()/getLeft..getBottom()`；`DanmakuFactory` 按类型创建实例并
统一计算共享 `Duration` 和视口缩放；`Danmakus` 提供按时间/纵坐标排序的集合与时间窗口
查询；`DanmakuUtils` 提供碰撞、比较、缓存构建与文本拆行辅助。本文不讲渲染器如何遍历
（FLOW-05）和缓存线程（FLOW-06）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant P as BiliDanmukuParser/调用方
    participant C as DanmakuContext
    participant F as DanmakuFactory
    participant M as BaseDanmaku 子类
    participant D as Danmakus
    participant R as DanmakuRenderer

    P->>C: mDanmakuFactory.createDanmaku(type, context)
    C->>F: createDanmaku(type, viewportWidth, viewportHeight, scale, speed)
    F->>F: updateViewportState -> Duration
    F-->>P: R2L/FT/FB/L2R/Special 实例
    P->>M: setTime / setTimer / flags / text
    P->>D: addItem(M)
    loop 渲染时
        R->>M: isTimeOut / hasPassedFilter / isLate
        R->>M: measure(displayer,false)
        R->>M: layout(displayer, x, y)
        R->>M: getRectAtTime(displayer, time)
    end
```

## 3. 分阶段详解

### 3.1 `BaseDanmaku` 的状态合同

`BaseDanmaku` 的公共字段/方法决定了后续所有层的语义：

- 类型常量：`TYPE_SCROLL_RL=1`、`TYPE_SCROLL_LR=6`、`TYPE_FIX_TOP=5`、
  `TYPE_FIX_BOTTOM=4`、`TYPE_SPECIAL=7`；另有一个未使用的 `TYPE_MOVEABLE_XXX=0`：
  [BaseDanmaku.java:21-35](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L21-L35)。
- 时间轴核心：`time`（显示时间）、`timeOffset`、`mTimer`；`getActualTime()` 按
  `flags.SYNC_TIME_OFFSET_RESET_FLAG` 决定是否把 `timeOffset` 加上：
  [BaseDanmaku.java:346-381](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L346-L381)。
- 生命周期判断：`isTimeOut` 判断 `ctime-getActualTime() >= duration.value`；
  `isOutside` 判断 `dtime<=0 || dtime>=duration.value`；`isLate` 判断
  `timer.currMillisecond < getActualTime()`：
  [BaseDanmaku.java:261-280](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L261-L280)。
- 可见性与 flag 机制：`isShown()` 需要 `visibility==VISIBLE` **且**
  `visibleResetFlag==flags.VISIBLE_RESET_FLAG`；`measure`/`prepare`/`filter` 也各自带
  reset flag，这些 flag 的值由 `GlobalFlagValues` 的 `update*Flag/resetAll` 推进：
  [BaseDanmaku.java:233-305](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L233-L305)、
  [GlobalFlagValues.java:3-45](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/GlobalFlagValues.java#L3-L45)。
- 测量与缓存：`paintWidth/paintHeight` 默认 -1；`draw(displayer)` 委托给 displayer；
  文本多行拆分由 `fillText` 按 `BaseDanmaku.DANMAKU_BR_CHAR` 处理：
  [BaseDanmaku.java:38-44](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L38-L44)、
  [BaseDanmaku.java:221-257](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L221-L257)。

### 3.2 运动类型公式

#### R2L（从右往左滚动）

`R2LDanmaku.measure` 先调用 `super.measure`，再计算
`mDistance = dispWidth + paintWidth`、`mStepX = mDistance / duration`；
`getAccurateLeft(disp, currTime) = dispWidth - elapsedTime * mStepX`（超过时长时返回
`-paintWidth`）；`layout` 在 `0 < delta < duration` 时设置 x/y 并可见，否则不可见：
[R2LDanmaku.java:44-118](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/R2LDanmaku.java#L44-L118)。

#### L2R（从左往右滚动）

继承 `R2LDanmaku`，`layout` 改为从 `-paintWidth` 开始向右移动；`getAccurateLeft`
使用 `elapsedTime * mStepX - paintWidth` 的等价公式；`getRectAtTime` 的左右边界由
`getAccurateLeft` 推导：
[L2RDanmaku.java:20-89](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/L2RDanmaku.java#L20-L89)。

#### FT / FB（顶端/底端固定）

`FTDanmaku` 的 x 固定在 `(dispWidth - paintWidth) / 2`，`getLeft` 缓存上次宽度下的值；
`layout` 仅在有效时间段内显示；`FBDanmaku` 直接继承 `FTDanmaku`，只把 `getType()` 改为
`TYPE_FIX_BOTTOM`：
[FTDanmaku.java:41-109](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/FTDanmaku.java#L41-L109)、
[FBDanmaku.java:19-29](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/FBDanmaku.java#L19-L29)。

#### Special（type=7）

`SpecialDanmaku.getRectAtTime` 按 `currTime - getActualTime()` 计算 alpha 渐变、平移和
折线路径；支持 `isQuadraticEaseOut` 缓动；`ScaleFactor` 在视口尺寸变化时按比例缩放
begin/end/linePath；`setAlphaData`、`setLinePathData`、`setTranslationData` 都是解析后
由外部填充：
[SpecialDanmaku.java:146-233](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/SpecialDanmaku.java#L146-L233)、
[SpecialDanmaku.java:293-337](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/SpecialDanmaku.java#L293-L337)。

### 3.3 `DanmakuFactory`：创建与全局缩放

- `DanmakuFactory.createDanmaku(type, viewportWidth, viewportHeight, viewportSizeFactor,
  scrollSpeedFactor)` 先 `updateViewportState`：当宽/高/缩放变化时计算
  `REAL_DANMAKU_DURATION = 3800 * (viewportSizeFactor * width / 682)`，夹在
  `MIN_DANMAKU_DURATION=4000` 与 `MAX_DANMAKU_DURATION_HIGH_DENSITY=9000` 之间；
  然后按 type switch 创建实例，type=7 额外设置 `mScaleFactor`：
  [DanmakuFactory.java:132-190](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L132-L190)、
  [DanmakuFactory.java:192-216](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L192-L216)。
- `MAX_Duration_Scroll_Danmaku` 是**所有滚动弹幕共享的同一个 `Duration` 对象**；
  视口变化时 `setValue` 会连带影响已存在滚动弹幕的 duration（因为持有同一引用）：
  [DanmakuFactory.java:136-146](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L136-L146)。
- `Duration` 自己保存 `mInitialDuration` 和 `factor`，`setValue` 重新乘 factor：
  [Duration.java:4-27](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/Duration.java#L4-L27)。
- `updateMaxDanmakuDuration` 取 scroll/fix/special 三类最大 duration，并至少为
  `COMMON_DANMAKU_DURATION`、`REAL_DANMAKU_DURATION`；这个值被 `DrawTask` 用作
  屏幕时间窗口半宽：
  [DanmakuFactory.java:218-228](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L218-L228)。

### 3.4 `Danmakus` 集合与窗口查询

- `Danmakus` 按 `sortType` 选 `LinkedList`（`ST_BY_LIST`）或 `TreeSet`（按 time / ypos /
  ypos desc 的比较器）；`addItem/removeItem/clear` 都用 `mLockObject` 同步；`mSize` 用
  `AtomicInteger` 计数：
  [Danmakus.java:37-143](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/Danmakus.java#L37-L143)。
- `sub(start,end)` 返回时间窗口内的弹幕集合（`subnew` 复制成新集合）；`forEach`/
  `forEachSync` 遍历，`forEachSync` 在同步锁内调用 consumer：
  [Danmakus.java:164-213](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/Danmakus.java#L164-L213)、
  [Danmakus.java:292-306](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/Danmakus.java#L292-L306)。
- `DanmakuUtils.compare` 先按 time，再按 index；理论上最后比较 hashCode，但当前代码最后
  一行是 `obj1.hashCode() - obj1.hashCode()`，恒为 0：
  [DanmakuUtils.java:128-154](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/DanmakuUtils.java#L128-L154)。

### 3.5 `DanmakuUtils` 其它辅助

- `willHitInDuration` 要求 `d1` 与 `d2` 类型相同且 `d1` 未 outside；dTime<=0 直接认为碰撞；
  固定弹幕直接返回 true；滚动弹幕用 `checkHitAtTime` 检查起始与结束两个时刻的矩形相交：
  [DanmakuUtils.java:36-85](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/DanmakuUtils.java#L36-L85)。
- `buildDanmakuDrawingCache` 按 `paintWidth/paintHeight` 构建 `DrawingCache`，用
  `AbsDisplayer.drawDanmaku(..., fromWorkerThread=true)` 画到 holder canvas；硬件加速时
  调用 `holder.splitWith(...)` 避免单张 bitmap 超过 Canvas 上限：
  [DanmakuUtils.java:87-102](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/DanmakuUtils.java#L87-L102)。
- `isDuplicate` 只比较 `text`，且 `obj1 == obj2` 时返回 false；并不比较时间：
  [DanmakuUtils.java:108-126](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/DanmakuUtils.java#L108-L126)。
- `fillText` 用 `DANMAKU_BR_CHAR` 拆行；常量定义是 `"/n"` 而不是 `"\n"`：
  [DanmakuUtils.java:160-171](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/DanmakuUtils.java#L160-L171)、
  [BaseDanmaku.java:23](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L23)。

## 4. 关键数据结构

| 结构/字段 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `BaseDanmaku` | [BaseDanmaku.java:21](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L21) | 所有弹幕的公共字段/合同 |
| `R2LDanmaku.mStepX` | [R2LDanmaku.java:33](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/R2LDanmaku.java#L33) | 每毫秒 x 位移 |
| `FTDanmaku.mLastLeft` | [FTDanmaku.java:30](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/FTDanmaku.java#L30) | 固定弹幕水平居中缓存 |
| `SpecialDanmaku.ScaleFactor` | [SpecialDanmaku.java:21](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/SpecialDanmaku.java#L21) | 特殊弹幕视口缩放 |
| `DanmakuFactory` | [DanmakuFactory.java:30](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L30) | 共享 duration 与实例工厂 |
| `Danmakus.items` | [Danmakus.java:33](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/Danmakus.java#L33) | List/TreeSet 数据容器 |
| `DanmakuTimer` | [DanmakuTimer.java:19](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/DanmakuTimer.java#L19) | 时间轴与帧间隔 |

## 5. 读源码时的坑

1. **`BaseDanmaku.getType()` 的旧注释和常量不一致**：注释写着 `TYPE_SCROLL_RL = 0`、
   `TYPE_SCROLL_LR = 2`、`TYPE_FIX_TOP = 3`，但实际常量是 1/6/5/4/7；
   `DanmakuFactory` 的 switch 和所有过滤器都以实际常量为准。
   证据：[BaseDanmaku.java:25-35](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L25-L35)、
   [BaseDanmaku.java:318-324](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L318-L324)。
2. **换行标记是 `"/n"`（斜杠+n），不是 `"\n"`**：`DanmakuUtils.fillText` 用它来拆
   `danmaku.lines`，所以数据源里如果写真正的换行符不会拆行，必须写 `/n`。
   证据：[BaseDanmaku.java:23](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L23)、
   [DanmakuUtils.java:160-171](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/DanmakuUtils.java#L160-L171)。
3. **`DanmakuUtils.compare` 的 hashCode 比较写错了**：最后一行 `obj1.hashCode() - obj1.hashCode()`
   恒为 0，导致 time 和 index 都相同的两条弹幕在比较器中永远等价；若依赖 TreeSet 去重
   或稳定性，需要知道这个行为。
   证据：[DanmakuUtils.java:146-154](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/DanmakuUtils.java#L146-L154)。
4. **SpecialDanmaku 直接用手写字段初始化会 NPE**：`getRectAtTime` 直接调用
   `mScaleFactor.isUpdated(...)`，没有 null 检查；创建 type=7 弹幕应走
   `DanmakuFactory.createDanmaku(7, ...)` 而不是 `new SpecialDanmaku()`。
   证据：[SpecialDanmaku.java:146-160](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/SpecialDanmaku.java#L146-L160)、
   [DanmakuFactory.java:173-186](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L173-L186)。
5. **所有滚动弹幕共享同一个 `Duration` 引用**：修改 factory 的 duration 会改变已经创建
   的 R2L/L2R 实例的 `duration.value`（除非后来重新创建了新的 Duration 对象）。
   证据：[DanmakuFactory.java:136-143](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L136-L143)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| in | FLOW-04 | parser 创建好的 `BaseDanmaku` 实例及 flags/timer | H-PARSER-DANMAKUS |
| out | FLOW-04/05 | `DanmakuFactory.createDanmaku` 的创建接口 | H-MODEL-FACTORY |
| out | FLOW-05 | `layout/getRectAtTime/getType` 供过滤、碰撞和行分配 | H-TASK-DRAW |
| out | FLOW-06 | `draw(displayer)` 与 `getDrawingCache` 供缓存/绘制 | H-DISPLAYER-DRAW |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `BaseDanmaku` | [BaseDanmaku.java:21](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/BaseDanmaku.java#L21) | 弹幕基类 |
| `R2LDanmaku` | [R2LDanmaku.java:21](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/R2LDanmaku.java#L21) | 右向左滚动 |
| `FTDanmaku` | [FTDanmaku.java:22](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/FTDanmaku.java#L22) | 顶部固定 |
| `FBDanmaku` | [FBDanmaku.java:19](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/FBDanmaku.java#L19) | 底部固定 |
| `L2RDanmaku` | [L2RDanmaku.java:20](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/L2RDanmaku.java#L20) | 左向右滚动 |
| `SpecialDanmaku` | [SpecialDanmaku.java:19](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/SpecialDanmaku.java#L19) | 高级弹幕 |
| `DanmakuFactory.createDanmaku` | [DanmakuFactory.java:132](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L132) | 工厂创建与缩放 |
| `Danmakus.sub` | [Danmakus.java:174](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/Danmakus.java#L174) | 时间窗口查询 |
| `DanmakuUtils.willHitInDuration` | [DanmakuUtils.java:36](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/DanmakuUtils.java#L36) | 碰撞判定 |
