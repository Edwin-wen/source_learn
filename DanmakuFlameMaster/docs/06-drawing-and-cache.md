---
doc_id: FLOW-06
title: AndroidDisplayer 绘制与 CacheManagingDrawTask 离屏缓存
owner: drawing-cache
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/DanmakuFlameMaster
source_rev: e2846461a09e
---

# FLOW-06 · AndroidDisplayer 绘制与 CacheManagingDrawTask 离屏缓存

## 1. 一句话总览

DFM 的最终像素输出由 `AndroidDisplayer` 完成：它把当前 Canvas 存到 `canvas` 字段，按
`BaseCacheStuffer` 决定「用 DrawingCache 贴图」还是「实时用 TextPaint 画文字」；当
`enableDanmakuDrawingCache` 打开时，`DrawHandler.createDrawTask` 会创建
`CacheManagingDrawTask`，它额外维护一个后台 `HandlerThread` 和 `LruCache` 风格的
缓存池，提前测量/绘制弹幕到位图，减少主渲染线程的文字测量和绘制。本文不讲过滤与行
分配（FLOW-05），也不重复 BaseDanmaku 的位置公式（FLOW-03）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant DT as DrawTask.drawDanmakus
    participant DISP as AndroidDisplayer
    participant STUFF as BaseCacheStuffer(子类)
    participant CACHE as DrawingCacheHolder
    participant CM as CacheManagingDrawTask.CacheManager
    participant CH as CacheHandler(后台线程)

    DT->>DISP: drawItem.draw(disp) / disp.draw(danmaku)
    DISP->>DISP: canvas=disp.extraData；处理 special alpha/rotate
    DISP->>STUFF: drawCache(danmaku, canvas, left, top, alphaPaint, PAINT)
    alt 有 DrawingCacheHolder.bitmap
        STUFF->>CACHE: holder.draw(canvas,left,top,paint)
        DISP-->>DT: CACHE_RENDERING
    else 未命中
        DISP->>STUFF: drawDanmaku(danmaku, canvas, left, top, false, config)
        STUFF->>STUFF: definePaintParams/getPaint/drawText/drawStroke/drawBackground
        DISP-->>DT: TEXT_RENDERING
        DT->>CM: addDanmaku(drawItem) (若 cacheManager != null)
    end
    CH->>CM: DISPATCH_ACTIONS / BUILD_CACHES
    CH->>CH: preMeasure -> measure/prepare
    CH->>CH: prepareCaches -> buildCache(item)
    CH->>CACHE: DrawingCache.build -> DanmakuUtils.buildDanmakuDrawingCache
    CH->>STUFF: fromWorkerThread=true 绘制到位图
```

## 3. 分阶段详解

### 3.1 `AndroidDisplayer`：Canvas 与尺寸

- `AndroidDisplayer` 继承 `AbsDisplayer<Canvas,Typeface>`；`update(Canvas c)` 把 canvas
  及其宽高写入，若硬件加速则从 Canvas 的 maximum bitmap width/height 更新缓存上限：
  [AndroidDisplayer.java:376-397](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L376-L397)。
- `setSize(int width, int height)` 由 `DrawHandler.createDrawTask` 在创建 task 前调用：
  [AndroidDisplayer.java:574-580](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L574-L580)、
  [DrawHandler.java:616-627](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L616-L627)。
- `setExtraData(Canvas)`/`getExtraData()` 是 `DrawTask.drawDanmakus` 取 Canvas 的通道：
  [AndroidDisplayer.java:611-619](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L611-L619)、
  [DrawTask.java:350-353](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L350-L353)。

### 3.2 `AndroidDisplayer.draw` 的两条路径

- `draw(BaseDanmaku)`：
  - 特殊弹幕 alpha 全透明直接返回 `NOTHING_RENDERING`；有 rotationZ/Y 时
    `saveCanvas` + Camera/Matrix 旋转，结束后 restore；
  - 调用 `sStuffer.drawCache(danmaku, canvas, left, top, alphaPaint, PAINT)`；
  - 命中（holder bitmap 存在）返回 `CACHE_RENDERING`；否则设置 alpha 并
    `drawDanmaku(..., fromWorkerThread=false)`，返回 `TEXT_RENDERING`：
  [AndroidDisplayer.java:409-460](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L409-L460)。
- `measure(BaseDanmaku, boolean)`：取 TextPaint（若开启描边先 apply stroke），
  `calcPaintWH` 调 `sStuffer.measure`，再 `setDanmakuPaintWidthAndHeight`：
  [AndroidDisplayer.java:514-540](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L514-L540)。
- `prepare()` 与 `recycle()` 都直接转发给 `sStuffer.prepare`/`releaseResource`：
  [AndroidDisplayer.java:462-466](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L462-L466)、
  [AndroidDisplayer.java:507-511](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L507-L511)。
- `drawDanmaku` 只是 `sStuffer.drawDanmaku`；具体文字/描边/投影/下划线在
  `DisplayerConfig` 的 `getPaint/applyPaintConfig/definePaintParams` 中：
  [AndroidDisplayer.java:495-505](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L495-L505)、
  [AndroidDisplayer.java:169-236](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L169-L236)。

### 3.3 CacheStuffer 家族

- `BaseCacheStuffer` 定义 `measure`/`drawDanmaku`/`drawCache`/`clearCache`/`releaseResource`
  及 `Proxy.prepareDrawing/releaseResource`；`drawCache` 直接读 `danmaku.getDrawingCache()`
  的 `DrawingCacheHolder` 并调 `holder.draw(...)`：
  [BaseCacheStuffer.java:13-71](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/BaseCacheStuffer.java#L13-L71)。
- `SimpleTextCacheStuffer` 默认实现：`measure` 用 `paint.measureText` + 字体 metrics
  高度缓存 `sTextHeightCache`；`drawDanmaku` 处理 padding/border、`drawBackground`、
  `lines` 多行、描边/投影、正常文字；`drawText` 在 worker 线程且 SpecialDanmaku 时强制
  `paint.setAlpha(255)`（因为位图缓存按透明 alpha 保存）：
  [SimpleTextCacheStuffer.java:16-87](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/SimpleTextCacheStuffer.java#L16-L87)。
- `SpannedCacheStuffer` 继承 `SimpleTextCacheStuffer`，处理带 Span 的文本（drawable 等），
  `measure/drawText/clearCaches/releaseResource` 覆写；`ViewCacheStuffer` 用 Android
  `View` 经 `ViewHolder` 测量/绘制并缓存：
  [SpannedCacheStuffer.java:17-99](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/SpannedCacheStuffer.java#L17-L99)、
  [ViewCacheStuffer.java:14-104](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/ViewCacheStuffer.java#L14-L104)。

### 3.4 DrawingCache / DrawingCacheHolder

- `DrawingCache.build` 调 `DrawingCacheHolder.buildCache` 并记录 `mSize=rowBytes*height`；
  `get()` 在 bitmap==null 时返回 null；`destroy()` 回收 bitmap 并清 `mSize/referenceCount`；
  `increaseReference/decreaseReference/hasReferences` 管理是否仍在被弹幕引用：
  [DrawingCache.java:19-96](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DrawingCache.java#L19-L96)。
- `DrawingCacheHolder.buildCache`：尺寸可复用（`checkSizeEquals`）时不重建 bitmap，
  `eraseColor(TRANSPARENT)` 后复用 canvas；否则 `NativeBitmapFactory.createBitmap` 新建
  ARGB_4444/ARGB_8888；`splitWith` 在宽度/高度超过最大 bitmap 尺寸时把大图切成
  `Bitmap[][]`；`draw` 按 `bitmapArray` 或单张 bitmap 画到 canvas：
  [DrawingCacheHolder.java:35-181](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DrawingCacheHolder.java#L35-L181)。
- `DanmakuUtils.buildDanmakuDrawingCache` 调 `holder.canvas` 用
  `AbsDisplayer.drawDanmaku(..., fromWorkerThread=true)` 预热，硬件加速时 `splitWith`；
  `DanmakuUtils.isOverSize` 用 displayer 最大缓存宽/高判断是否超大：
  [DanmakuUtils.java:87-106](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/DanmakuUtils.java#L87-L106)、
  [DanmakuUtils.java:156-158](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/util/DanmakuUtils.java#L156-L158)。

### 3.5 CacheManagingDrawTask：后台缓存线程

- 构造：`mCacheManager` 创建 `CacheManager(maxSize, MAX_CACHE_SCREEN_SIZE=3)`，`maxSize` 为
  `max(4MB, Runtime.maxMemory()*cachingPolicy.maxCachePoolSizeFactorPercentage)`；并把
  cacheManager 交给 renderer：
  [CacheManagingDrawTask.java:55-63](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L55-L63)。
- `CacheManager` 实现 `ICacheManager`，内部 `mCaches`（大小比较器按 `sizeOf`/`getActualTime`）
  与 `mCachePool`（`Pools` 对象池），`begin()` 启动 `CacheHandler` 线程、发送 PREPARE，
  `end()` 退出，`resume()` 恢复，`sizeOf` 按 bitmap rowBytes*height，`push` 检查最大容量并
  驱逐，`entryRemoved` 负责释放 cache：
  [CacheManagingDrawTask.java:190-393](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L190-L393)。
- `CacheHandler.handleMessage` 处理 `PREPARE/DISPATCH_ACTIONS/BUILD_CACHES/ADD_DANMAKU/
  REBUILD_CACHE/CLEAR_TIMEOUT_CACHES/SEEK/QUIT/CLEAR_ALL_CACHES/...`；`dispatchAction()`
  根据时间与缓存池水位决定何时 `BUILD_CACHES` / `CLEAR_TIMEOUT_CACHES`：
  [CacheManagingDrawTask.java:484-673](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L484-L673)。
- `preMeasure()` 对当前时间前后 ±MAX_DANMAKU_DURATION*2 的弹幕先 `filter`→`measure`→`prepare`；
  `prepareCaches(repositioned)` 在 `[curr, curr+MAX*3]` 范围逐条 `buildCache`，暂停/取消时
  提前退出，用 `mDrawingNotify.wait(sleepTime)` 与主渲染协作限速，达到 `COMMON_DURATION*3`
  耗时或取消标志则 break：
  [CacheManagingDrawTask.java:686-838](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L686-L838)。
- `buildCache(item, forceInsert)` 先找可复用的严格/宽松 cache（`findReusableCache`），
  否则算 `DanmakuUtils.getCacheSize`，超过 `maxSize/2` 直接失败，再 `mCachePool.acquire` +
  `buildDanmakuDrawingCache` + `push`；OOM/异常时 `releaseDanmakuCache` 并返回失败：
  [CacheManagingDrawTask.java:868-936](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L868-L936)。

### 3.6 NativeBitmapFactory

`NativeBitmapFactory.loadLibs()` 只在 `DeviceUtils.isRealARMArch()/isRealX86Arch()` 且
`11 <= SDK < 23` 时尝试 `System.loadLibrary("ndkbitmap")`，初始化失败/测试失败会回退；
`createBitmap` 在 `nativeLibLoaded` 且反射拿到 `nativeInt` 时走 native，否则
`Bitmap.createBitmap`；`releaseLibs` 释放 native 库：
[NativeBitmapFactory.java:14-81](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/tv/cjump/jni/NativeBitmapFactory.java#L14-L81)、
[NativeBitmapFactory.java:148-178](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/tv/cjump/jni/NativeBitmapFactory.java#L148-L178)。

## 4. 关键数据结构

| 结构/字段 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `AndroidDisplayer.canvas` | [AndroidDisplayer.java:354](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L354) | 当前绘制目标 |
| `DisplayerConfig` | [AndroidDisplayer.java:39](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L39) | 共享画笔与绘制样式 |
| `BaseCacheStuffer.Proxy` | [BaseCacheStuffer.java:15](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/BaseCacheStuffer.java#L15) | 外部资源准备/释放回调 |
| `DrawingCache` | [DrawingCache.java:7](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DrawingCache.java#L7) | 单个弹幕的离屏 bitmap 包装 |
| `DrawingCacheHolder` | [DrawingCacheHolder.java:13](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DrawingCacheHolder.java#L13) | Bitmap/Canvas/大图切片 |
| `CachingPolicy` | [CachingPolicy.java:14](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/CachingPolicy.java#L14) | 缓存格式、容量比例与回收阈值 |
| `CacheHandler` | [CacheManagingDrawTask.java:484](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L484) | 缓存后台线程消息处理 |

## 5. 读源码时的坑

1. **开启绘制缓存不是「即时切换」**：`DrawHandler.createDrawTask` 在创建时一次性根据
   `isDanmakuDrawingCacheEnabled()` 选类；`DanmakuView.enableDanmakuDrawingCache` 只改字段。
   这与 `DrawTask` 在普通模式下也会调用 `AndroidDisplayer.draw` 的 `CACHE_RENDERING`/
   `TEXT_RENDERING` 统计不同：只有 `CacheManagingDrawTask` 会实际在后台线程建 cache。
   证据：[DrawHandler.java:616-623](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawHandler.java#L616-L623)、
   [DanmakuView.java:444-452](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/ui/widget/DanmakuView.java#L444-L452)。
2. **`NativeBitmapFactory` 在 Android 7（API>=23）直接不加载 native 库**：
   `loadLibs` 只对 `SDK>=11 && SDK<23` 调 `System.loadLibrary("ndkbitmap")`；旧设备上的
   native bitmap 优化在现代 Android 上已自动回退到普通 `Bitmap.createBitmap`。
   证据：[NativeBitmapFactory.java:25-60](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/tv/cjump/jni/NativeBitmapFactory.java#L25-L60)、
   [NativeBitmapFactory.java:148-157](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/tv/cjump/jni/NativeBitmapFactory.java#L148-L157)。
3. **`SimpleTextCacheStuffer` 用静态 `sTextHeightCache`**：按 textSize 缓存字体高度，
   所有实例共享；字体 change 后新实例不会自动清空（除非调用 `clearCaches()`）。
   证据：[SimpleTextCacheStuffer.java:16-30](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/SimpleTextCacheStuffer.java#L16-L30)、
   [SimpleTextCacheStuffer.java:77-79](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/SimpleTextCacheStuffer.java#L77-L79)。
4. **`prepareCaches` 的暂停协作不是强一致**：它用 `mDrawingNotify.wait(sleepTime)` 只在
   `!repositioned && !mIsPlayerPause` 时等待，前后有 `mPause || mCancelFlag` 检查，但
   `mTimer` 与缓存计时 `mCacheTimer` 可能相分离；seek/rebuild 通过 `mSeekedFlag`、
   `CLEAR_OUTSIDE_CACHES` 等消息处理，读代码时不要把两个 timer 当一个。
   证据：[CacheManagingDrawTask.java:64-69](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L64-L69)、
   [CacheManagingDrawTask.java:722-820](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L722-L820)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| in | FLOW-01/02 | `DrawTask.draw` 每帧调用 `AndroidDisplayer.draw` | H-DISPLAYER-DRAW |
| in | FLOW-05 | Consumer 在 `TEXT_RENDERING` 时把弹幕加入 cacheManager | H-TASK-DRAW |
| out | FLOW-02 | `CacheManagingDrawTask.draw` 通知 `mDrawingNotify` 并返回 RenderingState | H-CACHE-MANAGER |
| out | FLOW-04 | 解析出的 text/特殊弹幕字段最终在此绘制 | H-MODEL-FACTORY |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `AndroidDisplayer.draw` | [AndroidDisplayer.java:409](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L409) | 单条弹幕绘制入口 |
| `AndroidDisplayer.measure` | [AndroidDisplayer.java:514](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/AndroidDisplayer.java#L514) | 测量入口 |
| `BaseCacheStuffer.drawCache` | [BaseCacheStuffer.java:50](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/BaseCacheStuffer.java#L50) | 缓存命中时贴图 |
| `SimpleTextCacheStuffer.drawDanmaku` | [SimpleTextCacheStuffer.java:86](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/SimpleTextCacheStuffer.java#L86) | 默认文字绘制 |
| `DrawingCache.build` | [DrawingCache.java:24](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DrawingCache.java#L24) | 建立 bitmap 缓存 |
| `CacheManagingDrawTask` | [CacheManagingDrawTask.java:42](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L42) | 带缓存管理的 DrawTask |
| `CacheHandler.handleMessage` | [CacheManagingDrawTask.java:527](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L527) | 缓存线程消息循环 |
| `buildCache` | [CacheManagingDrawTask.java:868](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/CacheManagingDrawTask.java#L868) | 单条弹幕缓存构建 |
| `NativeBitmapFactory.loadLibs` | [NativeBitmapFactory.java:25](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/tv/cjump/jni/NativeBitmapFactory.java#L25) | NDK bitmap 库加载 |
