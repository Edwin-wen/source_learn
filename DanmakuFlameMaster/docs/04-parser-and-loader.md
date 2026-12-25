---
doc_id: FLOW-04
title: 解析器、数据源与 Loader（从输入源到 Danmakus）
owner: parse-loader
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/DanmakuFlameMaster
source_rev: e2846461a09e
---

# FLOW-04 · 解析器、数据源与 Loader

## 1. 一句话总览

DFM 把「输入」拆成三个小抽象：`ILoader` 根据 URI/InputStream 创建 `IDataSource`，
`BaseDanmakuParser` 消费 DataSource 并产出 `IDanmakus`，具体 Parser 必须由使用方实现
（库里只有抽象类；Sample 提供 `BiliDanmukuParser`）。`DrawTask.loadDanmakus` 把
`parser.setConfig(context).setDisplayer(disp).setTimer(timer).setListener(...).getDanmakus()`
串成唯一入口。本文不讲弹幕模型字段（FLOW-03）和后续过滤排版（FLOW-05）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant App as 调用方/Sample
    participant L as DanmakuLoaderFactory/ILoader
    participant S as IDataSource
    participant P as BaseDanmakuParser
    participant F as DanmakuFactory
    participant T as DrawTask

    App->>L: create(tag="bili"/"acfun")
    L->>S: load(path/InputStream) -> AndroidFileSource/JSONSource
    App->>P: new BiliDanmukuParser()
    App->>P: load(loader.getDataSource())
    App->>P: setConfig/setDisplayer/setTimer
    T->>P: getDanmakus()
    P->>P: parse()
    P->>F: createDanmaku(type, mContext)
    F-->>P: R2L/FT/FB/L2R/Special
    P->>S: data() 读取流/JSON
    P-->>T: IDanmakus
    T->>S: releaseDataSource() -> IDataSource.release()
```

## 3. 分阶段详解

### 3.1 三段式接口

- `ILoader` 规定 `load(String uri)`/`load(InputStream)`/`getDataSource()`：
  [ILoader.java:23-33](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/loader/ILoader.java#L23-L33)。
- `IDataSource<T>` 只有 `data()`/`release()`：
  [IDataSource.java:19-27](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/IDataSource.java#L19-L27)。
- `BaseDanmakuParser` 持有 `mDataSource`、`mTimer`、`mDisp`、`mContext`、`mListener`；
  `setDisplayer` 把 `disp.getWidth()/getHeight()/density/scaledDensity` 写入 parser 并调用
  `mContext.mDanmakuFactory.updateViewportState(..., getViewportSizeFactor())`、
  `updateMaxDanmakuDuration()`：
  [BaseDanmakuParser.java:28-57](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L28-L57)。
  `getViewportSizeFactor()` 固定为 `1 / (mDispDensity - 0.6f)`：
  [BaseDanmakuParser.java:72-74](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L72-L74)。

### 3.2 `getDanmakus()` 的懒加载与释放

`BaseDanmakuParser.getDanmakus()` 只在 `mDanmakus==null` 时执行：

1. `mContext.mDanmakuFactory.resetDurationsData()`；
2. `mDanmakus = parse()`（抽象方法，由子类实现）；
3. `releaseDataSource()`；
4. `mContext.mDanmakuFactory.updateMaxDanmakuDuration()`；
5. 返回缓存结果。之后再次调用直接返回同一个 `mDanmakus`，不会重新解析：
   [BaseDanmakuParser.java:90-109](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L90-L109)。

`releaseDataSource()` 调 `mDataSource.release()` 并置 null；`release()` 只释放数据源，
不清理 `mDanmakus`。`setConfig` 只是赋值：
[BaseDanmakuParser.java:100-115](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L100-L115)。

### 3.3 两个内置 Loader 与 DataSource

- `BiliDanmakuLoader` 单例；`load(uri)` 直接 `new AndroidFileSource(uri)`，失败包装为
  `IllegalDataException`；`load(InputStream)` 直接包成 `AndroidFileSource`；返回
  `AndroidFileSource`：
  [BiliDanmakuLoader.java:25-58](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/loader/android/BiliDanmakuLoader.java#L25-L58)。
- `AcFunDanmakuLoader` 双检锁单例；`load(uri)` 用 `new JSONSource(Uri.parse(uri))`，
  `load(InputStream)` 用 `new JSONSource(in)`；返回 `JSONSource`：
  [AcFunDanmakuLoader.java:14-50](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/loader/android/AcFunDanmakuLoader.java#L14-L50)。
- `DanmakuLoaderFactory.create(tag)` 仅识别 `"bili"` 和 `"acfun"`（忽略大小写），其他返回
  null：
  [DanmakuLoaderFactory.java:21-34](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/loader/android/DanmakuLoaderFactory.java#L21-L34)。
- `AndroidFileSource` 支持 String/File/Uri/InputStream；对 http/https 的 Uri 走
  `fillStreamFromHttpFile(uri)`，其中构造 URL 使用的是 `uri.getPath()` 而不是完整 URI
  （见坑 1）；`release()` 关闭输入流：
  [AndroidFileSource.java:28-90](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/android/AndroidFileSource.java#L28-L90)。
- `JSONSource` 支持 String/InputStream/URL/File/Uri，内部最终 `new JSONArray(json)`，
  `data()` 返回 `JSONArray`，`release()` 关闭输入流并清空数组：
  [JSONSource.java:23-74](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/android/JSONSource.java#L23-L74)。

### 3.4 Sample 的 `BiliDanmukuParser`

`Sample/src/main/java/com/sample/BiliDanmukuParser.java` 是仓库内唯一完整的 Parser 示例：

1. `parse()` 从 `AndroidFileSource.data()` 拿输入流，创建 SAX `XMLReader` 并设置
   `XmlContentHandler`，解析 XML：
   [BiliDanmukuParser.java:47-75](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/BiliDanmukuParser.java#L47-L75)。
2. `startDocument` 创建 `new Danmakus(ST_BY_TIME, false, mContext.getBaseComparator())`：
   [BiliDanmukuParser.java:95-100](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/BiliDanmukuParser.java#L95-L100)。
3. `startElement` 只处理 `<d p="...">`：按逗号拆 `p`，`values[0]` 秒→毫秒时间、
   `values[1]` 类型、`values[2]` 字号（乘 `mDispDensity-0.6f`）、`values[3]` 颜色；
   `mContext.mDanmakuFactory.createDanmaku(type, mContext)` 创建实例并设置 time/textSize/
   textColor/textShadowColor：
   [BiliDanmukuParser.java:105-138](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/BiliDanmukuParser.java#L105-L138)。
4. `characters` 用 `DanmakuUtils.fillText` 填充文本；`type==7` 且文本是 `[...]` JSON 数组时，
   按索引映射：`[0]/[1]` 起点 x/y、`[2]` alpha 起止（`a-b`）、`[3]` alpha/平移时长、
   `[4]` 真正文本、`[5]/[6]` rotateZ/Y、`[7]/[8]` 终点、`[9]` translationDuration、
   `[10]` delay、`[11]` 是否无描边、`[13]` easing、`[14]` 折线 `"M/L"` 路径；
   百分比坐标按 `BILI_PLAYER_WIDTH/HEIGHT` 乘，最后调用 factory 的
   `fillTranslationData/fillAlphaData/fillLinePathData`：
   [BiliDanmukuParser.java:158-263](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/BiliDanmukuParser.java#L158-L263)。
5. `endElement` 在 `</d>` 时给 item 设置 timer/flags，并 `result.addItem(item)`；
   Sample 的 `MainActivity` 使用顺序是 `new BiliDanmukuParser()` → `load(loader.getDataSource())`
   → `prepare(parser, context)` → 在 `prepared` 回调 `start()`：
   [BiliDanmukuParser.java:140-156](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/BiliDanmukuParser.java#L140-L156)、
   [MainActivity.java:180-180](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/MainActivity.java#L180)、
   [MainActivity.java:229-275](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/MainActivity.java#L229-L275)。

### 3.5 与 DrawTask 的接线

`DrawTask.loadDanmakus(parser)` 把 `mContext`/`mDisp`/`mTimer` 注入 parser，注册
`Listener.onDanmakuAdd` 转发到 `TaskListener.onDanmakuAdd`，调用 `getDanmakus()` 后
`mContext.mGlobalFlagValues.resetAll()`，并把 `mLastDanmaku` 设为集合最后一项：
[DrawTask.java:325-338](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L325-L338)。

## 4. 关键数据结构

| 结构/接口 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `ILoader` | [ILoader.java:23](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/loader/ILoader.java#L23) | 输入加载器接口 |
| `IDataSource<T>` | [IDataSource.java:19](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/IDataSource.java#L19) | 数据源接口 |
| `BaseDanmakuParser` | [BaseDanmakuParser.java:28](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L28) | Parser 抽象基类 |
| `BiliDanmakuLoader` | [BiliDanmakuLoader.java:25](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/loader/android/BiliDanmakuLoader.java#L25) | B 站 XML 数据源加载 |
| `AcFunDanmakuLoader` | [AcFunDanmakuLoader.java:14](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/loader/android/AcFunDanmakuLoader.java#L14) | AcFun JSON 数据源加载 |
| `AndroidFileSource` | [AndroidFileSource.java:28](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/android/AndroidFileSource.java#L28) | 文件/URI/流输入 |
| `JSONSource` | [JSONSource.java:23](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/android/JSONSource.java#L23) | JSONArray 输入 |
| `BiliDanmukuParser` | [BiliDanmukuParser.java:47](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/BiliDanmukuParser.java#L47) | Sample 的 SAX 解析器 |

## 5. 读源码时的坑

1. **`AndroidFileSource`/`JSONSource` 的 HTTP URI 构造方式可疑**：两者都用
   `new URL(uri.getPath())`（丢掉了 scheme/host），对 `http://host/path` 解析会失败；
   如果要提供网络数据源，建议自己传入已打开的 InputStream 或修正 URL 构造。
   证据：[AndroidFileSource.java:56-78](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/android/AndroidFileSource.java#L56-L78)、
   [JSONSource.java:50-57](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/android/JSONSource.java#L50-L57)。
2. **库本身没有 concrete Parser**：`BaseDanmakuParser.parse()` 是 abstract，
   没有；`Sample` 的 `BiliDanmukuParser` 是使用示例，发布库的使用者必须自己实现
   `parse()`。搜遍 `DanmakuFlameMaster/src/main/java` 只有抽象类，没有 `extends
   BaseDanmakuParser` 的实现。
   证据：[BaseDanmakuParser.java:106](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L106)、
   [BiliDanmukuParser.java:47](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/BiliDanmukuParser.java#L47)。
3. **`BiliDanmukuParser` 的 `<d p>` 类型 8（脚本弹幕）没有专门分支**：`startElement`
   只按 `createDanmaku(type)` 创建，Factory 的 switch 只处理 1/4/5/6/7；type=8 会返回
   null（后续 `item.setTime` 前有 null 检查吗？`if (item != null)` 保护了但是这条弹幕被丢弃）。
   证据：[BiliDanmukuParser.java:121-135](../../../DanmakuFlameMaster/Sample/src/main/java/com/sample/BiliDanmukuParser.java#L121-L135)、
   [DanmakuFactory.java:160-186](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/model/android/DanmakuFactory.java#L160-L186)。
4. **`getDanmakus()` 会释放 DataSource**：第一次调用后 `mDataSource=null`，再次调用虽然
   `mDanmakus!=null` 直接返回，但如果你在 `parse()` 外想复用同一条流/URI 会失败；
   `release()` 也只释放数据源、不清 `mDanmakus`。
   证据：[BaseDanmakuParser.java:90-109](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L90-L109)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| in | FLOW-03 | 模型/F流程需要的 `BaseDanmaku`、`DanmakuFactory` | H-MODEL-FACTORY |
| out | FLOW-05 | `IDanmakus` 交给 `DrawTask.danmakuList` | H-PARSER-DANMAKUS |
| out | FLOW-02 | `DrawTask.loadDanmakus` 把 parser 结果注入渲染任务 | H-TASK-DRAW |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `BaseDanmakuParser.setDisplayer` | [BaseDanmakuParser.java:48](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L48) | 同步视口参数到 factory |
| `BaseDanmakuParser.getDanmakus` | [BaseDanmakuParser.java:90](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L90) | 懒加载解析入口 |
| `BaseDanmakuParser.parse` | [BaseDanmakuParser.java:106](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/parser/BaseDanmakuParser.java#L106) | 子类必须实现 |
| `DanmakuLoaderFactory.create` | [DanmakuLoaderFactory.java:26](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/danmaku/loader/android/DanmakuLoaderFactory.java#L26) | 按 tag 选 Loader |
| `DrawTask.loadDanmakus` | [DrawTask.java:325](../../../DanmakuFlameMaster/DanmakuFlameMaster/src/main/java/master/flame/danmaku/controller/DrawTask.java#L325) | Parser 接入渲染任务 |
