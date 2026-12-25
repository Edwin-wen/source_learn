---
doc_id: FLOW-02
title: 更新线程模型、时钟同步与每帧绘制循环
owner: timer-render-loop
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/DanmakuFlameMaster
source_rev: e2846461a09e
---

# FLOW-02 · 更新线程模型、时钟同步与每帧绘制循环

## 1. 一句话总览

本文只讲**时间如何推动帧**：`DrawHandler` 的三种 `updateMethod`（Choreographer、独立
`UpdateThread`、当前 Handler 线程自驱动）如何每帧调用 `syncTimer()` 和
`mDanmakuView.drawDanmakus()`，`DanmakuTimer`/`SystemClock` 如何形成当前时间，
`DrawTask` 如何用当前时间开窗口取弹幕，以及 pause/seek/同步模式如何修正时间基准。
本文不讲 Canvas 绘制细节（FLOW-06）、弹幕坐标公式（FLOW-03）和过滤规则（FLOW-05）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant H as DrawHandler
    participant U as Choreographer / UpdateThread / Handler
    participant T as DanmakuTimer
    participant V as DanmakuView
    participant D as DrawTask
    participant R as DanmakuRenderer

    H->>U: sendEmptyMessage(UPDATE)
    alt updateMethod = 0 (Choreographer)
        U->>H: doFrame() -> sendEmptyMessage(UPDATE)
    else updateMethod = 1 (独立线程)
        U->>H: UpdateThread 循环：drawDanmakus()
    else updateMethod = 2 (当前线程)
        U->>H: updateInCurrentThread()
    end
    H->>T: syncTimer(startMS) 返回帧间隔 d
    H->>V: drawDanmakus()
    V->>H: draw(canvas)
    H->>D: draw(mDisp)
    D->>T: 读取 currMillisecond
    D->>D: drawDanmakus: sub(begin,end) 取屏内候选
    D->>R: draw(disp, danmakus, startRenderTime, state)
    R-->>D: RenderingState
    D-->>H: RenderingState
    H->>H: waitRendering 或发送下一帧 UPDATE
```

## 3. 分阶段详解

### 3.1 三种更新方法的选择

- `DanmakuContext.updateMethod` 默认 `0`，注释明确：0=Choreographer 驱动 DrawHandler 线程，
  1=独立 “DFM Update” 线程，2=DrawHandler 线程自驱动；API<16 时 0 会被降级为 2：
  [DanmakuContext.java:123-130](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuContext.java#L123-L130)、
  [DrawHandler.java:667-677](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L667-L677)。
- `DrawHandler.prepare()` 创建消息并记录 `mFrameCallback`（方法 0）或
  `mUpdateInSeparateThread`（方法 1）；`UPDATE` 消息按 `mContext.updateMethod` 分发：
  [DrawHandler.java:196-206](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L196-L206)、
  [DrawHandler.java:275-283](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L275-L283)。
- `updateInCurrentThread()`：调用 `syncTimer`，若返回负 delay 且不是 non-block 模式，则延迟
  `60-d` 再发 `UPDATE`；否则调用 `drawDanmakus()`，处理大耗时校正、不可见/空屏休眠：
  [DrawHandler.java:384-418](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L384-L418)。
- `updateInNewThread()`：启动名为 `DFM Update` 的 `UpdateThread`，循环里以
  `mFrameUpdateRate - dTime` 控制节拍，然后 `syncTimer` + `drawDanmakus()`；线程退出条件
  `isQuited() || quitFlag`：
  [DrawHandler.java:419-461](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L419-L461)、
  [UpdateThread.java:4-24](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/UpdateThread.java#L4-L24)。
- `updateInChoreographer()`：通过 `Choreographer.postFrameCallback` 注册 `FrameCallback`，
  在 `doFrame` 中发 `UPDATE`，本次回调里先 `syncTimer` 再 `drawDanmakus()`；`d<0` 时本轮
  直接 return：
  [DrawHandler.java:463-500](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L463-L500)。

### 3.2 时钟：`DanmakuTimer` 与 `SystemClock`

- `DanmakuTimer.update(curr)` 记录 `lastInterval=curr-currMillisecond` 并返回该 interval；
  `add(mills)` 等价于 `update(currMillisecond+mills)`：
  [DanmakuTimer.java:32-45](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/DanmakuTimer.java#L32-L45)。
- `SystemClock.uptimeMillis()` 直接封装 `android.os.SystemClock.elapsedRealtime()`（不是
  `uptimeMillis`，因此包含 Deep Sleep 时间）：
  [SystemClock.java:6-13](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/SystemClock.java#L6-L13)。
- `DrawHandler.syncTimer(startMS)` 是整条时钟补偿逻辑的核心：
  - 若处于 seeking/sync 中返回 0；
  - `time = startMS - mTimeBase`；
  - non-block 模式只回调 `updateTimer(timer)`，用 `lastInterval()` 作为 d；
  - 不可见/空屏/等待状态直接 `timer.update(time)`；
  - 正常播放时根据 `gapTime`、`averageTime`、`mCordonTime` 计算本帧推进量 `d`，
    把 `mRemainingTime` 留作下一帧，再 `timer.add(d)`；阈值 `mCordonTime=30/60ms`、
    `mFrameUpdateRate=16ms` 来自 `initRenderingConfigs()`：
    [DrawHandler.java:501-563](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L501-L563)、
    [DrawHandler.java:554-562](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L554-L562)。
- `DrawHandler.getCurrentTime()` 有四种分支：未 ready→0；seeking→目标时间；`quitFlag`
  或非等待→`timer.currMillisecond - mRemainingTime`；等待→`uptimeMillis() - mTimeBase`：
  [DrawHandler.java:873-884](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L873-L884)。
- `notifyRendering()`/`waitRendering(dTime)` 是「空屏时不要空转」的机制：前者清 drawTask
  的 clear flag、清空 `mDrawTimes`，独立线程模式 notify 等待对象，其他模式重发 `UPDATE`；
  后者在 `nothingRendered`/不可见时设置 `mInWaitingState`，定时唤醒或无限等待：
  [DrawHandler.java:760-815](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L760-L815)。

### 3.3 `DrawTask` 每帧做哪些事

`DrawTask.draw(displayer)` 直接调用 `drawDanmakus(displayer, mTimer)`：
[DrawTask.java:255-257](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L255-L257)。

`drawDanmakus` 的步骤：

1. `clearRetainerFlag` 为真时 `mRenderer.clearRetainer()`；有 `danmakuList` 才继续；
2. 从 `disp.getExtraData()` 取 Canvas，`DrawHelper.clearCanvas(canvas)`；
   隐藏且非 `mRequestRender` 时直接返回；
3. 计算 `beginMills = now - MAX_DANMAKU_DURATION - 100`、
   `endMills = now + MAX_DANMAKU_DURATION`；若上次窗口不覆盖当前时间，
   `danmakuList.sub(beginMills,endMills)` 生成新 `screenDanmakus`，否则复用旧窗口；
4. 先绘制 `mRunningDanmakus`（同步模式中保留的正在屏幕上的弹幕），再绘制
   `screenDanmakus`；
5. `beginTracing/endTracing` 重置/汇总 `RenderingState`；无内容时更新 `nothingRendered`、
   `beginTime/endTime`，并在最后一个弹幕超时时触发 `onDanmakusDrawingFinished()`：
   [DrawTask.java:345-413](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L345-L413)、
   [DrawTask.java:499-514](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L499-L514)。

### 3.4 seek / reset / sync 对时间的影响

- `DanmakuView.seekTo(ms)` → `DrawHandler.seekTo` 设置 `mInSeekingAction=true`、
  清 UPDATE/RESUME/SEEK_POS，再发 `SEEK_POS`：
  [DanmakuView.java:437-442](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L437-L442)、
  [DrawHandler.java:637-644](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L637-L644)。
- `DrawTask.seek(mills)` 会 `reset()`、更新 visible/firstShown/syncOffset/prepare 四组
  flag、重建 `mRunningDanmakus`、设置 `mStartRenderTime = mills<1000 ? 0 : mills`，
  重置 `mRenderingState` 和窗口缓存：
  [DrawTask.java:260-287](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L260-L287)。
- `DrawTask.requestSync(fromTime,toTime,offset)` 把 `mRenderingState` 中的运行中弹幕转成
  `mRunningDanmakus`，对每条累加 `timeOffset`，移除已经 outside 或 offset 为 0 的项，
  再把 `mStartRenderTime=toTime`：
  [DrawTask.java:425-445](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L425-L445)。
- `DrawHandler.draw` 在每次绘制前检查 `mContext.danmakuSync`：若 sync 状态为
  `SYNC_STATE_PLAYING` 且 `|offset| > threshold`，则 `drawTask.requestSync(...)`、
  `timer.update(toTime)`、修正 `mTimeBase`；若 `SYNC_STATE_HALT` 且正在播放，则调用
  `pause()`：
  [DrawHandler.java:713-744](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L713-L744)。

## 4. 关键数据结构

| 结构/字段 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `DanmakuTimer.currMillisecond/lastInterval` | [DanmakuTimer.java:19-22](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/DanmakuTimer.java#L19-L22) | 全局播放时间与上一次推进量 |
| `DrawHandler.mTimeBase` | [DrawHandler.java:93](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L93) | `uptimeMillis` 到弹幕时间的零点 |
| `mFrameUpdateRate/mCordonTime` | [DrawHandler.java:121-125](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L121-L125) | 帧节拍与卡顿阈值 |
| `mDrawTimes` | [DrawHandler.java:115](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L115) | 最近 500 帧绘制耗时，用于 `getAverageRenderingTime` |
| `RenderingState` | [DrawTask.java:506](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L506) | `beginTime/endTime/nothingRendered` 等统计 |
| `mRunningDanmakus` | [DrawTask.java:73](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L73) | 同步模式下屏幕上仍在运动的弹幕集合 |

## 5. 读源码时的坑

1. **`START` 会落入 `SEEK_POS` 再落入 `RESUME`**：`START` 只设置 `pausedPosition`，随后的
   `SEEK_POS` 分支会执行 `quitFlag=true; quitUpdateThread(); ...`，再落入 `RESUME` 改回
   `quitFlag=false`。所以在 `START` 消息里不能假设只执行了设置 `pausedPosition` 这一件事。
   证据：[DrawHandler.java:236-274](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L236-L274)。
2. **`mTimer.currMillisecond` 不是墙钟时间**：`syncTimer` 会按平均渲染耗时/帧率做步进
   平滑（`d = averageTime + gapTime/16` 等），并保留 `mRemainingTime`；所以 `getCurrentTime()`
   在等待状态下才直接读墙钟，播放时应使用 `timer` 的平滑值。
   证据：[DrawHandler.java:501-546](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L501-L546)、
   [DrawHandler.java:873-884](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L873-L884)。
3. **`DrawTask.drawDanmakus` 的窗口是「按时间」而不是「按屏幕」**：取
   `now ± MAX_DANMAKU_DURATION`，再交给渲染器按 `isOutside/isLate` 判断；`screenDanmakus`
   只是时间窗口缓存，不代表全部在屏幕上。
   证据：[DrawTask.java:350-375](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L350-L375)。
4. **独立 `UpdateThread` 是 `DrawHandler` 内部匿名子类，不是公共 Thread 实现**：公共
   `UpdateThread` 只是带 `mIsQuited` 标志的薄类，真正循环写在
   `updateInNewThread()` 里：
   [DrawHandler.java:419-461](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L419-L461)、
   [UpdateThread.java:4-24](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/UpdateThread.java#L4-L24)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| in | FLOW-01 | `DrawHandler` 的 UPDATE/START/PAUSE/SEEK 消息 | H-HANDLER-MSG |
| out | FLOW-05 | 每帧把时间窗口 `screenDanmakus` 交给渲染器 | H-TASK-DRAW |
| out | FLOW-06 | `DrawTask.draw` 中 `mDisp` 的 `getExtraData()` Canvas 与 `draw` 返回 | H-DISPLAYER-DRAW |
| in | FLOW-03 | 弹幕时间/时长/可见性判断依赖 `BaseDanmaku` | H-MODEL-FACTORY |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `DanmakuContext.updateMethod` | [DanmakuContext.java:130](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuContext.java#L130) | 选择更新线程模型 |
| `handleMessage` | [DrawHandler.java:196](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L196) | 消息分发 |
| `updateInCurrentThread` | [DrawHandler.java:384](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L384) | 当前线程驱动 |
| `updateInNewThread` | [DrawHandler.java:419](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L419) | 独立 UpdateThread |
| `updateInChoreographer` | [DrawHandler.java:471](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L471) | Choreographer 驱动 |
| `syncTimer` | [DrawHandler.java:501](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L501) | 时间推进与补偿 |
| `waitRendering` | [DrawHandler.java:782](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L782) | 空屏休眠/唤醒 |
| `DrawTask.drawDanmakus` | [DrawTask.java:345](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L345) | 每帧取窗口并渲染 |
