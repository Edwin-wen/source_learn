---
doc_id: FLOW-09
title: 文本排版与文字渲染
owner: flow-text
status: done
confidence: high
source_root: /home/edwin/SourceCode/flutter
source_rev: b83ab5fcd42
scope_in:
  - "框架侧：Text / RichText / DefaultTextStyle / _RichText 如何把样式合并成 InlineSpan，再交给 RenderParagraph"
  - "布局侧：RenderParagraph.performLayout → _layoutTextWithConstraints → TextPainter.layout，尺寸如何由 Paragraph 反推回 BoxConstraints"
  - "绘制侧：TextPainter.paint 的 _rebuildParagraphForPaint 重建逻辑、RenderParagraph.paint 的裁剪与 overflow 处理"
  - "dart:ui 边界：ParagraphBuilder / Paragraph / TextStyle / ParagraphStyle / StrutStyle / TextHeightBehavior / FontWeight 的 @Native 符号与 C++ 落点"
  - "引擎 txt 层：ParagraphBuilder::CreateSkiaBuilder、ParagraphBuilderSkia 的 PushStyle/AddText/AddPlaceholder/Build、ParagraphSkia 的 Layout/Paint/GetLineMetrics"
  - "字体加载与回退：FontCollection 的四级 FontMgr 顺序、TypefaceFontAssetProvider.RegisterTypeface、loadFontFromList、Android 的 SkFontMgr_New_Android 与 prefetch"
  - "绘制后端的交接：DisplayListParagraphPainter 的 drawTextBlob 回调、DlTextSkia / DlTextImpeller 分叉、Impeller typographer（TextFrame/GlyphAtlas）与 DrawTextFrame"
  - "特殊能力落到哪一层：TextOverflow.ellipsis、strutStyle、TextHeightBehavior、emoji 彩色字形、双向文本（bidi）的实际执行位置"
scope_out:
  - "Skia 内部（skparagraph / SkShaper / HarfBuzz / ICU）的 shaping、断行、字体匹配算法 —— 本树无 Skia 源码，一律进 unverifiable"
  - "Impeller 各后端（Vulkan/Metal/GLES）的 glyph atlas 纹理上传与采样细节 —— 属 FLOW-06 与渲染后端范畴"
  - "Widget/Element 树的 build 与复用、RenderObject 的 layout/paint 调度框架 → FLOW-08 / FLOW-06"
  - "文本选择、光标、输入法（RenderEditable / TextInputConnection）—— 只在对比处提及，不展开"
  - "web_ui / CanvasKit 下的文本排版替换实现（FontFallbackManager 只存在于 web_ui）→ FLOW-10"
  - "语义树中的文本标签生成（SemanticsNode.label 的拼装）—— 只在锚点表里给出入口"
entry_anchor: "RenderParagraph @ packages/flutter/lib/src/rendering/paragraph.dart:329"
exit_anchor:  "ParagraphBuilderSkia::Build @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82"
handoff:
  - peer: FLOW-04
    direction: in
    anchor_id: "H-ENGINE-TO-TEXT"
    from: "Dart ParagraphBuilder.build 经 @Native 'ParagraphBuilder::build' 命中 C++ ParagraphBuilder::build，style/placeholder 已落 txt 层"
    to:   "ParagraphBuilderSkia::Build @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82"
  - peer: FLOW-06
    direction: in
    anchor_id: "H-RENDER-TO-TEXT"
    from: "flushLayout/flushPaint 把脏 RenderParagraph 推到 performLayout / paint，绘制指令期望落到 PictureLayer 的 DisplayList"
    to:   "RenderParagraph @ packages/flutter/lib/src/rendering/paragraph.dart:329"
unverifiable:
  - "shaping 本体：本树 engine/src/flutter/skia 只有 BUILD.gn / flutter_defines.gni 与 modules/ 下 6 个 BUILD.gn（共 7 个文件），Skia 由 DEPS 拉取（skia_revision=4d643caa4c109538b41e5ff54c5af25d0aef0164，未落盘）。skt::ParagraphBuilder::Build 与 skt::Paragraph::layout 内部的 SkShaper/HarfBuzz 调用无法阅读"
  - "字形序列的产生位置：只能确认「进入 Skia 前最后一帧」是 txt::ParagraphStyle/TextStyle，无法确认 HarfBuzz 的 cluster/kerning/ligature 决策"
  - "字体回退的实际匹配结果：FontCollection::GetFontManagerOrder 给了四级 FontMgr 顺序，但 Skia FontCollection 内部按字符逐个回退的算法不可见"
  - "emoji 的 COLR/CBDT/sbix 处理：本树 txt 与 lib/ui 下 grep 不到 COLR/CBDT/sbix，只有 impeller/typographer/text_frame.h 的注释与 TextFrame::HasColor()；彩色字形由 Skia 在 raster 阶段决定，无法验证"
  - "bidi 的实际重排：能读到 SkUnicodes::ICU::Make() 被传给 skt::ParagraphBuilder::make，但 bidi 段落切分与重排序在 Skia/ICU 内部，不可见"
  - "Android 系统字体注册细节：本树 grep 不到 FontRegistry（shell/platform/android/ 下无此类），只能看到 SkFontMgr_New_Android 与 FlutterJNI.nativePrefetchDefaultFontManager 两个点，系统字体 XML 解析（fonts.xml）在 Skia 内"
  - "Impeller glyph atlas 的纹理内容与上传：GlyphAtlas/TextFrame 的数据结构可读，但 atlas 位图由 Skia raster 产出，无产物可验"
  - "性能数字：只给算法层面的结论（layout 比 shaping 便宜、_resizeToFit 可跳过重排），未做 benchmark"
open_questions:
  - "TextPainter.layout 在 maxWidth 无限且 minWidth 有限时会 layout 两次（text_painter.dart:1319 与 1326），注释称 line breaking 相对 shaping 便宜；但第二次 layout 是否真的只做断行而不重跑 shaping，取决于 Skia 是否缓存 shaped runs，本树无法确认"
  - "_layoutTemplate（text_painter.dart:1150）用于 preferredLineHeight，用 ' ' 建一个只 layout 到 infinity 的 Paragraph；它在 text 的 style 变化时被 dispose（text_painter.dart:837），但 font fallback 变化（systemFontsDidChange）不走这条路径而是 markNeedsLayout，_layoutTemplate 是否因此陈旧未见断言"
  - "RichText 的 createRenderObject（basic.dart:6719）传 text 给 RenderParagraph，而 RenderParagraph.text 的 setter 用 InlineSpan.compareTo 分级（paragraph.dart:423）。当只有 fontFamilyFallback 变化时 compareTo 返回哪一级未在本篇逐 case 核对"
  - "ParagraphBuilderSkia::Build 之后 m_paragraph_builder_.reset()（paragraph_builder.cc:551），但 Dart 侧的 _NativeParagraphBuilder 仍持有 wrapper；重复调用 build 的行为只有 ClearDartWrapper 兜底，语义未文档化"
  - "DisplayListParagraphPainter::drawTextBlob 在 Impeller 路径下会先用 ShouldRenderAsPath 判断，再退化到 GetPath；判定条件与「emoji 走 path 为空」的注释（paragraph_skia.cc:78）之间是否存在反例（如 COLR 字体同时可描边）未验证"
  - "Impeller 的 TextFrame 由 MakeTextFrameFromTextBlobSkia 从 SkTextBlob 反推（text_frame_skia.cc:45），即 Impeller 文本仍以 Skia 的 shaping 结果为输入；若将来 Skia 侧接口变更，这条反推链路缺少测试覆盖的证据未核实"
---

## 1. 一句话总览

`Text` 经 `RichText` 生成 `RenderParagraph`，后者持有一个 `TextPainter`；`TextPainter.layout` 用 `ui.ParagraphBuilder` 把 `InlineSpan` 树压平成「样式栈 + 文本 + 占位符」序列，跨过 `@Native` 边界后在 `txt` 层转成 Skia 的 `skt::ParagraphStyle/TextStyle`，**真正的 shaping、断行、字形选择全部发生在 Skia 的 skparagraph 内**（本树不可见）；Flutter 只负责**样式编解码、字体集合装配、以及把 Skia 交回的 `SkTextBlob` 包装成 display list 的 text op**，最终由 Impeller 的 typographer 或 Skia 光栅化成像素。

---

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant W as Text widget<br/>widgets/text.dart:497
    participant RT as _RichText / RichText<br/>text.dart:980 / basic.dart:6561
    participant RP as RenderParagraph<br/>rendering/paragraph.dart:329
    participant TP as TextPainter<br/>painting/text_painter.dart:620
    participant DU as dart:ui ParagraphBuilder<br/>lib/ui/text.dart:3511
    participant CPP as flutter::ParagraphBuilder<br/>lib/ui/text/paragraph_builder.cc:158
    participant TXT as txt::ParagraphBuilderSkia<br/>txt/src/skia/paragraph_builder_skia.cc:35
    participant SK as Skia skparagraph<br/>(不在本树)
    participant DL as DisplayList / Impeller

    W->>RT: build(context) 合并 DefaultTextStyle → TextSpan
    RT->>RP: createRenderObject → RenderParagraph(text, strutStyle, ...)
    Note over RP: performLayout (paragraph.dart:972)
    RP->>RP: layoutInlineChildren → _placeholderDimensions
    RP->>TP: _layoutTextWithConstraints (paragraph.dart:916)
    TP->>DU: _createParagraph → ParagraphBuilder(ParagraphStyle)
    DU->>CPP: @Native 'ParagraphBuilder::Create'
    CPP->>TXT: CreateSkiaBuilder(style, font_collection, impeller)
    TXT->>SK: skt::ParagraphBuilder::make(...)
    TP->>DU: TextSpan.build → pushStyle / addText / addPlaceholder / pop
    TP->>DU: build() → @Native 'ParagraphBuilder::build'
    DU->>CPP: ParagraphBuilder::build (paragraph_builder.cc:549)
    CPP->>TXT: ParagraphBuilderSkia::Build (paragraph_builder_skia.cc:82)
    TXT->>SK: builder_->Build()
    SK-->>TXT: std::unique_ptr<skt::Paragraph>
    TXT-->>CPP: ParagraphSkia
    TP->>DU: Paragraph.layout(constraints.width)
    DU->>SK: Paragraph::layout → ParagraphSkia::Layout → paragraph_->layout(width)
    Note over SK: shaping / 断行 / 字形选择（不可见）
    TP->>TP: _TextLayout 读 width/height/lineMetrics
    TP-->>RP: size → constraints.constrain
    Note over RP: 绘制阶段 paint (paragraph.dart:1046)
    RP->>TP: _textPainter.paint (text_painter.dart:1369)
    TP->>DU: Canvas.drawParagraph
    DU->>SK: Paragraph::paint → ParagraphSkia::Paint
    SK-->>TXT: 回调 drawTextBlob(SkTextBlob)
    TXT->>DL: builder_->DrawText(DlTextSkia / DlTextImpeller)
    DL->>DL: Impeller: DrawTextFrame → GlyphAtlas
```

---

## 3. 分阶段正文

### 3.1 阶段一：`Text` → `RichText`，样式合并与 Span 树

**做什么**：`Text` 是一个 `StatelessWidget`，它的 `build` 做三件事——(1) 取 `DefaultTextStyle.of(context)` 得到环境样式；(2) 若自身 `style` 为 null 或 `inherit` 为真，则 `defaultTextStyle.style.merge(style)`；(3) 把 `data` / `textSpan.children` 装进一个 `TextSpan`，连同 `strutStyle`、`textScaler`、`maxLines`、`textHeightBehavior` 一起交给 `RichText`。真正的 `RenderParagraph` 由 `RichText.createRenderObject` 创建，`RichText` 本身是 `MultiChildRenderObjectWidget`，不参与样式合并。

**关键锚点**：
- [`Text @ packages/flutter/lib/src/widgets/text.dart:497`](../../../flutter/packages/flutter/lib/src/widgets/text.dart#L497)
- [`Text.build @ packages/flutter/lib/src/widgets/text.dart:725`](../../../flutter/packages/flutter/lib/src/widgets/text.dart#L725) —— `DefaultTextStyle.of` 与 `merge` 都在这里
- [`DefaultTextStyle @ packages/flutter/lib/src/widgets/text.dart:55`](../../../flutter/packages/flutter/lib/src/widgets/text.dart#L55)
- [`_RichText.build @ packages/flutter/lib/src/widgets/text.dart:980`](../../../flutter/packages/flutter/lib/src/widgets/text.dart#L980) —— 只是把参数原样转给 `RichText`
- [`RichText @ packages/flutter/lib/src/widgets/basic.dart:6561`](../../../flutter/packages/flutter/lib/src/widgets/basic.dart#L6561)
- [`createRenderObject @ packages/flutter/lib/src/widgets/basic.dart:6719`](../../../flutter/packages/flutter/lib/src/widgets/basic.dart#L6719) —— 在此一次性把 text/align/strutStyle/textHeightBehavior/hyphens 传给 `RenderParagraph`

**为什么这么设计**：样式合并放在 Widget 层而非 Render 层，是因为 `RenderParagraph` 的 `text` setter 用 `InlineSpan.compareTo` 做 `identical/metadata/paint/layout` 四级比较来决定「要不要重排 / 只重绘」。合并越早完成，`compareTo` 的粒度越准确，重建成本越低。`Text` 与 `RichText` 的分工也是刻意的：`Text` 面向「一段文字 + 环境样式」，`RichText` 面向「一棵 Span 树」，前者永远退化成后者。

**常见误解**：认为 `Text` 直接对应 `RenderParagraph`。实际上 `Text` 有两级：`Text` →（可能包一层 `_SelectableTextContainer` 或 `MouseRegion`）→ `RichText` → `RenderParagraph`。另外 `DefaultTextStyle` 是 `InheritedTheme`，它的 `merge` 不是简单覆盖，`inherit: false` 会切断继承链。

### 3.2 阶段二：`RenderParagraph.performLayout` —— 先量占位符，再量文字

**做什么**：`performLayout` 的顺序是固定的：(1) 通知上一轮的可选片段（`_SelectableFragment`）布局已变；(2) `layoutInlineChildren(constraints.maxWidth, ...)` 得到每个 `WidgetSpan` 的尺寸，存进 `_placeholderDimensions`；(3) `_layoutTextWithConstraints(constraints)`，它把 `_placeholderDimensions` 灌进 `TextPainter` 再 `layout(minWidth, maxWidth)`；(4) `positionInlineChildren(_textPainter.inlinePlaceholderBoxes!)` 用文字排版反推出的占位符矩形来定位子 widget；(5) `Size textSize = _textPainter.size`，再 `size = constraints.constrain(textSize)`；(6) 由 `size` 与 `textSize` 的差、以及 `didExceedMaxLines` 判定 `didOverflowWidth/didOverflowHeight`，决定 `_needsClipping` 与 `_overflowShader`。

注意第 (4) 步是关键：inline widget 的**最终位置**由文字决定，所以必须先量文字。

**关键锚点**：
- [`RenderParagraph @ packages/flutter/lib/src/rendering/paragraph.dart:329`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L329)
- [`performLayout @ packages/flutter/lib/src/rendering/paragraph.dart:972`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L972)
- [`_layoutTextWithConstraints @ packages/flutter/lib/src/rendering/paragraph.dart:916`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L916)
- [`_adjustMaxWidth @ packages/flutter/lib/src/rendering/paragraph.dart:912`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L912) —— `softWrap || overflow == ellipsis` 时保留 maxWidth，否则 `double.infinity`
- [`_placeholderDimensions @ packages/flutter/lib/src/rendering/paragraph.dart:910`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L910)
- [`TextPainter _textPainter @ packages/flutter/lib/src/rendering/paragraph.dart:391`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L391)

**为什么这么设计**：`_adjustMaxWidth` 是 `softWrap: false` 的语义落点——单行不换行时把约束宽度改成 infinity，让 Skia 不做断行。`_placeholderDimensions` 被单独缓存，是因为 intrinsic 计算（`computeDryLayout` 走 `_textIntrinsics`）会覆写 `TextPainter` 的 placeholder 尺寸，必须能在最终 layout 前恢复。`size = constraints.constrain(textSize)` 而不是直接用 `textSize`，保证了「文字比约束大」时 RenderBox 仍满足父约束，溢出交给裁剪/淡出处理。

**常见误解**：以为 `size` 就是 `paragraph.width/height`。实际上 `TextPainter.size` 还要叠加 `_TextLayout` 的 paintOffset（`textAlign` 导致的内容偏移）与 `textWidthBasis` 的影响，且 `TextPainter.size` 来自 `_layoutCache.layout` 的缓存值而不是每次现算。

### 3.3 阶段三：`TextPainter.layout` —— 建 Paragraph、layout、缓存

**做什么**：`layout` 先做**缓存短路**：若 `_layoutCache` 存在且 `_resizeToFit(minWidth, maxWidth, textWidthBasis)` 判定「宽度没变 / 或没有软换行」，直接 return，一次 native 调用都不发。否则：`_createParagraph(text)` 建 `ui.ParagraphBuilder`（携 `ui.ParagraphStyle`），遍历 Span 树 `text.build(builder, ...)`，`builder.build()` 拿到 `ui.Paragraph`；随后 `paragraph.layout(ui.ParagraphConstraints(width: layoutMaxWidth))`；再包一层 `_TextLayout` 算 `contentWidth`。若 `maxWidth` 为无穷但 `minWidth` 有限，会**再 layout 一次**用 `maxIntrinsicLineExtent` 作为宽度，以避免无限宽下的 paintOffset 计算。

`_resizeToFit` 的判据很实用：`maxWidth == layoutMaxWidth`（同输入宽度），或 `paragraph.width` 与 `maxIntrinsicWidth` 都已「够宽到不会有软换行」。

**关键锚点**：
- [`TextPainter @ packages/flutter/lib/src/painting/text_painter.dart:620`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L620)
- [`layout @ packages/flutter/lib/src/painting/text_painter.dart:1268`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1268)
- [`_TextPainterLayoutCacheWithOffset @ packages/flutter/lib/src/painting/text_painter.dart:427`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L427)
- [`_resizeToFit @ packages/flutter/lib/src/painting/text_painter.dart:472`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L472)
- [`_createParagraph @ packages/flutter/lib/src/painting/text_painter.dart:1248`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1248)
- [`_createParagraphStyle @ packages/flutter/lib/src/painting/text_painter.dart:1130`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1130)
- [`_TextLayout @ packages/flutter/lib/src/painting/text_painter.dart:296`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L296)

**为什么这么设计**：`ui.Paragraph` 是**不可变**的——任何影响布局的样式变化都必须重建 Paragraph。所以 `TextPainter` 用 `_layoutCache` 把「paragraph + paintOffset + layoutMaxWidth + contentWidth」绑成一个缓存单元，宽度不变就整块复用。这也是 Flutter 文本次布局能接近零成本的原因：滚动时约束宽度不变，`_resizeToFit` 直接命中。

**常见误解**：认为每次 `layout` 都会重新 shaping。`_resizeToFit` 命中时既不做 shaping 也不做断行；即使未命中，`_createParagraph` 会重建 Paragraph（重新走 Skia 的 shaping），而第二次 `paragraph.layout` 只是断行。注释「line breaking is relatively cheap as compared to shaping」正是在说这两次调用的成本差异。

### 3.4 阶段四：`InlineSpan.build` —— Span 树压平成 builder 指令流

**做什么**：`TextSpan.build` 是一次深度优先遍历：有 `style` 就 `builder.pushStyle(style.getTextStyle(...))`，有 `text` 就 `builder.addText(text)`（非法字符 catch 后退化成 `\uFFFD`），然后递归 children，最后 `builder.pop()`。`WidgetSpan.build` 走另一条分支：从 `dimensions[builder.placeholderCount]` 取出已量好的尺寸，调 `builder.addPlaceholder(width, height, alignment, baseline, baselineOffset)`。`TextStyle.getTextStyle` 负责把框架 `TextStyle` 转成 `ui.TextStyle`（顺带用 `textScaler.scale(fontSize)` 应用非线性缩放），`getParagraphStyle` 负责段落级属性（align/direction/maxLines/ellipsis/strutStyle/textHeightBehavior/hyphens）。

**关键锚点**：
- [`TextSpan @ packages/flutter/lib/src/painting/text_span.dart:74`](../../../flutter/packages/flutter/lib/src/painting/text_span.dart#L74)
- [`build @ packages/flutter/lib/src/painting/text_span.dart:286`](../../../flutter/packages/flutter/lib/src/painting/text_span.dart#L286)
- [`build @ packages/flutter/lib/src/widgets/widget_span.dart:157`](../../../flutter/packages/flutter/lib/src/widgets/widget_span.dart#L157)
- [`TextStyle @ packages/flutter/lib/src/painting/text_style.dart:468`](../../../flutter/packages/flutter/lib/src/painting/text_style.dart#L468)
- [`getTextStyle @ packages/flutter/lib/src/painting/text_style.dart:1336`](../../../flutter/packages/flutter/lib/src/painting/text_style.dart#L1336)
- [`getParagraphStyle @ packages/flutter/lib/src/painting/text_style.dart:1391`](../../../flutter/packages/flutter/lib/src/painting/text_style.dart#L1391)
- [`TextStyle @ engine/src/flutter/lib/ui/text.dart:1741`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L1741)
- [`ParagraphStyle @ engine/src/flutter/lib/ui/text.dart:2036`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L2036)
- [`StrutStyle @ engine/src/flutter/lib/ui/text.dart:2297`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L2297)

**为什么这么设计**：`pushStyle`/`pop` 的栈式接口直接对应 Skia 的样式栈，Dart 侧只是把树形结构序列化。把「尺寸」作为 `addPlaceholder` 的参数传入（而不是让引擎去查），是因为 inline widget 的布局完全在框架侧，引擎无法知道它多大——这是框架与引擎「谁负责测量」的分界线。

**常见误解**：以为 `pushStyle` 会「继承」父样式。不会——Dart 侧的 `TextSpan` 在构造时已通过 `merge` 或显式继承把最终样式算好，`pushStyle` 推入的是完全解析后的 `ui.TextStyle`。

### 3.5 阶段五：dart:ui 边界 —— `ParagraphBuilder` 的 @Native 符号

**做什么**：`ParagraphBuilder` 是抽象类，工厂构造指向 `_NativeParagraphBuilder`。它的构造函数把 `ParagraphStyle` 编成 `Int32List`（`style._encoded`，用 bitmask 表达哪些字段有值）、把 `StrutStyle` 编成 `ByteData`，然后调 `_constructor`（`@Native` 符号 `ParagraphBuilder::Create`）。`pushStyle` 同样走编码路径；`addText` / `addPlaceholder` / `pop` / `build` 各有独立 `@Native` 符号。所有这些符号由 `dart_ui.cc` 的 `FFI_FUNCTION_LIST` / `FFI_METHOD_LIST` 注册进 `g_function_dispatchers`，运行时通过 `ResolveFfiNativeFunction` 按名字查表拿到函数指针。

**关键锚点**：
- [`ParagraphBuilder @ engine/src/flutter/lib/ui/text.dart:3511`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3511)
- [`_NativeParagraphBuilder @ engine/src/flutter/lib/ui/text.dart:3604`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3604)
- [`_constructor @ engine/src/flutter/lib/ui/text.dart:3640`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3640) —— 符号 `ParagraphBuilder::Create`
- [`build @ engine/src/flutter/lib/ui/text.dart:3823`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3823)
- [`_build @ engine/src/flutter/lib/ui/text.dart:3829`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3829) —— 符号 `ParagraphBuilder::build`
- [`Paragraph @ engine/src/flutter/lib/ui/text.dart:3058`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3058)
- [`layout @ engine/src/flutter/lib/ui/text.dart:3276`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3276)
- [`_paint @ engine/src/flutter/lib/ui/text.dart:3399`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3399) —— 符号 `Paragraph::paint`
- [`dispose @ engine/src/flutter/lib/ui/text.dart:3446`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3446)
- [`FFI_FUNCTION_LIST @ engine/src/flutter/lib/ui/dart_ui.cc:69`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L69)
- [`FFI_METHOD_LIST @ engine/src/flutter/lib/ui/dart_ui.cc:146`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L146)
- [`InitDispatcherMap @ engine/src/flutter/lib/ui/dart_ui.cc:343`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L343)
- [`ResolveFfiNativeFunction @ engine/src/flutter/lib/ui/dart_ui.cc:337`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L337)（函数体在 338）
- [`ParagraphBuilder, build @ engine/src/flutter/lib/ui/dart_ui.cc:224`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L224)
- [`FontWeight @ engine/src/flutter/lib/ui/text.dart:62`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L62)
- [`TextHeightBehavior @ engine/src/flutter/lib/ui/text.dart:1487`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L1487)
- [`LineMetrics @ engine/src/flutter/lib/ui/text.dart:2913`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L2913)

**为什么这么设计**：用 `@Native(symbol: '...')` + 字符串查表而不是直接 FFI 符号解析，是为了让「Dart 侧声明」与「C++ 侧实现」在**编译期**就对齐——`FFI_METHOD_LIST` 里若写了不存在的 `Class::method`，`FfiDispatcher` 模板实例化会失败。这比运行时崩溃早得多。样式用 `Int32List` + bitmask 编码而不是逐字段 native 调用，是为了把「一次 pushStyle」压成一次跨边界。

**常见误解**：把 `ParagraphBuilder::Build` 当成出口。[`txt/src/txt/paragraph_builder.h:69`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.h#L69) 的 `virtual std::unique_ptr<Paragraph> Build() = 0;` 只是**纯虚声明**，`txt/src/txt/paragraph_builder.cc` 全文只有 `CreateSkiaBuilder` 一个函数，没有 `Build` 实现。唯一实现在 [`ParagraphBuilderSkia::Build @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82)。

### 3.6 阶段六：C++ 侧 `flutter::ParagraphBuilder` —— 解码与建 Skia builder

**做什么**：`ParagraphBuilder::ParagraphBuilder`（[`paragraph_builder.cc:232`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L232)）拿到 `encoded_data` 后，按 bitmask 逐位解码成 `txt::ParagraphStyle`：`kPSTextAlignMask`、`kPSFontWeightMask`、`kPSTextHeightBehaviorMask`（解码到 [`paragraph_style.h:71`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_style.h#L71) 的 `text_height_behavior`）、`kPSMaxLinesMask`、`kPSRenderSoftHyphensMask`……`kPSStrutStyleMask` 交给 `decodeStrut`，`kPSEllipsisMask` 直接赋 `style.ellipsis`（对应 [`paragraph_style.h:92`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_style.h#L92) 的 `std::u16string ellipsis`）。最后从 `UIDartState` 拿 `PlatformConfigurationClient::GetFontCollection()`（虚函数声明在 [`platform_configuration.h:142`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L142)，实现在 [`engine.cc:587`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L587)），读 `IsImpellerEnabled()`，调 `txt::ParagraphBuilder::CreateSkiaBuilder(style, font_collection.GetFontCollection(), impeller_enabled)`。

`CreateSkiaBuilder`（[`txt/src/txt/paragraph_builder.cc:19`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.cc#L19)）只有一行实际动作：`return std::make_unique<ParagraphBuilderSkia>(...)` —— 这就是「txt 接口层不含实现」的实证。

**关键锚点**：
- [`ParagraphBuilder @ engine/src/flutter/lib/ui/text/paragraph_builder.h:20`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.h#L20)
- [`ParagraphBuilder::Create @ engine/src/flutter/lib/ui/text/paragraph_builder.cc:158`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L158)
- [`ParagraphBuilder::ParagraphBuilder @ engine/src/flutter/lib/ui/text/paragraph_builder.cc:232`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L232)
- [`decodeStrut @ engine/src/flutter/lib/ui/text/paragraph_builder.cc:176`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L176)
- [`ParagraphBuilder::pushStyle @ engine/src/flutter/lib/ui/text/paragraph_builder.cc:385`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L385)
- [`ParagraphBuilder::pop @ engine/src/flutter/lib/ui/text/paragraph_builder.cc:513`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L513)
- [`ParagraphBuilder::addPlaceholder @ engine/src/flutter/lib/ui/text/paragraph_builder.cc:537`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L537)
- [`ParagraphBuilder::build @ engine/src/flutter/lib/ui/text/paragraph_builder.cc:549`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L549)
- [`CreateSkiaBuilder @ engine/src/flutter/txt/src/txt/paragraph_builder.cc:19`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.cc#L19)
- [`Build @ engine/src/flutter/txt/src/txt/paragraph_builder.h:69`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.h#L69) —— 纯虚、无实现
- [`class ParagraphStyle @ engine/src/flutter/txt/src/txt/paragraph_style.h:61`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_style.h#L61)
- [`GetFontCollection @ engine/src/flutter/lib/ui/window/platform_configuration.h:142`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L142)
- [`Engine::GetFontCollection @ engine/src/flutter/shell/common/engine.cc:587`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L587)

**为什么这么设计**：`txt` 层的存在意义是**隔离 Skia 类型**。`flutter::ParagraphBuilder` 只知道 `txt::ParagraphStyle`，不知道 `skt::ParagraphStyle`；这样 Skia 升级导致的 API 变化被限制在 `txt/src/skia/` 两个文件内。`@Native` 的 `ParagraphBuilder::build` 之所以写成 `void build(Dart_Handle paragraph_handle)` 这种「出参」形式，是因为 C++ 需要把新对象关联到 Dart 侧**已创建好**的 wrapper 上（`Paragraph::Create(paragraph_handle, ...)`），避免跨边界传对象指针。

**常见误解**：以为 `flutter::ParagraphBuilder` 会做字体匹配。不会——它只做「解码 + 转交」，`FontCollection` 只是被**引用**着传给 Skia，匹配发生在 Skia 内部。

### 3.7 阶段七：`ParagraphBuilderSkia` —— txt 类型翻译成 Skia 类型

**做什么**：构造函数（[`paragraph_builder_skia.cc:35`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L35)）做三件事：存 `base_style_`（来自 `ParagraphStyle::GetTextStyle()`）、存 `impeller_enabled_`、调 `skt::ParagraphBuilder::make(TxtToSkia(style), font_collection->CreateSktFontCollection(), SkUnicodes::ICU::Make())`。**注意最后这个参数**：ICU 的 Unicode 实现是**唯一**从 Flutter 显式注入 Skia 的「文本算法依赖」，bidi 与字形簇切分的入口在这里。

`TxtToSkia(const ParagraphStyle&)`（[`paragraph_builder_skia.cc:93`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L93)）是全部样式翻译的集中地：`setFontStyle`、`setFontSize`、`setHeight`/`setHeightOverride`、`setFontFamilies`、`setLocale`、`setFontArguments`（把 `wght` 轴作为 variation position 传进去，变量字体靠这条）、strut 的一整套 `setStrutStyle`、`setTextAlign`、`setTextDirection`、`setMaxLines`、`setEllipsis`（135 行）、`setTextHeightBehavior`（136 行），最后 `turnHintingOff()`、`setReplaceTabCharacters(true)`、`setApplyRoundingHack(false)`。

`PushStyle`/`AddText`/`AddPlaceholder` 都只有一行转发；`AddPlaceholder` 先把 `txt::PlaceholderRun` 转成 `skt::PlaceholderStyle`。

**关键锚点**：
- [`ParagraphBuilderSkia @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.h:20`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.h#L20)
- [`ParagraphBuilderSkia::ParagraphBuilderSkia @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:35`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L35)
- [`ParagraphBuilderSkia::PushStyle @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:47`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L47)
- [`ParagraphBuilderSkia::AddText @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:61`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L61)
- [`ParagraphBuilderSkia::AddPlaceholder @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:70`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L70)
- [`ParagraphBuilderSkia::Build @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82)
- [`TxtToSkia @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:93`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L93)
- [`class TextStyle @ engine/src/flutter/txt/src/txt/text_style.h:24`](../../../flutter/engine/src/flutter/txt/src/txt/text_style.h#L24)
- [`ParagraphStyle::GetTextStyle @ engine/src/flutter/txt/src/txt/paragraph_style.cc:11`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_style.cc#L11)
- [`class PlaceholderRun @ engine/src/flutter/txt/src/txt/placeholder_run.h:47`](../../../flutter/engine/src/flutter/txt/src/txt/placeholder_run.h#L47)
- [`PlaceholderRun::PlaceholderRun @ engine/src/flutter/txt/src/txt/placeholder_run.cc:11`](../../../flutter/engine/src/flutter/txt/src/txt/placeholder_run.cc#L11)
- [`class FontFeatures @ engine/src/flutter/txt/src/txt/font_features.h:16`](../../../flutter/engine/src/flutter/txt/src/txt/font_features.h#L16)

**为什么这么设计**：`turnHintingOff()` 与 `setApplyRoundingHack(false)` 是 Flutter 刻意的「排版确定性」选择——关掉 hinting，字形 advance 才是纯设计值，跨平台视觉一致；`setReplaceTabCharacters(true)` 把制表符替换为空格，避免引擎与框架对 tab 宽度理解不一致。把 `impeller_enabled_` 一路带到 `ParagraphSkia`，是因为 `DrawText` 时要决定走 `DlTextSkia` 还是 `DlTextImpeller`。

**常见误解**：以为 `TxtToSkia` 会处理 `fontFamilyFallback`。段落级的 `TxtToSkia(ParagraphStyle)` 只设**单个** `txt.font_family`；fallback 列表在 `TxtToSkia(TextStyle)`（第二个重载）里通过 `setFontFamilies(skia_fonts)` 整体传入。

### 3.8 阶段八：`ParagraphSkia` —— 布局、度量、绘制的三入口

**做什么**：`ParagraphSkia` 持有 `std::unique_ptr<skt::Paragraph> paragraph_`、`std::vector<DlPaint> dl_paints_`、`bool impeller_enabled_`。
- `Layout(width)`（294 行）：先 `line_metrics_.reset()` 让缓存失效，再 `paragraph_->layout(width)`。**这一行就是断行 + 字形定位的执行点**。
- 度量：`GetHeight`/`GetMaxWidth`/`GetLongestLine`/`GetMinIntrinsicWidth`/`GetMaxIntrinsicWidth`/`GetAlphabeticBaseline` 全是 `SkScalarToDouble(paragraph_->...)` 的薄包装。
- `GetLineMetrics()`（228 行）：懒计算，把 `skt::LineMetrics` 逐个拷成 `txt::LineMetrics`，并把每个 style run 的 `skt::StyleMetrics` 拷成 `line_metrics_styles_`。
- `Paint(builder, x, y)`（300 行）：构造一个 `DisplayListParagraphPainter`，调 `paragraph_->paint(&painter, x, y)`。**这是回调式的**——Skia 在内部遍历 run，每遇到一段文本就回调 `drawTextBlob(SkTextBlob, x, y, paint)`，Flutter 在回调里把 `SkTextBlob` 包成 `DlText` 再 `builder_->DrawText(...)`。

**关键锚点**：
- [`ParagraphSkia @ engine/src/flutter/txt/src/skia/paragraph_skia.h:17`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.h#L17)
- [`ParagraphSkia::ParagraphSkia @ engine/src/flutter/txt/src/skia/paragraph_skia.cc:209`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L209)
- [`ParagraphSkia::Layout @ engine/src/flutter/txt/src/skia/paragraph_skia.cc:294`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L294)
- [`ParagraphSkia::Paint @ engine/src/flutter/txt/src/skia/paragraph_skia.cc:300`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L300)
- [`ParagraphSkia::GetLineMetrics @ engine/src/flutter/txt/src/skia/paragraph_skia.cc:228`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L228)
- [`DisplayListParagraphPainter @ engine/src/flutter/txt/src/skia/paragraph_skia.cc:36`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L36)
- [`drawTextBlob @ engine/src/flutter/txt/src/skia/paragraph_skia.cc:62`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L62)
- [`class Paragraph @ engine/src/flutter/txt/src/txt/paragraph.h:22`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph.h#L22)

**为什么这么设计**：`Paint` 用回调而非「返回一个文本列表」，是因为 Skia 的 `skt::Paragraph` 内部按行按 run 组织，直接暴露结构会泄漏 Skia 类型；回调接口 `skt::ParagraphPainter` 让 Flutter 只需实现 `drawTextBlob`/`drawTextShadow`/`drawRect`/`drawPath` 等少数方法，就把「Skia 的画法」翻译成「display list 的画法」。这个反转是本篇最重要的事实之一：**绘制阶段 Flutter 是 Skia 的调用者，但逐 run 的细节由 Skia 主导**。

**常见误解**：以为 `ParagraphSkia` 缓存了 `SkTextBlob`。没有——`SkTextBlob` 是 `paint` 时才由 Skia 现场产出（或在 Skia 内部缓存），Flutter 侧拿到就立刻包成 `DlTextSkia`/`DlTextImpeller` 放进 display list。

### 3.9 阶段九：`RenderParagraph.paint` 与 `TextPainter.paint` —— 两段式绘制的坑

**做什么**：`RenderParagraph.paint` 第一步就**重新调 `_layoutTextWithConstraints(constraints)`**（注释说明：`textAlign` 只触发 repaint 时，layout 可能已被 invalidate 但 `performLayout` 没跑）。然后按 `_needsClipping` 决定是否 `save + clipRect`，有 `_overflowShader`（fade）时改 `saveLayer`，最后 `_textPainter.paint(context.canvas, offset)`，再 `paintInlineChildren`。

`TextPainter.paint` 的关键分支是 `_rebuildParagraphForPaint`：若为真，说明「只有 paint 属性变了」（如颜色、阴影），但 `ui.Paragraph` 不可变，只能整个重建——`_createParagraph(text!)..layout(...)`，断言新旧 `width` 相等，再 `paragraph.dispose()` 丢旧的。之后 `canvas.drawParagraph(layoutCache.paragraph, offset + paintOffset)`。

**关键锚点**：
- [`paint @ packages/flutter/lib/src/rendering/paragraph.dart:1046`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L1046)
- [`_layoutTextWithConstraints(constraints) @ packages/flutter/lib/src/rendering/paragraph.dart:1050`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L1050)
- [`_textPainter.paint @ packages/flutter/lib/src/rendering/paragraph.dart:1089`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L1089)
- [`_needsClipping @ packages/flutter/lib/src/rendering/paragraph.dart:889`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L889)
- [`paint @ packages/flutter/lib/src/painting/text_painter.dart:1369`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1369)
- [`_rebuildParagraphForPaint @ packages/flutter/lib/src/painting/text_painter.dart:783`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L783)
- [`canvas.drawParagraph @ packages/flutter/lib/src/painting/text_painter.dart:1405`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1405)
- [`drawParagraph @ engine/src/flutter/lib/ui/painting.dart:8251`](../../../flutter/engine/src/flutter/lib/ui/painting.dart#L8251)
- [`Paragraph::paint @ engine/src/flutter/lib/ui/text/paragraph.cc:65`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L65)

**为什么这么设计**：在 `paint` 里重复调 `layout`，是「layout 与 paint 可能被独立调度」这一渲染框架事实的直接后果；代价被 `_resizeToFit` 的缓存短路吸收了。`_rebuildParagraphForPaint` 的存在是 `ui.Paragraph` 不可变性的补丁——注意 `_createParagraph` 里会把 `_rebuildParagraphForPaint` 重置为 false，所以「改颜色 → 重建一次」不会重复发生。

**常见误解**：以为改 `TextStyle.color` 是纯 repaint、零成本。实际上会重建整个 `ui.Paragraph` 并重新 `layout`（尽管 Skia 可能复用内部 shaped run）。[`text_painter.dart:1390`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1390) 的注释「even if we know that there is only paint changes, there's no API to only make those updates」就是这个限制的自白。

### 3.10 阶段十：字体集合装配与回退链

**做什么**：`FontCollection` 维护四个 `SkFontMgr`：`dynamic_font_manager_`（运行时 `loadFontFromList` 注册的）、`asset_font_manager_`（打包字体）、`test_font_manager_`（测试）、`default_font_manager_`（系统）。`GetFontManagerOrder()` 返回的顺序就是查询优先级：dynamic → asset → test → default。`CreateSktFontCollection()` 首次调用时 `sk_make_sp<skia::textlayout::FontCollection>()`，把 `GetDefaultFontFamilies()` 得到的家族名列表和四个 manager 塞进去，并继承 `enable_font_fallback_`。任何 manager 变更（`SetAssetFontManager` 等）都会 `skt_collection_.reset()`，下次重建。

Android 上 `GetDefaultFontManager` 返回 `SkFontMgr_New_Android(nullptr, SkFontScanner_Make_FreeType())`（编译期由 `SK_FONTMGR_ANDROID_AVAILABLE` 决定），默认家族只有 `{"sans-serif"}`。进程启动时 Java 侧 `FlutterLoader` 会 `prefetchDefaultFontManager()`，落到 `FlutterJNI.nativePrefetchDefaultFontManager` → [`flutter_main.cc:238`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L238) 的 `PrefetchDefaultFontManager`，目的只是**把首次 SkFontMgr 初始化的耗时挪到启动阶段**。

运行时注册字体：`loadFontFromList`（Dart）→ `_loadFontFromList` → `FontCollection::LoadFontFromList`（C++）→ `font_mgr->makeFromStream` 建 typeface → `TypefaceFontAssetProvider::RegisterTypeface(typeface, family_name)` → `ClearFontFamilyCache()`，最后 Dart 侧发一条 `fontsChange` 平台消息。

**关键锚点**：
- [`FontCollection @ engine/src/flutter/txt/src/txt/font_collection.h:24`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.h#L24)
- [`FontCollection::SetupDefaultFontManager @ engine/src/flutter/txt/src/txt/font_collection.cc:34`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.cc#L34)
- [`GetFontManagerOrder @ engine/src/flutter/txt/src/txt/font_collection.cc:81`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.cc#L81)
- [`FontCollection::CreateSktFontCollection @ engine/src/flutter/txt/src/txt/font_collection.cc:112`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.cc#L112)
- [`FontCollection::DisableFontFallback @ engine/src/flutter/txt/src/txt/font_collection.cc:99`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.cc#L99)
- [`GetDefaultFontManager @ engine/src/flutter/txt/src/txt/platform_android.cc:22`](../../../flutter/engine/src/flutter/txt/src/txt/platform_android.cc#L22)
- [`GetDefaultFontFamilies @ engine/src/flutter/txt/src/txt/platform_android.cc:18`](../../../flutter/engine/src/flutter/txt/src/txt/platform_android.cc#L18)
- [`RegisterTypeface @ engine/src/flutter/txt/src/txt/typeface_font_asset_provider.cc:37`](../../../flutter/engine/src/flutter/txt/src/txt/typeface_font_asset_provider.cc#L37)
- [`class FontAssetProvider @ engine/src/flutter/txt/src/txt/font_asset_provider.h:14`](../../../flutter/engine/src/flutter/txt/src/txt/font_asset_provider.h#L14)
- [`class AssetFontManager @ engine/src/flutter/txt/src/txt/asset_font_manager.h:19`](../../../flutter/engine/src/flutter/txt/src/txt/asset_font_manager.h#L19)
- [`FontCollection::LoadFontFromList @ engine/src/flutter/lib/ui/text/font_collection.cc:156`](../../../flutter/engine/src/flutter/lib/ui/text/font_collection.cc#L156)
- [`loadFontFromList @ engine/src/flutter/lib/ui/text.dart:3841`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3841)
- [`_loadFontFromList @ engine/src/flutter/lib/ui/text.dart:3869`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3869)
- [`Engine::SetupDefaultFontManager @ engine/src/flutter/shell/common/engine.cc:150`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L150)
- [`PrefetchDefaultFontManager @ engine/src/flutter/shell/platform/android/flutter_main.cc:238`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L238)
- [`nativePrefetchDefaultFontManager @ engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:173`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L173)

**为什么这么设计**：顺序把「用户注册」排在「系统」之前，保证运行时下载的字体能覆盖系统同名字体；`test_font_manager_` 用 `DisableFontFallback()` 强制测试字体确定性。`AssetFontManager::onMatchFamilyStyleCharacter` 直接 `return nullptr`（[`asset_font_manager.cc:53`](../../../flutter/engine/src/flutter/txt/src/txt/asset_font_manager.cc#L53)），即**打包字体不参与按字符的回退**——回退只能由 default（系统）manager 完成，这是刻意避免「打包字体意外吞掉 emoji」的设计。

**常见误解**：以为 `fontFamilyFallback` 是在 Flutter 层逐字符试的。真正的逐字符回退在 Skia 的 `SkFontCollection` 内，Flutter 只提供「候选家族列表 + 四个 FontMgr」。

### 3.11 阶段十一：绘制后端的交接 —— Impeller 与 Skia 的分叉

**做什么**：`DisplayListParagraphPainter::drawTextBlob` 里三种命运：
1. Impeller 关闭 → `builder_->DrawText(DlTextSkia::Make(blob), x, y, paint)`，SkTextBlob 原封不动进 display list。
2. Impeller 开启且 `ShouldRenderAsPath(paint)` 为真 → 用 `skt::Paragraph::GetPath(blob)` 把文本转成 `SkPath` 再 `DrawPath`；若 path 为空（注释说「这是 emoji，应原样绘制」）则退回 `DlTextImpeller`。
3. Impeller 开启、普通情况 → `builder_->DrawText(DlTextImpeller::Make(impeller::MakeTextFrameFromTextBlobSkia(blob)), ...)`。

`MakeTextFrameFromTextBlobSkia` 把 `SkTextBlob` **反推**成 `impeller::TextFrame`（`TextRun` + `Font`/`Typeface` + `Glyph`）。之后 Impeller 侧两条路径：`DlDispatcherBase::drawText`（直接绘制 pass）直接 `GetCanvas().DrawTextFrame(...)`；`FirstPassDispatcher::drawText`（覆盖 pass 前置统计）把 frame 加进 `LazyGlyphAtlas::AddTextFrame`，让 glyph 先进地图集。

**关键锚点**：
- [`drawTextBlob @ engine/src/flutter/txt/src/skia/paragraph_skia.cc:62`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L62)
- [`DlTextSkia @ engine/src/flutter/display_list/dl_text_skia.h:13`](../../../flutter/engine/src/flutter/display_list/dl_text_skia.h#L13)
- [`DlTextImpeller @ engine/src/flutter/impeller/display_list/dl_text_impeller.h:14`](../../../flutter/engine/src/flutter/impeller/display_list/dl_text_impeller.h#L14)
- [`MakeTextFrameFromTextBlobSkia @ engine/src/flutter/impeller/typographer/backends/skia/text_frame_skia.cc:45`](../../../flutter/engine/src/flutter/impeller/typographer/backends/skia/text_frame_skia.cc#L45)
- [`TextFrame @ engine/src/flutter/impeller/typographer/text_frame.h:27`](../../../flutter/engine/src/flutter/impeller/typographer/text_frame.h#L27)
- [`TextRun @ engine/src/flutter/impeller/typographer/text_run.h:20`](../../../flutter/engine/src/flutter/impeller/typographer/text_run.h#L20)
- [`Font @ engine/src/flutter/impeller/typographer/font.h:36`](../../../flutter/engine/src/flutter/impeller/typographer/font.h#L36)
- [`Typeface @ engine/src/flutter/impeller/typographer/typeface.h:18`](../../../flutter/engine/src/flutter/impeller/typographer/typeface.h#L18)
- [`GlyphAtlas @ engine/src/flutter/impeller/typographer/glyph_atlas.h:37`](../../../flutter/engine/src/flutter/impeller/typographer/glyph_atlas.h#L37)
- [`AddTextFrame @ engine/src/flutter/impeller/typographer/lazy_glyph_atlas.h:23`](../../../flutter/engine/src/flutter/impeller/typographer/lazy_glyph_atlas.h#L23)
- [`TypographerContext @ engine/src/flutter/impeller/typographer/typographer_context.h:38`](../../../flutter/engine/src/flutter/impeller/typographer/typographer_context.h#L38)
- [`DlDispatcherBase::drawText @ engine/src/flutter/impeller/display_list/dl_dispatcher.cc:852`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L852)
- [`FirstPassDispatcher::drawText @ engine/src/flutter/impeller/display_list/dl_dispatcher.cc:1159`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L1159)
- [`Canvas::DrawTextFrame @ engine/src/flutter/impeller/display_list/canvas.cc:2267`](../../../flutter/engine/src/flutter/impeller/display_list/canvas.cc#L2267)

**为什么这么设计**：Impeller 没有自己的文本排版器——它复用 Skia 的 shaping 结果，只是在**光栅化与缓存**上不同（glyph atlas 预先上传 vs SkTextBlob 直接画）。`ShouldRenderAsPath` 分支针对「文字要描边/做特殊 paint」的场景，转 path 才能正确应用 stroke；而 emoji 的 path 为空，只能退回字形绘制。

**常见误解**：以为开 Impeller 后文本排版走「Impeller typographer」。`TypographerContext`/`GlyphAtlas` 只管**字形位图的地图集**，文本的断行与 shaping 与 Impeller 无关，仍然由 skparagraph 完成。

### 3.12 阶段十二：特殊能力落点速查

**做什么**：把六个能力各自钉到具体行：

| 能力 | Flutter 侧 | 跨边界 | Skia 侧（txt 转换点） |
| --- | --- | --- | --- |
| `TextOverflow.ellipsis` | `_kEllipsis` 常量 [`paragraph.dart:50`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L50)，赋值在 [`paragraph.dart:376`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L376) | `kPSEllipsisMask`（[`paragraph_builder.cc:300`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L300)） | `setEllipsis`（[`paragraph_builder_skia.cc:135`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L135)） |
| `TextOverflow.clip/fade` | `_needsClipping` / `_overflowShader`（[`paragraph.dart:889`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L889)，判定 [`paragraph.dart:1003`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L1003)） | 无（纯框架裁剪） | — |
| `strutStyle` | `StrutStyle`（[`ui/text.dart:2297`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L2297)）→ `getParagraphStyle` | `decodeStrut`（[`paragraph_builder.cc:176`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L176)） | `setStrutStyle`（[`paragraph_builder_skia.cc:130`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L130)） |
| `TextHeightBehavior` | [`ui/text.dart:1487`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L1487) | `kPSTextHeightBehaviorMask`（[`paragraph_builder.cc:281`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L281)） | `setTextHeightBehavior`（[`paragraph_builder_skia.cc:136`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L136)） |
| emoji 彩色字形 | 无（框架不感知） | 无 | 仅 `TextFrame::HasColor()`（[`text_frame.h:77`](../../../flutter/engine/src/flutter/impeller/typographer/text_frame.h#L77)）+ 注释 |
| bidi | `ParagraphStyle.textDirection` | 随 `ParagraphStyle` 编码 | `SkUnicodes::ICU::Make()`（[`paragraph_builder_skia.cc:42`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L42)）+ `setTextDirection`（133 行） |

**关键锚点**：
- [`_kEllipsis @ packages/flutter/lib/src/rendering/paragraph.dart:50`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L50)
- [`_adjustMaxWidth @ packages/flutter/lib/src/rendering/paragraph.dart:912`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L912)
- [`_needsClipping @ packages/flutter/lib/src/rendering/paragraph.dart:1003`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L1003)
- [`kPSEllipsisMask @ engine/src/flutter/lib/ui/text/paragraph_builder.cc:300`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L300)（`style.ellipsis = ellipsis` 在 301）
- [`kPSStrutStyleMask @ engine/src/flutter/lib/ui/text/paragraph_builder.cc:296`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L296)
- [`kPSTextHeightBehaviorMask @ engine/src/flutter/lib/ui/text/paragraph_builder.cc:281`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L281)
- [`turnHintingOff @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:139`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L139)
- [`SkUnicodes @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:42`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L42)
- [`onMatchFamilyStyleCharacter @ engine/src/flutter/txt/src/txt/asset_font_manager.cc:53`](../../../flutter/engine/src/flutter/txt/src/txt/asset_font_manager.cc#L53)
- [`FontFallbackManager @ engine/src/flutter/lib/web_ui/lib/src/engine/font_fallbacks.dart:18`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/font_fallbacks.dart#L18)

**为什么这么设计**：ellipsis 走引擎（需要知道断行后剩余空间才决定截断位置），clip/fade 走框架（纯几何裁剪，引擎无需知情）。这个划分原则是：**凡是需要「知道行布局才能决定」的，交给引擎；纯像素效果的，留在框架**。emoji 完全在引擎侧，因为字形位图（彩色或灰度）的选择是字体与 raster 的事。

**常见误解**：以为 `TextOverflow.ellipsis` 就是「在末尾加 …」。它由 Skia 在断行时把最后一行替换成省略号并给出新的 `LineMetrics`，框架只是不再额外裁剪；真正的实现细节不可见，进 unverifiable。

---

## 4. 锚点表

> 行号均为 `grep -n` 实测（`source_rev: b83ab5fcd42`）。「侧」列：框架 = `packages/flutter/lib`，ui = `engine/src/flutter/lib/ui`，引擎 = `engine/src/flutter/txt` 与 `impeller`。

### 4.1 Dart 框架侧

| 侧 | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 框架 | `Text` | [`packages/flutter/lib/src/widgets/text.dart:497`](../../../flutter/packages/flutter/lib/src/widgets/text.dart#L497) | StatelessWidget，文本入口 |
| 框架 | `Text.build` | [`packages/flutter/lib/src/widgets/text.dart:725`](../../../flutter/packages/flutter/lib/src/widgets/text.dart#L725) | 合并 DefaultTextStyle、施加 MediaQuery 覆盖 |
| 框架 | `DefaultTextStyle` | [`packages/flutter/lib/src/widgets/text.dart:55`](../../../flutter/packages/flutter/lib/src/widgets/text.dart#L55) | InheritedTheme，环境样式来源 |
| 框架 | `_RichText.build` | [`packages/flutter/lib/src/widgets/text.dart:980`](../../../flutter/packages/flutter/lib/src/widgets/text.dart#L980) | 参数原样转给 RichText |
| 框架 | `RichText` | [`packages/flutter/lib/src/widgets/basic.dart:6561`](../../../flutter/packages/flutter/lib/src/widgets/basic.dart#L6561) | MultiChildRenderObjectWidget |
| 框架 | `createRenderObject` | [`packages/flutter/lib/src/widgets/basic.dart:6719`](../../../flutter/packages/flutter/lib/src/widgets/basic.dart#L6719) | 建 RenderParagraph |
| 框架 | `RenderParagraph` | [`packages/flutter/lib/src/rendering/paragraph.dart:329`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L329) | 本篇入口锚点 |
| 框架 | `_textPainter` | [`packages/flutter/lib/src/rendering/paragraph.dart:391`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L391) | RenderParagraph 持有唯一 TextPainter |
| 框架 | `performLayout` | [`packages/flutter/lib/src/rendering/paragraph.dart:972`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L972) | 量占位符 → 量文字 → 定 size |
| 框架 | `_layoutTextWithConstraints` | [`packages/flutter/lib/src/rendering/paragraph.dart:916`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L916) | 灌 placeholder 尺寸后 layout |
| 框架 | `_adjustMaxWidth` | [`packages/flutter/lib/src/rendering/paragraph.dart:912`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L912) | softWrap/ellipsis 决定是否放宽到 infinity |
| 框架 | `_placeholderDimensions` | [`packages/flutter/lib/src/rendering/paragraph.dart:910`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L910) | 缓存 inline widget 尺寸 |
| 框架 | `set text` | [`packages/flutter/lib/src/rendering/paragraph.dart:423`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L423) | compareTo 四级分派 |
| 框架 | `dispose` | [`packages/flutter/lib/src/rendering/paragraph.dart:567`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L567) | 释放 TextPainter 与 intrinsics 缓存 |
| 框架 | `systemFontsDidChange` | [`packages/flutter/lib/src/rendering/paragraph.dart:900`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L900) | 系统字体变化 → markNeedsLayout |
| 框架 | `paint` | [`packages/flutter/lib/src/rendering/paragraph.dart:1046`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L1046) | 裁剪 + overflow shader + paint |
| 框架 | `_needsClipping` | [`packages/flutter/lib/src/rendering/paragraph.dart:889`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L889) | 溢出是否需要 clip |
| 框架 | `TextPainter` | [`packages/flutter/lib/src/painting/text_painter.dart:620`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L620) | 排版/绘制的核心持有者 |
| 框架 | `layout` | [`packages/flutter/lib/src/painting/text_painter.dart:1268`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1268) | 缓存短路 + 建 Paragraph + layout |
| 框架 | `_createParagraph` | [`packages/flutter/lib/src/painting/text_painter.dart:1248`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1248) | 建 builder、走 Span 树、build() |
| 框架 | `_createParagraphStyle` | [`packages/flutter/lib/src/painting/text_painter.dart:1130`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1130) | 组装 ui.ParagraphStyle |
| 框架 | `_TextPainterLayoutCacheWithOffset` | [`packages/flutter/lib/src/painting/text_painter.dart:427`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L427) | paragraph + paintOffset 的缓存单元 |
| 框架 | `_resizeToFit` | [`packages/flutter/lib/src/painting/text_painter.dart:472`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L472) | 宽度不变则跳过重排 |
| 框架 | `_TextLayout` | [`packages/flutter/lib/src/painting/text_painter.dart:296`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L296) | 读 width/height/lineMetrics 的视图 |
| 框架 | `paint` | [`packages/flutter/lib/src/painting/text_painter.dart:1369`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1369) | 必要时重建 Paragraph 再 drawParagraph |
| 框架 | `_rebuildParagraphForPaint` | [`packages/flutter/lib/src/painting/text_painter.dart:783`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L783) | 仅 paint 变化时的重建开关 |
| 框架 | `canvas.drawParagraph` | [`packages/flutter/lib/src/painting/text_painter.dart:1405`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1405) | 绘画调用的最后一跳 |
| 框架 | `computeLineMetrics` | [`packages/flutter/lib/src/painting/text_painter.dart:1841`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1841) | 行度量（读缓存） |
| 框架 | `dispose` | [`packages/flutter/lib/src/painting/text_painter.dart:1864`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1864) | 释放 layoutTemplate 与 layoutCache |
| 框架 | `markNeedsLayout` | [`packages/flutter/lib/src/painting/text_painter.dart:810`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L810) | dispose paragraph 并清缓存 |
| 框架 | `TextSpan` | [`packages/flutter/lib/src/painting/text_span.dart:74`](../../../flutter/packages/flutter/lib/src/painting/text_span.dart#L74) | Span 树节点 |
| 框架 | `TextSpan.build` | [`packages/flutter/lib/src/painting/text_span.dart:286`](../../../flutter/packages/flutter/lib/src/painting/text_span.dart#L286) | pushStyle/addText/pop |
| 框架 | `TextSpan.compareTo` | [`packages/flutter/lib/src/painting/text_span.dart:481`](../../../flutter/packages/flutter/lib/src/painting/text_span.dart#L481) | 分级比较的来源 |
| 框架 | `InlineSpan` | [`packages/flutter/lib/src/painting/inline_span.dart:219`](../../../flutter/packages/flutter/lib/src/painting/inline_span.dart#L219) | 抽象基类 |
| 框架 | `compareTo` | [`packages/flutter/lib/src/painting/inline_span.dart:409`](../../../flutter/packages/flutter/lib/src/painting/inline_span.dart#L409) | RenderComparison 契约 |
| 框架 | `TextStyle` | [`packages/flutter/lib/src/painting/text_style.dart:468`](../../../flutter/packages/flutter/lib/src/painting/text_style.dart#L468) | 框架样式 |
| 框架 | `getTextStyle` | [`packages/flutter/lib/src/painting/text_style.dart:1336`](../../../flutter/packages/flutter/lib/src/painting/text_style.dart#L1336) | 框架 TextStyle → ui.TextStyle |
| 框架 | `getParagraphStyle` | [`packages/flutter/lib/src/painting/text_style.dart:1391`](../../../flutter/packages/flutter/lib/src/painting/text_style.dart#L1391) | 框架 TextStyle → ui.ParagraphStyle |
| 框架 | `StrutStyle` | [`packages/flutter/lib/src/painting/strut_style.dart:291`](../../../flutter/packages/flutter/lib/src/painting/strut_style.dart#L291) | 支柱样式 |
| 框架 | `WidgetSpan.build` | [`packages/flutter/lib/src/widgets/widget_span.dart:157`](../../../flutter/packages/flutter/lib/src/widgets/widget_span.dart#L157) | addPlaceholder 的来源 |

### 4.2 dart:ui 侧

| 侧 | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| ui | `ParagraphBuilder` | [`engine/src/flutter/lib/ui/text.dart:3511`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3511) | 抽象类，工厂指向 _NativeParagraphBuilder |
| ui | `_NativeParagraphBuilder` | [`engine/src/flutter/lib/ui/text.dart:3604`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3604) | 编码 style/strut 后调 _constructor |
| ui | `_constructor` | [`engine/src/flutter/lib/ui/text.dart:3640`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3640) | @Native `ParagraphBuilder::Create` |
| ui | `build` | [`engine/src/flutter/lib/ui/text.dart:3823`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3823) | 建空 _NativeParagraph 再填 |
| ui | `_build` | [`engine/src/flutter/lib/ui/text.dart:3829`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3829) | @Native `ParagraphBuilder::build` |
| ui | `Paragraph` | [`engine/src/flutter/lib/ui/text.dart:3058`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3058) | 抽象类 |
| ui | `_NativeParagraph` | [`engine/src/flutter/lib/ui/text.dart:3234`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3234) | 带 _needsLayout 断言的实现 |
| ui | `layout` | [`engine/src/flutter/lib/ui/text.dart:3276`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3276) | @Native `Paragraph::layout` |
| ui | `_paint` | [`engine/src/flutter/lib/ui/text.dart:3399`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3399) | @Native `Paragraph::paint` |
| ui | `computeLineMetrics` | [`engine/src/flutter/lib/ui/text.dart:3403`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3403) | 解 9 元组编码 |
| ui | `dispose` | [`engine/src/flutter/lib/ui/text.dart:3446`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3446) | @Native `Paragraph::dispose` |
| ui | `TextStyle` | [`engine/src/flutter/lib/ui/text.dart:1741`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L1741) | 逐 run 样式 |
| ui | `ParagraphStyle` | [`engine/src/flutter/lib/ui/text.dart:2036`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L2036) | 段落样式 + _encoded |
| ui | `StrutStyle` | [`engine/src/flutter/lib/ui/text.dart:2297`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L2297) | 编码成 ByteData |
| ui | `TextHeightBehavior` | [`engine/src/flutter/lib/ui/text.dart:1487`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L1487) | 首末行留白策略 |
| ui | `FontWeight` | [`engine/src/flutter/lib/ui/text.dart:62`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L62) | 100..900 常量 |
| ui | `LineMetrics` | [`engine/src/flutter/lib/ui/text.dart:2913`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L2913) | 行度量数据结构 |
| ui | `drawParagraph` | [`engine/src/flutter/lib/ui/painting.dart:8251`](../../../flutter/engine/src/flutter/lib/ui/painting.dart#L8251) | Canvas 侧入口，转调 _paint |
| ui | `FFI_FUNCTION_LIST` | [`engine/src/flutter/lib/ui/dart_ui.cc:69`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L69) | 静态函数 @Native 注册表 |
| ui | `FFI_METHOD_LIST` | [`engine/src/flutter/lib/ui/dart_ui.cc:146`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L146) | 实例方法 @Native 注册表 |
| ui | `InitDispatcherMap` | [`engine/src/flutter/lib/ui/dart_ui.cc:343`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L343) | 填充 g_function_dispatchers |
| ui | `ResolveFfiNativeFunction` | [`engine/src/flutter/lib/ui/dart_ui.cc:337`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L337) | 按符号名查函数指针 |

### 4.3 引擎 C++ 侧（lib/ui/text → txt → skia → impeller）

| 侧 | 符号 | 位置 | 说明 |
| --- | --- | --- | --- |
| 引擎 | `ParagraphBuilder` | [`engine/src/flutter/lib/ui/text/paragraph_builder.h:20`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.h#L20) | RefCountedDartWrappable |
| 引擎 | `ParagraphBuilder::Create` | [`engine/src/flutter/lib/ui/text/paragraph_builder.cc:158`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L158) | 分配并 AssociateWithDartWrapper |
| 引擎 | `ParagraphBuilder::ParagraphBuilder` | [`engine/src/flutter/lib/ui/text/paragraph_builder.cc:232`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L232) | bitmask 解码成 txt::ParagraphStyle |
| 引擎 | `decodeStrut` | [`engine/src/flutter/lib/ui/text/paragraph_builder.cc:176`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L176) | ByteData → strut 字段 |
| 引擎 | `ParagraphBuilder::pushStyle` | [`engine/src/flutter/lib/ui/text/paragraph_builder.cc:385`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L385) | 解码 run 级样式 |
| 引擎 | `ParagraphBuilder::pop` | [`engine/src/flutter/lib/ui/text/paragraph_builder.cc:513`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L513) | 转发 |
| 引擎 | `ParagraphBuilder::addPlaceholder` | [`engine/src/flutter/lib/ui/text/paragraph_builder.cc:537`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L537) | 构造 txt::PlaceholderRun |
| 引擎 | `ParagraphBuilder::build` | [`engine/src/flutter/lib/ui/text/paragraph_builder.cc:549`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L549) | 取 Build() 结果并 reset builder |
| 引擎 | `class Paragraph` | [`engine/src/flutter/lib/ui/text/paragraph.h:15`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.h#L15) | ui 层 Paragraph 封装 |
| 引擎 | `Paragraph::Paragraph` | [`engine/src/flutter/lib/ui/text/paragraph.cc:24`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L24) | 持有 txt::Paragraph |
| 引擎 | `Paragraph::layout` | [`engine/src/flutter/lib/ui/text/paragraph.cc:61`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L61) | 转调 m_paragraph_->Layout |
| 引擎 | `Paragraph::paint` | [`engine/src/flutter/lib/ui/text/paragraph.cc:65`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L65) | 取 canvas->builder() 后转调 |
| 引擎 | `Paragraph::computeLineMetrics` | [`engine/src/flutter/lib/ui/text/paragraph.cc:187`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L187) | 编码成 Float64List |
| 引擎 | `Paragraph::dispose` | [`engine/src/flutter/lib/ui/text/paragraph.cc:251`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L251) | reset + ClearDartWrapper |
| 引擎 | `class FontCollection` | [`engine/src/flutter/lib/ui/text/font_collection.h:19`](../../../flutter/engine/src/flutter/lib/ui/text/font_collection.h#L19) | ui 层字体集合 |
| 引擎 | `FontCollection::LoadFontFromList` | [`engine/src/flutter/lib/ui/text/font_collection.cc:156`](../../../flutter/engine/src/flutter/lib/ui/text/font_collection.cc#L156) | 运行时注册字体 |
| 引擎 | `ParagraphBuilder` | [`engine/src/flutter/txt/src/txt/paragraph_builder.h:20`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.h#L20) | txt 接口层（无 Build 实现） |
| 引擎 | `Build` | [`engine/src/flutter/txt/src/txt/paragraph_builder.h:69`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.h#L69) | 纯虚 `Build() = 0`，**非出口** |
| 引擎 | `CreateSkiaBuilder` | [`engine/src/flutter/txt/src/txt/paragraph_builder.cc:19`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.cc#L19) | 唯一函数，转发到 Skia 实现 |
| 引擎 | `ParagraphBuilderSkia` | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.h:20`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.h#L20) | txt 的唯一实现 |
| 引擎 | `ParagraphBuilderSkia::ParagraphBuilderSkia` | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:35`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L35) | skt::ParagraphBuilder::make |
| 引擎 | `ParagraphBuilderSkia::PushStyle` | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:47`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L47) | TxtToSkia + pushStyle |
| 引擎 | `ParagraphBuilderSkia::AddText` | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:61`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L61) | UTF-16 转发 |
| 引擎 | `ParagraphBuilderSkia::AddPlaceholder` | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:70`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L70) | txt::PlaceholderRun → skt::PlaceholderStyle |
| 引擎 | `ParagraphBuilderSkia::Build` | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82) | **本篇出口锚点** |
| 引擎 | `TxtToSkia` | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:93`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L93) | 段落样式全量翻译 |
| 引擎 | `SkUnicodes` | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:42`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L42) | ICU 注入点（bidi/簇切分入口） |
| 引擎 | `turnHintingOff` | [`engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:139`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L139) | 关闭 hinting 保证跨端一致 |
| 引擎 | `ParagraphSkia` | [`engine/src/flutter/txt/src/skia/paragraph_skia.h:17`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.h#L17) | 持有 skt::Paragraph |
| 引擎 | `ParagraphSkia::ParagraphSkia` | [`engine/src/flutter/txt/src/skia/paragraph_skia.cc:209`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L209) | 注入 dl_paints 与 impeller_enabled |
| 引擎 | `ParagraphSkia::Layout` | [`engine/src/flutter/txt/src/skia/paragraph_skia.cc:294`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L294) | 清 line_metrics 后 paragraph_->layout |
| 引擎 | `ParagraphSkia::Paint` | [`engine/src/flutter/txt/src/skia/paragraph_skia.cc:300`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L300) | 构造 painter 后 paragraph_->paint |
| 引擎 | `ParagraphSkia::GetLineMetrics` | [`engine/src/flutter/txt/src/skia/paragraph_skia.cc:228`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L228) | skt::LineMetrics → txt::LineMetrics |
| 引擎 | `DisplayListParagraphPainter` | [`engine/src/flutter/txt/src/skia/paragraph_skia.cc:36`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L36) | skt::ParagraphPainter 的实现 |
| 引擎 | `drawTextBlob` | [`engine/src/flutter/txt/src/skia/paragraph_skia.cc:62`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L62) | Skia 回调 Flutter，绘制反转点 |
| 引擎 | `class Paragraph` | [`engine/src/flutter/txt/src/txt/paragraph.h:22`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph.h#L22) | txt 抽象基类 |
| 引擎 | `class ParagraphStyle` | [`engine/src/flutter/txt/src/txt/paragraph_style.h:61`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_style.h#L61) | ellipsis/strut/text_height_behavior 字段 |
| 引擎 | `ParagraphStyle::GetTextStyle` | [`engine/src/flutter/txt/src/txt/paragraph_style.cc:11`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_style.cc#L11) | 段落样式降级为 run 样式 |
| 引擎 | `class TextStyle` | [`engine/src/flutter/txt/src/txt/text_style.h:24`](../../../flutter/engine/src/flutter/txt/src/txt/text_style.h#L24) | run 样式 |
| 引擎 | `class FontFeatures` | [`engine/src/flutter/txt/src/txt/font_features.h:16`](../../../flutter/engine/src/flutter/txt/src/txt/font_features.h#L16) | OpenType feature 集合 |
| 引擎 | `class PlaceholderRun` | [`engine/src/flutter/txt/src/txt/placeholder_run.h:47`](../../../flutter/engine/src/flutter/txt/src/txt/placeholder_run.h#L47) | inline widget 占位 |
| 引擎 | `PlaceholderRun::PlaceholderRun` | [`engine/src/flutter/txt/src/txt/placeholder_run.cc:11`](../../../flutter/engine/src/flutter/txt/src/txt/placeholder_run.cc#L11) | 五参数构造 |
| 引擎 | `class FontCollection` | [`engine/src/flutter/txt/src/txt/font_collection.h:24`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.h#L24) | 四个 SkFontMgr |
| 引擎 | `FontCollection::SetupDefaultFontManager` | [`engine/src/flutter/txt/src/txt/font_collection.cc:34`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.cc#L34) | 设系统 manager 并清 skt 缓存 |
| 引擎 | `GetFontManagerOrder` | [`engine/src/flutter/txt/src/txt/font_collection.cc:81`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.cc#L81) | dynamic → asset → test → default |
| 引擎 | `FontCollection::DisableFontFallback` | [`engine/src/flutter/txt/src/txt/font_collection.cc:99`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.cc#L99) | 测试态关回退 |
| 引擎 | `FontCollection::CreateSktFontCollection` | [`engine/src/flutter/txt/src/txt/font_collection.cc:112`](../../../flutter/engine/src/flutter/txt/src/txt/font_collection.cc#L112) | 装配 skt FontCollection |
| 引擎 | `GetDefaultFontFamilies` | [`engine/src/flutter/txt/src/txt/platform_android.cc:18`](../../../flutter/engine/src/flutter/txt/src/txt/platform_android.cc#L18) | Android 默认家族 `sans-serif` |
| 引擎 | `GetDefaultFontManager` | [`engine/src/flutter/txt/src/txt/platform_android.cc:22`](../../../flutter/engine/src/flutter/txt/src/txt/platform_android.cc#L22) | SkFontMgr_New_Android |
| 引擎 | `RegisterTypeface` | [`engine/src/flutter/txt/src/txt/typeface_font_asset_provider.cc:37`](../../../flutter/engine/src/flutter/txt/src/txt/typeface_font_asset_provider.cc#L37) | 运行时字体进 dynamic manager |
| 引擎 | `class FontAssetProvider` | [`engine/src/flutter/txt/src/txt/font_asset_provider.h:14`](../../../flutter/engine/src/flutter/txt/src/txt/font_asset_provider.h#L14) | 家族名枚举接口 |
| 引擎 | `class AssetFontManager` | [`engine/src/flutter/txt/src/txt/asset_font_manager.h:19`](../../../flutter/engine/src/flutter/txt/src/txt/asset_font_manager.h#L19) | 打包字体的 SkFontMgr |
| 引擎 | `onMatchFamilyStyleCharacter` | [`engine/src/flutter/txt/src/txt/asset_font_manager.cc:53`](../../../flutter/engine/src/flutter/txt/src/txt/asset_font_manager.cc#L53) | 返回 nullptr，不参与逐字符回退 |
| 引擎 | `Engine::SetupDefaultFontManager` | [`engine/src/flutter/shell/common/engine.cc:150`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L150) | 引擎启动时装配 |
| 引擎 | `Engine::GetFontCollection` | [`engine/src/flutter/shell/common/engine.cc:587`](../../../flutter/engine/src/flutter/shell/common/engine.cc#L587) | paragraph_builder 取用的实现 |
| 引擎 | `GetFontCollection` | [`engine/src/flutter/lib/ui/window/platform_configuration.h:142`](../../../flutter/engine/src/flutter/lib/ui/window/platform_configuration.h#L142) | 纯虚声明 |
| 引擎 | `PrefetchDefaultFontManager` | [`engine/src/flutter/shell/platform/android/flutter_main.cc:238`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L238) | 启动期预热 SkFontMgr |
| 引擎 | `nativePrefetchDefaultFontManager` | [`engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java:173`](../../../flutter/engine/src/flutter/shell/platform/android/io/flutter/embedding/engine/FlutterJNI.java#L173) | Java 侧 native 声明 |
| 引擎 | `MakeTextFrameFromTextBlobSkia` | [`engine/src/flutter/impeller/typographer/backends/skia/text_frame_skia.cc:45`](../../../flutter/engine/src/flutter/impeller/typographer/backends/skia/text_frame_skia.cc#L45) | SkTextBlob → impeller::TextFrame |
| 引擎 | `TextFrame` | [`engine/src/flutter/impeller/typographer/text_frame.h:27`](../../../flutter/engine/src/flutter/impeller/typographer/text_frame.h#L27) | TextRun 集合 + HasColor |
| 引擎 | `TextRun` | [`engine/src/flutter/impeller/typographer/text_run.h:20`](../../../flutter/engine/src/flutter/impeller/typographer/text_run.h#L20) | 同字体同尺寸的 glyph 段 |
| 引擎 | `Font` | [`engine/src/flutter/impeller/typographer/font.h:36`](../../../flutter/engine/src/flutter/impeller/typographer/font.h#L36) | typographer 的字体标识 |
| 引擎 | `Typeface` | [`engine/src/flutter/impeller/typographer/typeface.h:18`](../../../flutter/engine/src/flutter/impeller/typographer/typeface.h#L18) | typographer 的 typeface 标识 |
| 引擎 | `GlyphAtlas` | [`engine/src/flutter/impeller/typographer/glyph_atlas.h:37`](../../../flutter/engine/src/flutter/impeller/typographer/glyph_atlas.h#L37) | 字形位图地图集 |
| 引擎 | `AddTextFrame` | [`engine/src/flutter/impeller/typographer/lazy_glyph_atlas.h:23`](../../../flutter/engine/src/flutter/impeller/typographer/lazy_glyph_atlas.h#L23) | 提前把 glyph 推进 atlas |
| 引擎 | `TypographerContext` | [`engine/src/flutter/impeller/typographer/typographer_context.h:38`](../../../flutter/engine/src/flutter/impeller/typographer/typographer_context.h#L38) | atlas 创建工厂 |
| 引擎 | `DlDispatcherBase::drawText` | [`engine/src/flutter/impeller/display_list/dl_dispatcher.cc:852`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L852) | 直接绘制 pass |
| 引擎 | `FirstPassDispatcher::drawText` | [`engine/src/flutter/impeller/display_list/dl_dispatcher.cc:1159`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L1159) | 覆盖 pass，登记 glyph |
| 引擎 | `Canvas::DrawTextFrame` | [`engine/src/flutter/impeller/display_list/canvas.cc:2267`](../../../flutter/engine/src/flutter/impeller/display_list/canvas.cc#L2267) | Impeller canvas 的文本 op |
| 引擎 | `DlTextSkia` | [`engine/src/flutter/display_list/dl_text_skia.h:13`](../../../flutter/engine/src/flutter/display_list/dl_text_skia.h#L13) | 包装 SkTextBlob |
| 引擎 | `DlTextImpeller` | [`engine/src/flutter/impeller/display_list/dl_text_impeller.h:14`](../../../flutter/engine/src/flutter/impeller/display_list/dl_text_impeller.h#L14) | 包装 impeller::TextFrame |

---

## 5. Dart ↔ C++ 边界（本篇核心）

### 5.1 每一跳的符号与行号

| # | 跳 | Dart / 调用方 | 符号与行号 | C++ / 被调方 |
| --- | --- | --- | --- | --- |
| 1 | 建 builder | `TextPainter._createParagraph` | `ParagraphBuilder(ParagraphStyle)` — [`lib/ui/text.dart:3514`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3514)（工厂）→ `_NativeParagraphBuilder` [`lib/ui/text.dart:3605`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3605)（构造） | `@Native 'ParagraphBuilder::Create'` 声明 [`lib/ui/text.dart:3639`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3639) → `flutter::ParagraphBuilder::Create` [`lib/ui/text/paragraph_builder.cc:158`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L158) |
| 2 | 注册解析 | 运行时 | `ResolveFfiNativeFunction` [`lib/ui/dart_ui.cc:337`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L337)（body 338） | 查 `g_function_dispatchers`（`InitDispatcherMap` [`dart_ui.cc:343`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L343) 填充）；`ParagraphBuilder::Create` 条目在 [`dart_ui.cc:78`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L78)，`ParagraphBuilder::build` 在 [`dart_ui.cc:224`](../../../flutter/engine/src/flutter/lib/ui/dart_ui.cc#L224) |
| 3 | 解码样式 | 已编码的 `Int32List` | `ParagraphStyle._encoded` | `ParagraphBuilder::ParagraphBuilder` [`paragraph_builder.cc:232`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L232)（bitmask 解码，ellipsis 在 301、text_height_behavior 在 281、strut 在 296→`decodeStrut` 176） |
| 4 | 建 Skia builder | — | — | `CreateSkiaBuilder` [`txt/src/txt/paragraph_builder.cc:19`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.cc#L19) → `ParagraphBuilderSkia::ParagraphBuilderSkia` [`txt/src/skia/paragraph_builder_skia.cc:35`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L35) → `skt::ParagraphBuilder::make(...)`（**Skia 内，不可见**） |
| 5 | 塞样式与文本 | `TextSpan.build` [`text_span.dart:286`](../../../flutter/packages/flutter/lib/src/painting/text_span.dart#L286) / `WidgetSpan.build` [`widget_span.dart:157`](../../../flutter/packages/flutter/lib/src/widgets/widget_span.dart#L157) | `pushStyle` [`lib/ui/text.dart:3663`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3663)、`addText` [`lib/ui/text.dart:3771`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3771)、`addPlaceholder` [`lib/ui/text.dart:3811`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3811) 区 | `ParagraphBuilder::pushStyle` [`paragraph_builder.cc:385`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L385)、`addPlaceholder` [`paragraph_builder.cc:537`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L537) → `ParagraphBuilderSkia::PushStyle` [`paragraph_builder_skia.cc:47`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L47) / `AddText` `:61` / `AddPlaceholder` `:70` |
| 6 | 收口 Build | `ParagraphBuilder.build` [`lib/ui/text.dart:3823`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3823) | `@Native 'ParagraphBuilder::build'` [`lib/ui/text.dart:3829`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3829) | `ParagraphBuilder::build` [`paragraph_builder.cc:549`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L549) → **`ParagraphBuilderSkia::Build` [`paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82)** → `builder_->Build()`（第 83 行，**进入 Skia**） |
| 7 | 布局 | `TextPainter.layout` [`text_painter.dart:1268`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1268) | `Paragraph.layout(ParagraphConstraints)` [`lib/ui/text.dart:3276`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3276) | `@Native 'Paragraph::layout'` [`lib/ui/text.dart:3284`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3284) → `Paragraph::layout` [`paragraph.cc:61`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L61) → `ParagraphSkia::Layout` [`paragraph_skia.cc:294`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L294) → `paragraph_->layout(width)`（第 297 行，**shaping/断行在 Skia 内发生**） |
| 8 | 绘制 | `TextPainter.paint` [`text_painter.dart:1369`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1369) → `canvas.drawParagraph` [`text_painter.dart:1405`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1405) | `Canvas.drawParagraph` [`lib/ui/painting.dart:8251`](../../../flutter/engine/src/flutter/lib/ui/painting.dart#L8251) → `_paint` [`lib/ui/text.dart:3399`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3399) | `@Native 'Paragraph::paint'` → `Paragraph::paint` [`paragraph.cc:65`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L65) → `ParagraphSkia::Paint` [`paragraph_skia.cc:300`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L300) → `paragraph_->paint(&painter, x, y)`（第 302 行） → **Skia 回调 `drawTextBlob` [`paragraph_skia.cc:62`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L62)** → `DrawText(DlTextSkia/DlTextImpeller)` |
| 9 | 度量 | `TextPainter.computeLineMetrics` [`text_painter.dart:1841`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1841) | `Paragraph.computeLineMetrics` [`lib/ui/text.dart:3403`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3403) | `@Native 'Paragraph::computeLineMetrics'` [`lib/ui/text.dart:3424`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3424) → `Paragraph::computeLineMetrics` [`paragraph.cc:187`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L187) → `ParagraphSkia::GetLineMetrics` [`paragraph_skia.cc:228`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L228) |
| 10 | 释放 | `TextPainter.dispose` [`text_painter.dart:1864`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1864) / `markNeedsLayout` `:810` | `Paragraph.dispose` [`lib/ui/text.dart:3446`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3446) | `@Native 'Paragraph::dispose'` [`lib/ui/text.dart:3457`](../../../flutter/engine/src/flutter/lib/ui/text.dart#L3457) → `Paragraph::dispose` [`paragraph.cc:251`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L251) |

### 5.2 shaping 的执行者到底是谁

**结论：Flutter 不做 shaping。** 证据链是完整的：

1. `txt/src/txt/` 全目录中与文本算法相关的只有**类型定义与转发**。`txt/src/txt/paragraph_builder.cc` 全文 27 行，只有一个函数 `CreateSkiaBuilder`，返回 `std::make_unique<ParagraphBuilderSkia>(...)`——没有一行涉及字符处理。
2. [`txt/src/txt/paragraph_builder.h:69`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph_builder.h#L69) 的 `virtual std::unique_ptr<Paragraph> Build() = 0;` 是**纯虚**，`paragraph_builder.cc` 里没有 `Build` 实现，唯一实现在 `ParagraphBuilderSkia::Build`（[`paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82)）。
3. 在 `txt/src/`、`lib/ui/text/` 全目录 grep `harfbuzz`、`hb_shape`、`SkShaper` 均零命中；只有 [`txt/src/txt/paragraph.h:21`](../../../flutter/engine/src/flutter/txt/src/txt/paragraph.h#L21) 的一句注释「Skia's SkShaper/SkParagraph text layout module」。
4. `ParagraphSkia::Layout`（[`paragraph_skia.cc:294`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L294)）与 `ParagraphSkia::Paint`（同文件 300）对 `skt::Paragraph` 只调 `layout(width)` 与 `paint(&painter, x, y)`，没有任何自研断行或字形定位代码。

所以执行者按层次是：**Skia 的 skparagraph 模块（内部是 SkShaper → HarfBuzz 做 shaping、SkUnicode/ICU 做 bidi 与字形簇、SkFontMgr 做字体匹配）**。Impeller **不**参与 shaping——`MakeTextFrameFromTextBlobSkia`（[`text_frame_skia.cc:45`](../../../flutter/engine/src/flutter/impeller/typographer/backends/skia/text_frame_skia.cc#L45)）是**从 SkTextBlob 反推** `TextFrame`，即 Impeller 消费的是 Skia 的 shaping 结果。

### 5.3 「Skia 内部不可见」的边界画在哪一行

边界不是一条线，而是**三段**，因为控制权在 layout 与 paint 之间来回切换：

| 阶段 | 边界前最后一行（可见） | 边界（进入 Skia） | 控制权回到 Flutter 的第一行（可见） |
| --- | --- | --- | --- |
| 建 builder | `TxtToSkia` 返回 `skt::ParagraphStyle`（[`paragraph_builder_skia.cc:147`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L147) 的 `return skia;`） | `skt::ParagraphBuilder::make(...)` 调用（[`paragraph_builder_skia.cc:40`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L40)） | 构造完成，`ParagraphBuilderSkia` 对象可继续 `PushStyle/AddText` |
| 收口 Build | `ParagraphBuilderSkia::Build` 第 82 行函数头 | `builder_->Build()`（[`paragraph_builder_skia.cc:83`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L83)） | `ParagraphSkia::ParagraphSkia`（[`paragraph_skia.cc:209`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L209)）拿到 `std::unique_ptr<skt::Paragraph>` |
| 布局（shaping 发生处） | `ParagraphSkia::Layout` 第 294 行函数头 | `paragraph_->layout(width)`（[`paragraph_skia.cc:297`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L297)） | `ParagraphSkia::GetHeight/GetMaxWidth/GetLineMetrics`（220 / 216 / 228 行）读结果 |
| 绘制（逐 run 回调） | `ParagraphSkia::Paint` 第 300 行函数头 | `paragraph_->paint(&painter, x, y)`（[`paragraph_skia.cc:302`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L302)） | `DisplayListParagraphPainter::drawTextBlob`（[`paragraph_skia.cc:62`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L62)） |

**最精确的答案是 [`paragraph_skia.cc:297`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L297)**：字形序列（shaping 的产物）就在这一行调用内部产生；`paragraph_->layout(width)` 返回之后，`SkTextBlob` 才在 paint 阶段通过回调浮出水面。任何关于「HarfBuzz 如何选字形、如何做 kerning/ligature、如何切分 bidi 段」的结论都必须止步于此——本树 `engine/src/flutter/skia/` 只有 7 个文件（1 个 `BUILD.gn`、1 个 `flutter_defines.gni`、5 个 `modules/*/BUILD.gn`），Skia 源码由 DEPS 的 `skia_revision=4d643caa4c109538b41e5ff54c5af25d0aef0164` 拉取，未落盘。

### 5.4 必须回答的三个问题

**Q1：文本尺寸是在哪一步算出来的？为什么 `Text` 的布局需要「测量 + 绘制」两段？**

尺寸的**数值来源**是 `ParagraphSkia::GetHeight` / `GetMaxWidth`（[`paragraph_skia.cc:220`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L220) / `216`），本质是 `SkScalarToDouble(paragraph_->getHeight())`——即由 Skia 的 `layout()` 算出。框架侧读取点是 `TextPainter.size`（[`text_painter.dart:1215`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1215)，读 `_layoutCache.layout` 的缓存值），最终 `RenderParagraph` 在 [`paragraph.dart:985`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L985) 取 `textSize`、`986` 做 `constraints.constrain(textSize)` 得到 `size`。

两段式的原因有三层：
1. **`ui.Paragraph` 不可变**：`layout()` 之前必须把所有 `pushStyle/addText/addPlaceholder` 做完、`build()` 出 Paragraph；而 `build()` 之后 builder 就失效（[`paragraph_builder.cc:551`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L551) 的 `m_paragraph_builder_.reset()`）。所以「先量后画」是 API 强制的，不是 Flutter 的选择。
2. **paint 可能需要不同的 Paragraph 实例**：`TextPainter.paint` 里 `_rebuildParagraphForPaint` 为真时会重建 Paragraph 并重新 layout（[`text_painter.dart:1390-1396`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1390-L1396)）。因为「只改颜色」也要求重建，measure 阶段的那个 Paragraph 与 paint 阶段的可能不同一个对象。
3. **measure 可以完全不 paint**：`TextPainter` 支持「只测量不绘制」（例如 `computeDryLayout`、intrinsic 计算），`layout` 的注释明确说「the user could be measuring the text layout so `paint` will never be called」。把两段拆开，才允许一个 Paragraph 只服务测量。

**Q2：Flutter 自己做 shaping 吗？如果不是，边界在哪一行代码？**

不做，见 5.2。边界见 5.3：shaping 发生在 [`paragraph_skia.cc:297`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L297) 的 `paragraph_->layout(width)` 内部；`ParagraphBuilderSkia::Build`（[`paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82)）的第 83 行 `builder_->Build()` 是「交出 builder」的那一跳，但真正产出字形序列的是随后的 `layout()`。

**Q3：`Paragraph` 与 `TextPainter` 的生命周期谁管？缓存失效发生在什么时候？**

- **`TextPainter` 由 `RenderParagraph` 拥有**：`_textPainter` 是 `final` 字段（[`paragraph.dart:391`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L391)），在构造函数里创建（[`paragraph.dart:368`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L368)），在 `RenderParagraph.dispose`（[`paragraph.dart:567`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L567)）里 `_textPainter.dispose()`。
- **`ui.Paragraph` 由 `TextPainter` 拥有**：引用路径是 `_layoutCache.paragraph`，其中 `_layoutCache` 是 `_TextPainterLayoutCacheWithOffset?`（[`text_painter.dart:774`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L774)）。`TextPainter.markNeedsLayout`（[`text_painter.dart:810`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L810)）先 `_layoutCache?.paragraph.dispose()` 再置 null；`TextPainter.dispose`（[`text_painter.dart:1864`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1864)）同样 dispose paragraph 并清 `_text`。
- **C++ 侧 `Paragraph`（`flutter::Paragraph` / `txt::Paragraph` / `skt::Paragraph`）跟着 Dart 的 dispose 走**：`@Native 'Paragraph::dispose'` → `Paragraph::dispose`（[`paragraph.cc:251`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph.cc#L251)）→ `m_paragraph_.reset()`，`skt::Paragraph` 由 `unique_ptr` 析构。

**缓存失效的四个触发点**：
1. **`span` 变化**：`RenderParagraph.text` setter（[`paragraph.dart:423`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L423)）用 `compareTo` 分级——`RenderComparison.layout` → `markNeedsLayout()`（走到 `TextPainter` 的 `markNeedsLayout`，paragraph 被 dispose）；`RenderComparison.paint` → 只标记 `_rebuildParagraphForPaint = true`（[`text_painter.dart:783`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L783)），layout 缓存保留，paint 时才重建。
2. **样式属性直接改动**：`RenderParagraph` 的每个 setter（`textAlign` [`paragraph.dart:582`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L582)、`textScaler` `:668`、`maxLines` `:704`、`ellipsis` `:634` 等）都显式调 `markNeedsLayout()`，并顺带清 `_overflowShader`。
3. **系统字体变化**：`systemFontsDidChange`（[`paragraph.dart:900`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L900)）→ `_textPainter.markNeedsLayout()`。
4. **宽度变化**：不 dispose，而是 `_resizeToFit`（[`text_painter.dart:472`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L472)）判定是否需要重新 layout；同宽度直接复用。

---

## 6. 与其他流程的衔接

### 6.1 `H-ENGINE-TO-TEXT`（peer: FLOW-04，direction: in）

- **from**：FLOW-04 的出口——Dart `ParagraphBuilder.build` 经 `@Native 'ParagraphBuilder::build'` 命中 C++ `ParagraphBuilder::build`（[`engine/src/flutter/lib/ui/text/paragraph_builder.cc:549`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L549)），此时 `ParagraphStyle`、`TextStyle`、placeholder 已全部落到 `txt` 层。
- **to**：[`ParagraphBuilderSkia::Build @ engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc:82`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_builder_skia.cc#L82)（实测行号 82）。
- **交接内容**：`m_paragraph_builder_->Build()` 交出 `std::unique_ptr<txt::Paragraph>`，`dl_paints_` 与 `impeller_enabled_` 在本行一起被注入 `ParagraphSkia`。**FLOW-09 从这一端接手字形选择、shaping、行布局与最终绘制**。本篇在此之后补上了 `ParagraphSkia::Layout`（[`paragraph_skia.cc:294`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L294)）与 `ParagraphSkia::Paint`（[`paragraph_skia.cc:300`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L300)）两跳，并把 shaping 归因到 Skia。

### 6.2 `H-RENDER-TO-TEXT`（peer: FLOW-06，direction: in）

- **from**：FLOW-06 的 `flushLayout` / `flushPaint` 把被标脏的 `RenderParagraph` 推到 `performLayout` / `paint`，其期望产物是一条（或数条）文本绘制指令落进 `PictureLayer` 的 `DisplayList`。
- **to**：[`RenderParagraph @ packages/flutter/lib/src/rendering/paragraph.dart:329`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L329)（实测行号 329）。
- **交接内容**：FLOW-06 只负责「什么时候调」，`RenderParagraph.performLayout`（[`paragraph.dart:972`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L972)）与 `RenderParagraph.paint`（[`paragraph.dart:1046`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L1046)）决定「调什么」。两者的契约点是：`paint` 结尾的 `_textPainter.paint(context.canvas, offset)`（[`paragraph.dart:1089`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L1089)）必须已经录入了可回放的 display list op；在 Skia 后端是 `DrawTextOp`（持有 `SkTextBlob`，`DlTextSkia`），在 Impeller 后端是 `DrawTextOp`（持有 `TextFrame`，`DlTextImpeller`），最终由 `DlDispatcherBase::drawText`（[`dl_dispatcher.cc:852`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L852)）或 `FirstPassDispatcher::drawText`（[`dl_dispatcher.cc:1159`](../../../flutter/engine/src/flutter/impeller/display_list/dl_dispatcher.cc#L1159)）消费。**跨后端一致性的责任在本篇，不在 FLOW-06**。

---

## 7. open_questions

1. `TextPainter.layout` 在 `maxWidth` 无限且 `minWidth` 有限时会 layout 两次（[`text_painter.dart:1312`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1312) 首次、`:1323` 用 `maxIntrinsicLineExtent` 二次），注释（`:1319` "line breaking is relatively cheap as compared to shaping"）称断行相对 shaping 便宜；但第二次 layout 是否真的只做断行而不重跑 shaping，取决于 Skia 是否缓存 shaped runs，本树无法确认。
2. `_layoutTemplate`（[`text_painter.dart:1150`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L1150) 的 `_createLayoutTemplate` 创建）用一个空格建 Paragraph 来算 `preferredLineHeight`，它在 `text` 的 style 变化时被 dispose（[`text_painter.dart:837`](../../../flutter/packages/flutter/lib/src/painting/text_painter.dart#L837)）；但 `systemFontsDidChange`（[`paragraph.dart:900`](../../../flutter/packages/flutter/lib/src/rendering/paragraph.dart#L900)）走的是 `markNeedsLayout` 而非清 `_layoutTemplate`，模板是否会因字体回退变化而陈旧，未见断言。
3. `RenderParagraph` 的各个样式 setter 都各自调 `markNeedsLayout()`，而 `text` setter 走 `compareTo` 分级。当只有 `fontFamilyFallback` 或 `fontFeatures` 变化时 `compareTo` 返回哪一级（`paint` 还是 `layout`），本篇未逐 case 核对 `TextSpan.compareTo`（[`text_span.dart:481`](../../../flutter/packages/flutter/lib/src/painting/text_span.dart#L481)）的完整分支。
4. `ParagraphBuilder::build` 之后 `m_paragraph_builder_.reset()`（[`paragraph_builder.cc:551`](../../../flutter/engine/src/flutter/lib/ui/text/paragraph_builder.cc#L551)），且 `ClearDartWrapper()` 被调用；但 Dart 侧 `_NativeParagraphBuilder` 仍是一个可调用对象，对同一 builder 再次 `build()` 的行为只有「wrapper 已清」兜底，语义未在 Dart 文档中写明。
5. `DisplayListParagraphPainter::drawTextBlob` 的 Impeller 分支先用 `ShouldRenderAsPath(paint)` 判定，再退化到 `skt::Paragraph::GetPath(blob)`；注释称「path 为空即 emoji，应原样绘制」（[`paragraph_skia.cc:78`](../../../flutter/engine/src/flutter/txt/src/skia/paragraph_skia.cc#L78) 附近），但「COLR 字体同时可描边」这类反例是否存在，本树无法验证。
6. Impeller 的 `TextFrame` 由 `MakeTextFrameFromTextBlobSkia`（[`text_frame_skia.cc:45`](../../../flutter/engine/src/flutter/impeller/typographer/backends/skia/text_frame_skia.cc#L45)）从 `SkTextBlob` 反推，即 Impeller 文本仍以 Skia 的 shaping 结果为输入。这条「反推」链路的测试覆盖情况（是否有 golden 保证 TextRun 切分与 SkTextBlob run 一一对应）未核实。
7. 任务书提到的 `lib/ui/text.dart` 的 `FontFallbackManager` 与 `shell/platform/android/` 下的 `FontRegistry` 在本树均**未定位到**：`FontFallbackManager` 只存在于 [`engine/src/flutter/lib/web_ui/lib/src/engine/font_fallbacks.dart:18`](../../../flutter/engine/src/flutter/lib/web_ui/lib/src/engine/font_fallbacks.dart#L18)（web 引擎专用），Android 侧实际是 `txt::GetDefaultFontManager` + `SkFontMgr_New_Android`（[`platform_android.cc:22`](../../../flutter/engine/src/flutter/txt/src/txt/platform_android.cc#L22)）与 `PrefetchDefaultFontManager`（[`flutter_main.cc:238`](../../../flutter/engine/src/flutter/shell/platform/android/flutter_main.cc#L238)）。这属于任务书路径假设与实际源码的偏差，非本树缺失。
