---
doc_id: FLOW-01
title: 三种 View 与 DrawHandler 生命周期状态机
owner: view-lifecycle
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/DanmakuFlameMaster
source_rev: e2846461a09e
---

# FLOW-01 · 三种 View 与 DrawHandler 生命周期状态机

## 1. 一句话总览

`DanmakuView`（普通 View）、`DanmakuSurfaceView`（SurfaceView）和 `DanmakuTextureView`
（TextureView）都实现 `IDanmakuView` + `IDanmakuViewController`，把 `prepare/start/pause/
resume/seek/stop/release` 转成对同一个 `DrawHandler` 的消息；View 自己只管 Canvas 的锁定、
Surface 回调和 `onDraw`，**真正的状态机在 `DrawHandler`**。本文不展开帧定时算法（FLOW-02）、
弹幕数据格式（FLOW-03/04）与缓存线程（FLOW-06）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant UI as Activity/调用方
    participant V as DanmakuView/SurfaceView/TextureView
    participant H as DrawHandler
    participant T as DrawTask/CacheManagingDrawTask
    participant C as Canvas/View

    UI->>V: prepare(parser, config)
    V->>V: prepare() 创建 DrawHandler
    V->>H: setConfig / setParser / setCallback / prepare()
    H->>H: sendEmptyMessage(PREPARE)
    loop View ready 前
        H->>H: PREPARE 延迟 100ms 重试
    end
    H->>T: createDrawTask(useDrawingCache, timer, ...)
    T->>T: setParser + prepare() -> loadDanmakus
    T-->>H: TaskListener.ready()
    H-->>V: Callback.prepared()
    UI->>V: start()
    V->>H: START(0)
    H->>H: RESUME -> quitFlag=false, send UPDATE
    loop 每个更新节拍
        H->>H: handleMessage(UPDATE)
        H->>V: drawDanmakus()
        V->>C: onDraw(canvas) / surface lockCanvas
        V->>H: draw(canvas)
        H->>T: draw(displayer)
        T-->>H: RenderingState
        H-->>V: canvas 提交
    end
    UI->>V: pause()/seekTo()/resume()/stop()/release()
    V->>H: PAUSE / SEEK_POS / RESUME / QUIT
```

## 3. 分阶段详解

### 3.1 三个 View 的共同外壳

- 三个类都在构造时 `init()`：记录 `mUiThreadId`、设置透明背景、注册
  `DanmakuTouchHelper.instance(this)`。例见
  [DanmakuView.java:89](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L89)、
  [DanmakuSurfaceView.java:82](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuSurfaceView.java#L82)、
  [DanmakuTextureView.java:88](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuTextureView.java#L88)。
- `onTouchEvent` 先交给 `mTouchHelper.onTouchEvent(event)`；命中弹幕/View 点击则消费事件，
  否则才调用 `super.onTouchEvent`：
  [DanmakuView.java:429](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L429)。
- 三个 View 的 `prepare(parser, config)` 流程相同：先私有 `prepare()` 创建 `DrawHandler`，
  再 `setConfig` / `setParser` / `setCallback` / `handler.prepare()`：
  [DanmakuView.java:210-220](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L210-L220)、
  [DanmakuSurfaceView.java:230-237](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuSurfaceView.java#L230-L237)、
  [DanmakuTextureView.java:236-243](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuTextureView.java#L236-L243)。
- **View 差异**：
  - `DanmakuView` 是普通 `View`：`onDraw` 中调用 `handler.draw(canvas)`，由
    `postInvalidateOnAnimation()`/`postInvalidate()` 触发，`lockCanvas()` 用
    `mDrawMonitor` 等上一次 `onDraw` 完成：
    [DanmakuView.java:261-315](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L261-L315)。
  - `DanmakuSurfaceView` 是 `SurfaceView` + `SurfaceHolder.Callback`，用
    `surfaceCreated/surfaceChanged/surfaceDestroyed` 维护 `isSurfaceCreated`，绘制时
    `lockCanvas()` 直接锁 Surface Canvas：
    [DanmakuSurfaceView.java:148-165](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuSurfaceView.java#L148-L165)、
    [DanmakuSurfaceView.java:273](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuSurfaceView.java#L273)。
  - `DanmakuTextureView` 是 `TextureView` + `SurfaceTextureListener`：
    `onSurfaceTextureAvailable` 置 ready，`onSurfaceTextureDestroyed` 停止，
    `onSurfaceTextureSizeChanged` 调 `notifyDispSizeChanged`：
    [DanmakuTextureView.java:153-171](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuTextureView.java#L153-L171)。
- `getLooper(type)` 决定 DrawHandler 运行在哪个线程：`THREAD_TYPE_MAIN_THREAD` 返回主
  Looper，其余类型创建 `HandlerThread`（优先级 urgent/lowest/default）：
  [DanmakuView.java:183-208](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L183-L208)。

### 3.2 `prepare` → `PREPARE` → `prepared`

- `DrawHandler.prepare()` 先设置 `mReady=false`，API<16 且 `updateMethod==0` 时强制改为
  当前线程（`updateMethod=2`）；`updateMethod==0` 创建 `FrameCallback`，`updateMethod==1`
  标记 `mUpdateInSeparateThread=true`；最后发 `PREPARE`：
  [DrawHandler.java:667-677](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L667-L677)。
- `PREPARE` 分支把 `mTimeBase=SystemClock.uptimeMillis()`，如果 parser 未设置或
  `mDanmakuView.isViewReady()` 为 false，延迟 100ms 再发 `PREPARE`，否则调用
  `prepare(Runnable)`：
  [DrawHandler.java:199-214](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L199-L214)。
- `DrawHandler.prepare(Runnable)` 在 `drawTask==null` 时调用 `createDrawTask(...)`；
  `createDrawTask` 先把屏幕尺寸/密度/硬件加速配置写到 `mDisp`，根据
  `mDanmakuView.isDanmakuDrawingCacheEnabled()` 选择 `CacheManagingDrawTask` 或 `DrawTask`，
  再 `task.setParser(mParser); task.prepare()`：
  [DrawHandler.java:564-627](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L564-L627)。
- `DrawTask.prepare()` 调 `loadDanmakus(mParser)`，然后 `mTaskListener.ready()`；`ready()`
  回调里初始化渲染配置并执行最初 `PREPARE` 传入的 runnable：
  [DrawTask.java:308-319](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L308-L319)、
  [DrawHandler.java:564-585](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L564-L585)。
- runnable 将 `pausedPosition=0`、`mReady=true` 并触发外部 `Callback.prepared()`；
  Sample 的典型做法是在这个回调里才调用 `mDanmakuView.start()`：
  [MainActivity.java:229-248](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/MainActivity.java#L229-L248)。

### 3.3 播放状态：START / RESUME / PAUSE / SEEK / QUIT

- `START` 把 `msg.obj` 或 0 记住到 `pausedPosition`，然后**顺序落入** `SEEK_POS` 分支；
  `SEEK_POS` 设置 `quitFlag=true`、退出更新线程、计算 `deltaMs=position-timer.currMillisecond`，
  修正 `mTimeBase -= deltaMs`、`timer.update(position)`、更新测量 flag、`drawTask.seek(position)`：
  [DrawHandler.java:236-251](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L236-L251)。
- `RESUME`：清 PAUSE 消息，`quitFlag=false`；如果已 ready：重置 `mRenderingState`/`mDrawTimes`，
  `mTimeBase = uptimeMillis() - pausedPosition`，`timer.update(pausedPosition)`，发 `UPDATE`，
  `drawTask.start()` 并通知播放状态为 `PLAY_STATE_PLAYING`；未 ready 时延迟 100ms 再试：
  [DrawHandler.java:252-274](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L252-L274)。
- `PAUSE`：清 RESUME/UPDATE，通知 drawTask `PLAY_STATE_PAUSE`；并顺序落入 `QUIT` 的共同尾部
  （保存 `pausedPosition=timer.currMillisecond`、退出更新线程、移除 Choreographer 回调）：
  [DrawHandler.java:300-330](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L300-L330)。
- `QUIT`：清所有消息/回调、`quitFlag=true`、`syncTimerIfNeeded()`、若为独立更新线程则退出、
  若 `what==QUIT` 则 `drawTask.quit()`、`mParser.release()`、必要时退出 Handler Looper：
  [DrawHandler.java:305-330](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L305-L330)。
- `HIDE_DANMAKUS`/`SHOW_DANMAKUS` 维护 `mDanmakusVisible`、`clear/requestHide/requestClear`；
  `showDanmakus(position)` 在 `drawTask!=null` 时可能 `drawTask.start()+seek(start)+requestClear()`：
  [DrawHandler.java:218-235](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L218-L235)、
  [DrawHandler.java:291-304](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L291-L304)。
- `size changed` 通过 View 的 `onLayout` 调 `handler.notifyDispSizeChanged(w,h)`；若尺寸变化
  则更新 displayer size 并发 `NOTIFY_DISP_SIZE_CHANGED`，该消息会更新 measure/visible flag，
  并 `drawTask.requestClearRetainer()`：
  [DanmakuView.java:341-347](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L341-L347)、
  [DrawHandler.java:843-851](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L843-L851)、
  [DrawHandler.java:282-290](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L282-L290)。

### 3.4 View 侧重试与释放

- `resume()` 在 handler 已 prepared 时通过 `mResumeRunnable` 重试：最多 4 次/延迟递增 100ms，
  等 `DanmakuView.super.isShown()` 或超过次数才调 `drawHandler.resume()`；handler 为 null
  时直接 `restart()`（stop+start）：
  [DanmakuView.java:370-397](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L370-L397)。
- `stopDraw()`：把 `this.handler` 置 null、`unlockCanvasAndPost()`、`handler.quit()`、
  join HandlerThread 并 quit；`release()` 还会清 `mDrawTimes`：
  [DanmakuView.java:151-182](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L151-L182)。

### 3.5 点击命中

`DanmakuTouchHelper` 用 `GestureDetector` 处理 `onDown/onSingleTapConfirmed/onLongPress`；
单点/长按调用 `performDanmakuClick`，内部 `touchHitDanmaku(x,y)` 遍历当前屏幕弹幕的
`getRectAtTime` 矩形做命中判断，找不到弹幕才 `performViewClick()`：
[DanmakuTouchHelper.java:25-110](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuTouchHelper.java#L25-L110)。

## 4. 关键数据结构

| 结构 / 字段 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `DrawHandler.Callback` | [DrawHandler.java:48](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L48) | 四个生命周期回调 |
| `DrawHandler.START..FORCE_RENDER` | [DrawHandler.java:60-74](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L60-L74) | Handler 消息编号 |
| `mTimeBase` / `pausedPosition` / `mReady` | [DrawHandler.java:89-95](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L89-L95) | 时钟基准与准备状态 |
| `IDrawTask` | [IDrawTask.java:25](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/IDrawTask.java#L25) | DrawHandler 与渲染任务的接口 |
| `IDanmakuViewController` | [IDanmakuViewController.java:8](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/IDanmakuViewController.java#L8) | DrawHandler 反向控制 View 的接口 |
| `DanmakuTouchHelper` | [DanmakuTouchHelper.java:18](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuTouchHelper.java#L18) | 点击/长按命中 |

## 5. 读源码时的坑

1. **`DanmakuView.start()` 不保证已经 `prepare(parser, context)`**：它只检查 `handler==null`
   然后调用私有 `prepare()` 创建 handler，随后发 `START`；没有调用 `setParser`
   时 `DrawHandler` 的 `mParser` 为 null，后续 `PREPARE` 会一直延迟重试。
   正确顺序必须像 Sample 那样先 `prepare(mParser, mContext)`，在 `prepared` 回调里再 `start()`。
   证据：[DanmakuView.java:410-427](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L410-L427)、
   [DrawHandler.java:174-180](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L174-L180)。
2. **`handleMessage` 的多个分支没有 `break`，是 C 风格 fall-through**：`SHOW_DANMAKUS` 落入
   `START`/`SEEK_POS`/`RESUME`，`START` 落入 `SEEK_POS` 再落入 `RESUME`；`HIDE_DANMAKUS`
   会落入 `PAUSE`，`PAUSE` 落入 `QUIT` 尾部。读循环时不要以为只有分支里的几行代码执行。
   证据：[DrawHandler.java:218-330](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L218-L330)。
3. **`PAUSE` 并不清空 `quitFlag` 之外的所有 UI 状态**：它会让 `quitFlag=true` 并记录
   `pausedPosition`，但屏幕上已显示的弹幕仍留在 `DrawTask` 的 `danmakus`/`screenDanmakus`
   窗口里；恢复时靠 `mRenderingState.reset()` 和重新计算 `mTimeBase` 重新排版。
   证据：[DrawHandler.java:300-330](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L300-L330)、
   [DrawHandler.java:252-274](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L252-L274)。
4. **`DanmakuView.enableDanmakuDrawingCache` 的生效时机**：它只写
   `mEnableDanmakuDrwaingCache`，这个值在 `DrawHandler.createDrawTask` 时被读取；
   若先 `prepare` 再切缓存，现有 `drawTask` 不会变。
   证据：[DanmakuView.java:444-452](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L444-L452)、
   [DrawHandler.java:616-623](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L616-L623)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| out | FLOW-02 | `DrawHandler` 的 `PREPARE/START/RESUME/UPDATE` 消息与 `mTimeBase` 状态 | H-HANDLER-MSG |
| out | FLOW-02/06 | `createDrawTask` 选择 `DrawTask` 或 `CacheManagingDrawTask` | H-HANDLER-TASK |
| in | FLOW-02/05 | `drawTask.draw(displayer)` 返回 `RenderingState` 给 `onDraw` | H-TASK-DRAW |
| out | FLOW-05 | 当前可见弹幕查询/点击命中入口 `getCurrentVisibleDanmakus` | [DrawHandler.java:865](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L865) |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `DanmakuView` | [DanmakuView.java:46](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L46) | 普通 View 实现 |
| `DanmakuSurfaceView` | [DanmakuSurfaceView.java:47](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuSurfaceView.java#L47) | SurfaceView 实现 |
| `DanmakuTextureView` | [DanmakuTextureView.java:53](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuTextureView.java#L53) | TextureView 实现 |
| `DrawHandler` | [DrawHandler.java:43](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L43) | 生命周期状态机 |
| `handleMessage` | [DrawHandler.java:196](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L196) | 所有生命周期消息入口 |
| `createDrawTask` | [DrawHandler.java:616](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L616) | 选择并准备渲染任务 |
| `getCurrentTime` | [DrawHandler.java:873](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L873) | 对外当前时间查询 |
| `touchHitDanmaku` | [DanmakuTouchHelper.java:101](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuTouchHelper.java#L101) | 触控命中遍历 |
