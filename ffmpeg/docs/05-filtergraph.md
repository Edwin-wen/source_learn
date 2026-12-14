---
doc_id: 05-filtergraph
title: libavfilter 滤镜图框架：对象模型、格式协商、激活调度与拉取模型
owner: filter
status: done
confidence: high
generated_at: 2026-12-14
---

# libavfilter 滤镜图框架

## 1. 一句话定位

讲清滤镜图这层胶水：`AVFilter`（工厂）→ `AVFilterContext`（实例）→ `AVFilterLink`（边）→ `AVFilterGraph`（图）怎么建；`"scale=1280:720,fps=30"` 怎么被拆成图；`avfilter_graph_config()` 怎么靠
`query_formats()` 往复协商把 link 的 format/尺寸定死；以及运行时**谁决定调用顺序**——`ready` 优先级 + `ff_filter_graph_run_once()` + `activate()`/`request_frame()` 的递归传播。

**不讲**：具体滤镜算法（swscale/swr 用法）、`framesync.c` 多输入同步、hwframe 协商、`framequeue.c` 扩容。只在交界接口点名，细节归 06 篇。

---

## 2. 主时序图

```mermaid
sequenceDiagram
    autonumber
    participant App as 应用
    participant G as AVFilterGraph
    participant P as graphparser.c
    participant C as AVFilterContext
    participant R as run_once
    participant SNK as buffersink

    App->>G: avfilter_graph_alloc()
    App->>P: avfilter_graph_parse2(g, "scale=1280:720,fps=30", &in, &out)
    P->>P: segment_parse → chain_parse → filter_parse
    Note over P: 纯文本 → AVFilterGraphSegment，还没建滤镜
    P->>G: avfilter_graph_segment_apply()
    G->>C: alloc_filter() + init_dict()（跑 filter->init）
    G->>G: avfilter_link()（建边，format = -1）
    P-->>App: 未接线的 inputs/outputs
    App->>G: avfilter_graph_config(g, NULL)
    G->>C: graph_check_validity → filter_query_formats（query_func2）
    G->>G: merge 失败 → 插 scale/aresample → retry；pick_formats 写 link->format
    G->>C: graph_config_links → 递归 config_props（定 w/h/time_base）
    G->>G: graph_config_pointers（建 sink_links 堆）
    Note over App,SNK: ——— 构造期结束，以下为运行时———
    App->>App: add_frame_flags() → ff_filter_frame() 入 fifo，dst->ready=300
    App->>SNK: av_buffersink_get_frame()
    SNK->>SNK: consume_frame 空 → request_frame(inlink)，上游 ready=100
    loop 直到 sink 的 frame_count_out 变化
        SNK->>R: ff_filter_graph_run_once()
        R->>R: 线性找 ready 最大者（一次只激活一个）
        R->>C: ff_filter_activate() → activate 或 filter_activate_default
        C->>C: request_frame 递归向源要帧 / filter_frame 往后推
    end
    SNK-->>App: AVFrame
```

---

## 3. 关键数据结构

| 结构体 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `AVFilter` | [avfilter.h:221-266](../../../ffmpeg/libavfilter/avfilter.h#L221-L266) | **工厂**。`name`、静态 pad 表、`priv_class`、`flags`；`static const`，无实例状态 |
| `AVFilterContext` | [avfilter.h:279-359](../../../ffmpeg/libavfilter/avfilter.h#L279-L359) | **实例**。`filter` 回指工厂，pad 表是工厂表的 memdup，`inputs`/`outputs` 是 link 指针数组 |
| `AVFilterLink` | [avfilter.h:373-438](../../../ffmpeg/libavfilter/avfilter.h#L373-L438) | **边**。`src/dst` 侧 pad、协商结果 `format/w/h/sample_rate/ch_layout/time_base`、`incfg`/`outcfg` |
| `AVFilterFormatsConfig` | [avfilter.h:120-154](../../../ffmpeg/libavfilter/avfilter.h#L120-L154) | 一侧的**候选清单**：`formats`/`color_spaces`/`color_ranges`/`alpha_modes`/`chroma_locations`/`samplerates`/`channel_layouts` |
| `AVFilterGraph` | [avfilter.h:572-636](../../../ffmpeg/libavfilter/avfilter.h#L572-L636) | **图**。`filters[]`/`nb_filters`、`scale_sws_opts`/`aresample_swr_opts` |
| `FilterLink` | [filters.h:129-197](../../../ffmpeg/libavfilter/filters.h#L129-L197) | link 私有超集：`current_pts(_us)`、`min_samples`/`max_samples`、`frame_count_in/out`、`frame_rate` |
| `FilterLinkInternal` | [avfilter_internal.h:36-98](../../../ffmpeg/libavfilter/avfilter_internal.h#L36-L98) | 再套一层：`fifo`、`status_in/out`、`frame_wanted_out`、`frame_blocked_in`、`age_index`、`init_state`。**调度状态全在这** |
| `FFFilterContext` | [avfilter_internal.h:105-129](../../../ffmpeg/libavfilter/avfilter_internal.h#L105-L129) | 超集：`ready`（激活优先级）、`enable`、`command_queue`、`state_flags` |
| `FFFilterGraph` | [avfilter_internal.h:144-160](../../../ffmpeg/libavfilter/avfilter_internal.h#L144-L160) | 超集：`sink_links[]`、`sink_links_count`、`disable_auto_convert`、`frame_queues[]` |
| `FFFilter` | [filters.h:282-477](../../../ffmpeg/libavfilter/filters.h#L282-L477) | `AVFilter` 超集：`init`/`uninit`/`activate`/`formats_state`/`flags_internal` |
| `AVFilterFormatsMerger` | [formats.h:609-617](../../../ffmpeg/libavfilter/formats.h#L609-L617) | 一个可协商维度：`offset`（对应 cfg 字段）、`merge`/`can_merge`、`conversion_filter` |
| `AVFilterNegotiation` | [formats.h:704-707](../../../ffmpeg/libavfilter/formats.h#L704-L707) | 一个 link 的合并器表；视频 5 个、音频 3 个（[formats.c:392-460](../../../ffmpeg/libavfilter/formats.c#L392-L460)） |
| `AVFilterGraphSegment` | [avfilter.h:952-975](../../../ffmpeg/libavfilter/avfilter.h#L952-L975) | **解析中间产物**：`chains[]` → `AVFilterParams[]`，滤镜尚未实例化 |
| `AVFilterInOut` | [avfilter.h:752-764](../../../ffmpeg/libavfilter/avfilter.h#L752-L764) | 未接线端点（`filter_ctx`+`pad_idx`+`name`），`parse2` 的输出 |

三个 `*Internal` 都是**超集强转**（[avfilter_internal.h:100-103](../../../ffmpeg/libavfilter/avfilter_internal.h#L100-L103)、
[filters.h:199-202](../../../ffmpeg/libavfilter/filters.h#L199-L202)），`AVFilterLink*` 向下强转即 `FilterLinkInternal*`，不是两次分配。

---

## 4. 逐步走查

### 步骤 1–2：分配图、建单个滤镜

`avfilter_graph_alloc()`（[avfiltergraph.c:89-104](../../../ffmpeg/libavfilter/avfiltergraph.c#L89-L104)）只做三件事：`av_mallocz`（分配更大的 `FFFilterGraph`）、挂 `filtergraph_class`（让图级
`thread_type`/`scale_sws_opts` 可 `av_opt_set`）、初始化每媒体类型的 `FFFrameQueueGlobal`。返回时 `filters == NULL`——空图。

`avfilter_graph_create_filter()`（[145-165](../../../ffmpeg/libavfilter/avfiltergraph.c#L145-L165)）= `avfilter_graph_alloc_filter()`（[151](../../../ffmpeg/libavfilter/avfiltergraph.c#L151) →
[189-222](../../../ffmpeg/libavfilter/avfiltergraph.c#L189-L222)：扩 `graph->filters[]`，调 `ff_filter_alloc()`（[avfilter.c:743](../../../ffmpeg/libavfilter/avfilter.c#L743)）做 `av_mallocz`、memdup
pad 表、分配 `priv`、`av_opt_set_defaults`）+ `avfilter_init_str()`（[155](../../../ffmpeg/libavfilter/avfiltergraph.c#L155) →
[avfilter.c:1004-1030](../../../ffmpeg/libavfilter/avfilter.c#L1004-L1030)：`"1280:720"` 经 `ff_filter_opt_parse()`（[897](../../../ffmpeg/libavfilter/avfilter.c#L897)）变 `AVDictionary`，进
`avfilter_init_dict()`（[963-1002](../../../ffmpeg/libavfilter/avfilter.c#L963-L1002)）跑 `filter->init(ctx)` 并置
`AV_CLASS_STATE_INITIALIZED`（[999](../../../ffmpeg/libavfilter/avfilter.c#L999)））。**顺序**：`alloc_filter` 只分配，`init_dict` 才初始化；`avfilter_link()` 会查状态位。

### 步骤 3：文本描述怎么变成图（`avfilter_graph_parse2`）

入口 [graphparser.c:138-162](../../../ffmpeg/libavfilter/graphparser.c#L138-L162)，自己几乎不干活，交给 segment 三段式。

**(a) 只解析不建对象** — [460-513](../../../ffmpeg/libavfilter/graphparser.c#L460-L513)：`parse_sws_flags()`（[115](../../../ffmpeg/libavfilter/graphparser.c#L115)）吃掉 `"sws_flags=...;"` 前缀 →
`chain_parse()`（[403](../../../ffmpeg/libavfilter/graphparser.c#L403)）按 `,`/`;` 切链 → `filter_parse()`（[338](../../../ffmpeg/libavfilter/graphparser.c#L338)）逐段取 `[in]`
标签（[292](../../../ffmpeg/libavfilter/graphparser.c#L292)）、名字（`av_get_token(filter, "=,;[")`）、`@` 实例名（[359-367](../../../ffmpeg/libavfilter/graphparser.c#L359-L367)）、
选项（[369-382](../../../ffmpeg/libavfilter/graphparser.c#L369-L382)）、`[out]` 标签。`"scale=1280:720,fps=30"` 被切成一条 chain 里的两个 `AVFilterParams`，`p->filter` 全为 `NULL`
——**一个实例都还没建**。

**(b) 建滤镜→选项→init→连线** — [882-918](../../../ffmpeg/libavfilter/graphparser.c#L882-L918)，顺序固定为 `segment_create_filters`（[516-575](../../../ffmpeg/libavfilter/graphparser.c#L516-L575)：
`avfilter_get_by_name()` 查工厂 → `alloc_filter()`，默认名 `Parsed_<filter>_<idx>`、带 `@` 时 `<filter>@<inst>`（[548-553](../../../ffmpeg/libavfilter/graphparser.c#L548-L553)），并把图级
`scale_sws_opts` 喂给每个 `scale`（[557-565](../../../ffmpeg/libavfilter/graphparser.c#L557-L565)）；**建完即释放 `p->filter_name`**
（[567-568](../../../ffmpeg/libavfilter/graphparser.c#L567-L568)），之后该字段为 NULL 即"已创建"） → `segment_apply_opts`（[586-613](../../../ffmpeg/libavfilter/graphparser.c#L586-L613)：
`av_opt_set_dict2()`，剩 option 返回 `AVERROR_OPTION_NOT_FOUND`）→ `segment_init`（[616-641](../../../ffmpeg/libavfilter/graphparser.c#L616-L641)：`avfilter_init_dict()`，**这步才跑
`filter->init`**）→ `segment_link`（[814-880](../../../ffmpeg/libavfilter/graphparser.c#L814-L880)）。

**(c) 连线规则**：有 `[label]` 时 `find_linklabel()`（[643-671](../../../ffmpeg/libavfilter/graphparser.c#L643-L671)）跨 chain 往后找同名未用 label → `avfilter_link()`（输入
[726-736](../../../ffmpeg/libavfilter/graphparser.c#L726-L736)、输出 [770-782](../../../ffmpeg/libavfilter/graphparser.c#L770-L782)）；**无 label** 时只在同一 chain
内往**下一个**滤镜的第一个空输入上连（[784-800](../../../ffmpeg/libavfilter/graphparser.c#L784-L800)）——这就是 `scale,fps` 能成链、跨 chain 必须写 label 的原因；找不到对端的由 `inout_add()` 收进
`inputs`/`outputs` 返回（[739](../../../ffmpeg/libavfilter/graphparser.c#L739)、[804-806](../../../ffmpeg/libavfilter/graphparser.c#L804-L806)）。

### 步骤 4：`avfilter_link()` 建边

[avfilter.c:149-199](../../../ffmpeg/libavfilter/avfilter.c#L149-L199)。三段校验后分配一个 `FilterLinkInternal`（边与私有部分一次分配）：

```c
av_assert0(src->graph && dst->graph && src->graph == dst->graph);
if (src->outputs[srcpad] || dst->inputs[dstpad]) return AVERROR(EINVAL);
if (!(fffilterctx(src)->state_flags & AV_CLASS_STATE_INITIALIZED) || ...) return AVERROR(EINVAL);
if (src->output_pads[srcpad].type != dst->input_pads[dstpad].type) ...
```

然后 `link->format = -1`（[193](../../../ffmpeg/libavfilter/avfilter.c#L193)）——**未协商的哨兵**；`ff_framequeue_init()` 把 fifo 挂到图级配额（[196](../../../ffmpeg/libavfilter/avfilter.c#L196)）。

### 步骤 5：`avfilter_graph_config()` 配置总闸

[avfiltergraph.c:1489-1519](../../../ffmpeg/libavfilter/avfiltergraph.c#L1489-L1519)，五阶段顺序不可换：

| 阶段 | 函数 | 干什么 |
| --- | --- | --- |
| 1 | [graph_check_validity:232-263](../../../ffmpeg/libavfilter/avfiltergraph.c#L232-L263) | 每个 pad 必须有对端，否则 `EINVAL` |
| 2 | [graph_config_formats:1421-1447](../../../ffmpeg/libavfilter/avfiltergraph.c#L1421-L1447) | **格式协商**（步骤 6） |
| 3 | [graph_config_links:270-282](../../../ffmpeg/libavfilter/avfiltergraph.c#L270-L282) | 从每个 sink 反向递归 `ff_filter_config_links()` |
| 4 | [graph_check_links:287-306](../../../ffmpeg/libavfilter/avfiltergraph.c#L287-L306) | 视频 link 上 `av_image_check_size2()` 兜底 |
| 5 | [graph_config_pointers:1449-1487](../../../ffmpeg/libavfilter/avfiltergraph.c#L1449-L1487) | 建 `sink_links[]` 堆、`age_index` |

阶段 3 从 sink 开始，是因为必须先递归配好 `link->src` 的输入才能定自己的 `time_base`/尺寸。

### 步骤 6：格式协商（`query_formats` 往复）

**(a) 声明候选集** — [filter_query_formats:370-434](../../../ffmpeg/libavfilter/avfiltergraph.c#L370-L434)。`QUERY_FUNC` 走
`query_func(ctx)`（[376](../../../ffmpeg/libavfilter/avfiltergraph.c#L376)），`QUERY_FUNC2` 走 `query_func2(ctx, cfg_in[], cfg_out[])`（[415](../../../ffmpeg/libavfilter/avfiltergraph.c#L415)）；
最后都再调 `ff_default_query_formats()`（[433](../../../ffmpeg/libavfilter/avfiltergraph.c#L433)，实现 [formats.c:1234](../../../ffmpeg/libavfilter/formats.c#L1234)）补齐缺的维度。
**指针方向极易读错**：`cfg_in[i] = &ctx->inputs[i]->outcfg`（[395-398](../../../ffmpeg/libavfilter/avfiltergraph.c#L395-L398)）、`cfg_out[i] =
&ctx->outputs[i]->incfg`（[410-413](../../../ffmpeg/libavfilter/avfiltergraph.c#L410-L413)）——滤镜的"输入侧"写的是**上游的 `outcfg`**，"输出侧"写的是**下游的 `incfg`**。
`SET_COMMON_FORMATS2`（[formats.c:1023-1054](../../../ffmpeg/libavfilter/formats.c#L1023-L1054)）的语义是**"字段为空就 ref 上去，已有就跳过"**，实质是"先声明者赢"。

**(b) 合并 + 自动插转换** — [query_formats:551-781](../../../ffmpeg/libavfilter/avfiltergraph.c#L551-L781)。第一趟 [560-575](../../../ffmpeg/libavfilter/avfiltergraph.c#L560-L575) 对未
`formats_declared()` 的滤镜调 `filter_query_formats()`（[564](../../../ffmpeg/libavfilter/avfiltergraph.c#L564)）；第二趟（`retry:` 在 [575](../../../ffmpeg/libavfilter/avfiltergraph.c#L575)）取
`ff_filter_get_negotiation(link)`（[formats.c:472](../../../ffmpeg/libavfilter/formats.c#L472)），对每个 merger 按 `offset` 从 `incfg`/`outcfg` 取两侧列表：同对象→已合并；`can_merge()` 通过→
`merge()` 求交；不通→记下 `conversion_filter`（视频多为 `"scale"`、音频 `"aresample"`，[formats.c:384-390](../../../ffmpeg/libavfilter/formats.c#L384-L390)）。然后**倒序**插转换滤镜
（[649-680](../../../ffmpeg/libavfilter/avfiltergraph.c#L649-L680)）：`avfilter_graph_create_filter()` 起名 `auto_scale_N`，再用 `avfilter_insert_filter()`
（[avfilter.c:318-340](../../../ffmpeg/libavfilter/avfilter.c#L318-L340)）塞进已有 link 中间（老 link 改名 `old → new`，再新建 `new → 原 dst`）；倒序是为了抵消"每次插都顶在原位置"造成的
顺序反转（[645-648](../../../ffmpeg/libavfilter/avfiltergraph.c#L645-L648)），插过就 `goto retry`（[747](../../../ffmpeg/libavfilter/avfiltergraph.c#L747)）。

**为什么上游不协商就直接 config 会失败？** 收敛判据在 [754-772](../../../ffmpeg/libavfilter/avfiltergraph.c#L754-L772)：

```c
if (count_delayed) {
    if (count_queried || count_merged) return AVERROR(EAGAIN); /* 有进展，再转一轮*/
    av_log(... "The following filters could not choose their formats: %s\n"
                "Consider inserting the (a)format filter near their input or output.\n");
    return AVERROR(EIO); /* 卡死*/
}
```

`count_delayed` 统计"`incfg`/`outcfg` 某一侧还是 NULL"的 merger（[593-598](../../../ffmpeg/libavfilter/avfiltergraph.c#L593-L598)、
[623-624](../../../ffmpeg/libavfilter/avfiltergraph.c#L623-L624)）。某滤镜没实现 `query_formats`（或上游是断头 link）时列表永远 NULL，既没 queried 也没 merged → **`AVERROR(EIO)` + 那句 "could not
choose their formats / 建议插(a)format"**。机械原因是 `incfg.formats->nb_formats == 1` 是 `pick_format()` 的前提，而 `link->format` 只在 `pick_format()` 里才从 `-1`
变真值（[875](../../../ffmpeg/libavfilter/avfiltergraph.c#L875)）。

**(c) 定型**：`reduce_formats()`（[1096](../../../ffmpeg/libavfilter/avfiltergraph.c#L1096)）减少滤镜内部转换，`swap_sample_fmts()` 等给音频选最优，最后 `pick_formats()`
（[1366](../../../ffmpeg/libavfilter/avfiltergraph.c#L1366)）反复调 `pick_format()`（[839-995](../../../ffmpeg/libavfilter/avfiltergraph.c#L839-L995)）写回 `link->format`
（[875](../../../ffmpeg/libavfilter/avfiltergraph.c#L875)）、`colorspace`/`color_range`/`alpha_mode`/ `chroma_location`（[909](../../../ffmpeg/libavfilter/avfiltergraph.c#L909)、
[921](../../../ffmpeg/libavfilter/avfiltergraph.c#L921)、[933](../../../ffmpeg/libavfilter/avfiltergraph.c#L933)、[946](../../../ffmpeg/libavfilter/avfiltergraph.c#L946)）、`sample_rate`/`ch_layout`
（[961](../../../ffmpeg/libavfilter/avfiltergraph.c#L961)、[974](../../../ffmpeg/libavfilter/avfiltergraph.c#L974)）。两点注意：它**不写 `link->w/h`** （尺寸只在 `config_props()`
里定）；结尾把两侧格式列表**全部 unref**（[979-992](../../../ffmpeg/libavfilter/avfiltergraph.c#L979-L992)），所以 config 返回后再读 `incfg/outcfg` 是空指针。

### 步骤 7：`ff_filter_config_links()` —— 尺寸/time_base 自顶向下

[avfilter.c:367-495](../../../ffmpeg/libavfilter/avfilter.c#L367-L495)。`init_state` 三态 `UNINIT → STARTINIT →
INIT`（[avfilter_internal.h:92-98](../../../ffmpeg/libavfilter/avfilter_internal.h#L92-L98)），`STARTINIT` 兼作递归栈标记，遇到即环（[391-397](../../../ffmpeg/libavfilter/avfilter.c#L391-L397)）。
对每个输入 link：

1. `current_pts/current_pts_us = AV_NOPTS_VALUE`（[388-389](../../../ffmpeg/libavfilter/avfilter.c#L388-L389)）
2. **先递归源** `ff_filter_config_links(link->src)`（[400](../../../ffmpeg/libavfilter/avfilter.c#L400)），保证 `inlink` 已定型
3. 调**srcpad** 的 `config_props(link)`（[426-431](../../../ffmpeg/libavfilter/avfilter.c#L426-L431)），滤镜在此设 `outlink->w/h/time_base/frame_rate`
4. 补默认值（[433-465](../../../ffmpeg/libavfilter/avfilter.c#L433-L465)）：视频 `time_base` 空则继承 `inlink->time_base`、源滤镜用 `AV_TIME_BASE_Q`（[435-436](../../../ffmpeg/libavfilter/avfilter.c#L435-L436)），`w/h` 空则继承上游（[445-453](../../../ffmpeg/libavfilter/avfilter.c#L445-L453)）；音频 `time_base` 空则 `{1, sample_rate}`（[460-464](../../../ffmpeg/libavfilter/avfilter.c#L460-L464)）
5. 调**dstpad** 的 `config_props(link)`（[481-486](../../../ffmpeg/libavfilter/avfilter.c#L481-L486)）
6. 快照 `li->cfg_format/cfg_w/cfg_h`，`init_state = AVLINK_INIT`（[489-492](../../../ffmpeg/libavfilter/avfilter.c#L489-L492)）

第 6 步快照是**运行时唯一允许的帧参数依据**：`ff_inlink_check_frame_params()`（[avfilter.c:1607-1621](../../../ffmpeg/libavfilter/avfilter.c#L1607-L1621)）拿它比对，不符就报 `"Frame size or format
changed without filter graph reinitialization"`；只有声明 `FF_FILTER_FLAG_DYNAMIC_FRAME_PARAMS` 的滤镜（如 buffersink，[buffersink.c:405](../../../ffmpeg/libavfilter/buffersink.c#L405)）豁免。

### 步骤 8：数据流—— push 入队，pull 出队

**源端 push**：[buffersrc.c:221-303](../../../ffmpeg/libavfilter/buffersrc.c#L221-L303)。`nb_failed_requests` 归零（[227](../../../ffmpeg/libavfilter/buffersrc.c#L227)）、记 `last_pts`
（[234](../../../ffmpeg/libavfilter/buffersrc.c#L234)）、帧参数变了只告警（[242](../../../ffmpeg/libavfilter/buffersrc.c#L242)）、move_ref/clone 拿一份
（[263-270](../../../ffmpeg/libavfilter/buffersrc.c#L263-L270)），然后 `ff_filter_frame(ctx->outputs[0], copy)`（[289](../../../ffmpeg/libavfilter/buffersrc.c#L289)）；带 `AV_BUFFERSRC_FLAG_PUSH`
时再 `push_frame()`（[293-294](../../../ffmpeg/libavfilter/buffersrc.c#L293-L294)）。

`ff_filter_frame()`（[avfilter.c:1112-1165](../../../ffmpeg/libavfilter/avfilter.c#L1112-L1165)）是**唯一入队口**：校验帧参数（[1122](../../../ffmpeg/libavfilter/avfilter.c#L1122)）、音频补
`duration`（[1143](../../../ffmpeg/libavfilter/avfilter.c#L1143)）、清 `blocked`/`wanted`（[1147](../../../ffmpeg/libavfilter/avfilter.c#L1147)）、`filter_unblock(dst)`
（[1150](../../../ffmpeg/libavfilter/avfilter.c#L1150)）、`ff_framequeue_add`（[1151](../../../ffmpeg/libavfilter/avfilter.c#L1151)）、`ready(dst, 300)`
（[1159](../../../ffmpeg/libavfilter/avfilter.c#L1159)）。**它一步都不调用任何滤镜**。`default_filter_frame()`（[1051-1054](../../../ffmpeg/libavfilter/avfilter.c#L1051-L1054)）就是
`ff_filter_frame(link->dst->outputs[0], frame)`；没有自定义 `filter_frame` 的滤镜退化成它（[1088-1089](../../../ffmpeg/libavfilter/avfilter.c#L1088-L1089)）。

**sink 端 pull**：[buffersink.c:96-136](../../../ffmpeg/libavfilter/buffersink.c#L96-L136) 的循环：`ff_inlink_consume_frame()`（[110](../../../ffmpeg/libavfilter/buffersink.c#L110)）拿到即返回、
`ff_inlink_acknowledge_status()`（[117](../../../ffmpeg/libavfilter/buffersink.c#L117)）处理 EOF、`AV_BUFFERSINK_FLAG_NO_REQUEST` 直接 `EAGAIN`
（[119-120](../../../ffmpeg/libavfilter/buffersink.c#L119-L120)）、`wanted` 时自己调 `ff_filter_graph_run_once()`（[122](../../../ffmpeg/libavfilter/buffersink.c#L122)）、否则
`ff_inlink_request_frame(inlink)`（[133](../../../ffmpeg/libavfilter/buffersink.c#L133)）。`av_buffersink_get_frame()` 只是 `av_buffersink_get_frame_flags(ctx, frame, 0)`
（[77-80](../../../ffmpeg/libavfilter/buffersink.c#L77-L80)），后者把 `min_samples` 当 `samples` 传入（[138-142](../../../ffmpeg/libavfilter/buffersink.c#L138-L142)）。**关键结论**：`buffersink`
**不生产**任何东西——要么从 fifo 直接取，要么调 `ff_filter_graph_run_once()` 让**别人**干活，然后回循环开头重试。

### 步骤 9：激活机制—— "谁决定调用顺序"

**(9.1)** `ff_filter_set_ready()`（[avfilter.c:232-236](../../../ffmpeg/libavfilter/avfilter.c#L232-L236)）只做 `ctxi->ready = FFMAX(ctxi->ready, priority)`——**取最大值，不是队列**。调度器
[ff_filter_graph_run_once:1684-1701](../../../ffmpeg/libavfilter/avfiltergraph.c#L1684-L1701)：

```c
ctxi = fffilterctx(graph->filters[0]);
for (i = 1; i < graph->nb_filters; i++)
    if (ctxi_other->ready > ctxi->ready) ctxi = ctxi_other; /* :1694 线性找最大*/
if (!ctxi->ready) return AVERROR(EAGAIN); /* :1698 都闲着*/
return ff_filter_activate(&ctxi->p); /* :1700 只跑一个*/
```

**每次只激活一个**，取 `ready` 最大者，相同时取 `filters[]` 下标更小的（`>` 严格比较）。这就是"谁决定调用顺序"的字面答案：**由 `ready` 数值 + `filters[]` 顺序决定，没有队列、没有拓扑排序**；注释里的
"Eventually, a priority queue will be used"（[avfilter.c:1418](../../../ffmpeg/libavfilter/avfilter.c#L1418)）至今没实现。档位：100（源被索帧）、200（状态变化）、300（帧到达/重跑）。

**(9.2)** `ff_filter_activate()`（[avfilter.c:1491-1505](../../../ffmpeg/libavfilter/avfilter.c#L1491-L1505)）：清 `ready`（[1500](../../../ffmpeg/libavfilter/avfilter.c#L1500)）、按 `fi->activate ?
fi->activate(filter) : filter_activate_default(filter)` 分发（[1501](../../../ffmpeg/libavfilter/avfilter.c#L1501)）、`FFERROR_NOT_READY` 洗成 0
（[1502-1503](../../../ffmpeg/libavfilter/avfilter.c#L1502-L1503)）。**新式滤镜** （`buffer`/`buffersink`/`scale`/`fps`…）自己实现 `activate`；`buffersink` 的
（[buffersink.c:200-216](../../../ffmpeg/libavfilter/buffersink.c#L200-L216)）**只说"帧已在 fifo，剩下交给 get_frame_internal"就返回 0**，靠应用调 `get_frame` 推进。**老式滤镜**（只有
`filter_frame`/`request_frame`）走 `filter_activate_default()`。

**(9.3)** `filter_activate_default()`（[avfilter.c:1303-1346](../../../ffmpeg/libavfilter/avfilter.c#L1303-L1346)）按顺序**命中即返回**：

| 顺序 | 条件 | 动作 | 行 |
| --- | --- | --- | --- |
| 0 | 所有输出已 EOF | 全部输入标 EOF | [1308-1314](../../../ffmpeg/libavfilter/avfilter.c#L1308-L1314) |
| 1 | 某输入 fifo 有够用样本 | `filter_frame_to_filter()`：取出→调 `filter_frame()` | [1316-1321](../../../ffmpeg/libavfilter/avfilter.c#L1316-L1321) |
| 2 | 某输入 `status_in && !status_out` | `forward_status_change()` | [1322-1328](../../../ffmpeg/libavfilter/avfilter.c#L1322-L1328) |
| 3 | 某输出 `wanted && !blocked` | `request_frame_to_filter()` | [1329-1335](../../../ffmpeg/libavfilter/avfilter.c#L1329-L1335) |
| 4 | 某输出 `wanted`（即使 blocked） | 同上 | [1336-1340](../../../ffmpeg/libavfilter/avfilter.c#L1336-L1340) |
| 5 | 本滤镜无输出（是 sink） | 替 sink 向输入索帧 | [1341-1344](../../../ffmpeg/libavfilter/avfilter.c#L1341-L1344) |
| — | 都不满足 | `FFERROR_NOT_READY` | [1345](../../../ffmpeg/libavfilter/avfilter.c#L1345) |

第 3 与第 4 级只差 `frame_blocked_in`：防止对已经"挤不出来"的输入反复 `request_frame`（注释 [1377-1391](../../../ffmpeg/libavfilter/avfilter.c#L1377-L1391)，例子是 `concat=v=2`）。

**(9.4) `request_frame` 的递归传播（最难的一段）。** 两套语义别混：`ff_request_frame(link)`（[avfilter.c:525-550](../../../ffmpeg/libavfilter/avfilter.c#L525-L550)）打 `frame_wanted_out =
1`（[547](../../../ffmpeg/libavfilter/avfilter.c#L547)）再 `ff_filter_set_ready(link->src, 100)`（[548](../../../ffmpeg/libavfilter/avfilter.c#L548)）—— **它不产生帧，只把需求挂到 link
上并唤醒上游**；其前提断言 `av_assert1(!fffilter(link->dst->filter)->activate)`（[531](../../../ffmpeg/libavfilter/avfilter.c#L531)）**只对老式滤镜有效**。`ff_inlink_request_frame(link)`
（[1681-1688](../../../ffmpeg/libavfilter/avfilter.c#L1681-L1688)）是新式 API，同样置位但额外断言 `!status_in && !status_out`。

真正的递归入口 `request_frame_to_filter(link)`（[574-593](../../../ffmpeg/libavfilter/avfilter.c#L574-L593)）：

```c
li->frame_blocked_in = 1; /* :581 先假设源挤不出来*/
if (link->srcpad->request_frame) /* :582 优先用滤镜自定义的*/
    ret = link->srcpad->request_frame(link);
else if (link->src->inputs[0]) /* :584 否则"透传"到上游*/
    ret = ff_request_frame(link->src->inputs[0]);
if (ret < 0) {
    if (ret != AVERROR(EAGAIN) && ret != li->status_in)
        ff_avfilter_link_set_in_status(link, ret, guess_status_pts(...)); /* :588 */
    if (ret == AVERROR_EOF) ret = 0; /* :589-590 */
}
```

于是"要一帧"沿链**一路向源递归**：sink 命中第 3/4 级 → `request_frame_to_filter(sink_in_link)` → 滤镜有 `request_frame` 就调它（多数就是 `return ff_request_frame(inlink)`）→ 没有就
`ff_request_frame(它的输入)` → 给上游输出 link 打 `wanted` 且 `src->ready = 100` → 下次 `run_once` 轮到上游、上游 `activate` 又走第 3/4 级 → 继续递归 → 直到 `buffersrc`。`buffersrc` 的
`activate`（[buffersrc.c:636-652](../../../ffmpeg/libavfilter/buffersrc.c#L636-L652)）**唯一干的事就是"报告没有帧"**：

```c
if (!c->eof && ff_outlink_get_status(outlink)) { c->eof = 1; return 0; }
if (c->eof) { ff_outlink_set_status(outlink, AVERROR_EOF, c->last_pts); return 0; }
c->nb_failed_requests++;
return FFERROR_BUFFERSRC_EMPTY;
```

"source 没新帧"就从 `FFERROR_BUFFERSRC_EMPTY` 变成 `get_frame_internal` 里的 `AVERROR(EAGAIN)` 返回应用（[buffersink.c:122-127](../../../ffmpeg/libavfilter/buffersink.c#L122-L127)），应用去解码
下一帧再 `add_frame_flags()`。这是这框架**唯一的"心跳"**：每次 `get_frame` 都在驱动整张图往前跑一小步。

**(9.5) 状态传播**：`ff_avfilter_link_set_in_status()`（[286-299](../../../ffmpeg/libavfilter/avfilter.c#L286-L299)）从**源侧**设 `status_in(_pts)`、清两标志、`unblock(dst)` +
`ready(dst,200)`；`link_set_out_status()`（[305-316](../../../ffmpeg/libavfilter/avfilter.c#L305-L316)）从**汇侧**确认 `status_out`、`ready(src,200)` 反向唤醒；`ff_inlink_set_status()`
（[1690-1704](../../../ffmpeg/libavfilter/avfilter.c#L1690-L1704)）汇侧强关且**清空 fifo 丢帧**。`ff_inlink_acknowledge_status()`（[1507-1521](../../../ffmpeg/libavfilter/avfilter.c#L1507-L1521)）是
消费侧读状态：**fifo 非空先返回 0**（状态永远排在已入队帧之后），空了才把 `status_in` 提升为 `status_out`。

### 步骤 10：时间基—— `link->time_base` 与 `frame->pts`

规则在 [avfilter.h:402-409](../../../ffmpeg/libavfilter/avfilter.h#L402-L409)：每个滤镜只应改**输出** timebase，输入 link 的视为不可变。即**一个 link 只有一个 `time_base`，进出的 `frame->pts`
都以它为单位**。

1. **源**：`buffersrc` 的 `config_props` 直接写 `link->time_base = c->time_base`
（[buffersrc.c:631](../../../ffmpeg/libavfilter/buffersrc.c#L631)）；音频在 `init_audio` 兜底 `{1, sample_rate}`（[487-488](../../../ffmpeg/libavfilter/buffersrc.c#L487-L488)）；视频源必须给
合法值否则 `init_video` 拒绝（[358-361](../../../ffmpeg/libavfilter/buffersrc.c#L358-L361)）
2. **中间滤镜**：没写就继承上游（[avfilter.c:435-436](../../../ffmpeg/libavfilter/avfilter.c#L435-L436)）。
显式改的：`vf_fps` 写 `outlink->time_base = av_inv_q(ol->frame_rate)`（[vf_fps.c:200-201](../../../ffmpeg/libavfilter/vf_fps.c#L200-L201)）、`af_aresample` 写 `{1,
out_rate}`（[af_aresample.c:236](../../../ffmpeg/libavfilter/af_aresample.c#L236)）。`vf_scale` 的**主** `config_props()`（[638-731](../../../ffmpeg/libavfilter/vf_scale.c#L638-L731)）通篇没有
`outlink->time_base =`，只给 framesync 写 `fs.in[0].time_base`（[710](../../../ffmpeg/libavfilter/vf_scale.c#L710)）；只有 `scale2ref` 的参考 pad 才显式照抄
（[742](../../../ffmpeg/libavfilter/vf_scale.c#L742)）。它会把 pts 从 framesync 时间基重算（[974](../../../ffmpeg/libavfilter/vf_scale.c#L974)）
3. **sink**：`av_buffersink_get_time_base()` 读回
  （[buffersink.c:246](../../../ffmpeg/libavfilter/buffersink.c#L246)），写进 `frame->time_base`（[ffmpeg_filter.c:3019](../../../ffmpeg/fftools/ffmpeg_filter.c#L3019)）

运行时三个消费者：`update_link_current_pts()`（[avfilter.c:219-230](../../../ffmpeg/libavfilter/avfilter.c#L219-L230)）用 `av_rescale_q(pts, link->time_base,
AV_TIME_BASE_Q)`（[226](../../../ffmpeg/libavfilter/avfilter.c#L226)）算微秒供堆排序；音频 `duration` 在 `ff_filter_frame` 里按 link time_base 折算
（[1143-1144](../../../ffmpeg/libavfilter/avfilter.c#L1143-L1144)）；timeline 的 `t` 与命令队列用 `pts * av_q2d(link->time_base)`（[1073](../../../ffmpeg/libavfilter/avfilter.c#L1073)、
[1670](../../../ffmpeg/libavfilter/avfilter.c#L1670)）。

### 步骤 11：`request_oldest` 与 sink 堆

[avfiltergraph.c:1635-1682](../../../ffmpeg/libavfilter/avfiltergraph.c#L1635-L1682)。`sink_links[]` 在阶段 5 建好（[1470-1485](../../../ffmpeg/libavfilter/avfiltergraph.c#L1470-L1485)），
只收"没有输出的滤镜"的**输入** link，`age_index` 即下标；每次 `update_link_current_pts` 后若 `age_index >= 0` 就 `ff_avfilter_graph_update_heap()`
（[1627-1633](../../../ffmpeg/libavfilter/avfiltergraph.c#L1627-L1633)）上下冒泡。`request_oldest` 取 `sink_links[0]`（[1638](../../../ffmpeg/libavfilter/avfiltergraph.c#L1638)），新式 sink 用
`AV_BUFFERSINK_FLAG_PEEK` 试探、老式用 `ff_request_frame()`（[1646-1653](../../../ffmpeg/libavfilter/avfiltergraph.c#L1646-L1653)）；主循环**以 `frame_count_out` 没变作为"还没拿到帧"的判据**
（[1669-1680](../../../ffmpeg/libavfilter/avfiltergraph.c#L1669-L1680)），EOF 的 sink 从堆里摘掉（[1660-1663](../../../ffmpeg/libavfilter/avfiltergraph.c#L1660-L1663)）。

---

## 5. handoff 小节

| 方向 | 给你什么 / 你交什么 | 对应符号 |
| --- | --- | --- |
| **上游 → 本文（建图）** | 滤镜名字符串 + 已 `alloc()` 的空图 | `avfilter_graph_parse2()` / `avfilter_graph_segment_apply()` |
| **上游 → 本文（配置）** | 已 `avfilter_link()` 连好、所有滤镜已 `init` 的图 | `avfilter_graph_config(graph, log_ctx)` |
| **本文 → 上游（建图）** | 未接线端点清单（label + pad_idx） | `AVFilterInOut *inputs/*outputs`（[avfilter.h:752-764](../../../ffmpeg/libavfilter/avfilter.h#L752-L764)） |
| **本文 → 上游（配置）** | 每跳 link 已定型的 `format/w/h/sample_rate/ch_layout/time_base` | `av_buffersink_get_time_base()` / `_get_frame_rate()`（[buffersink.c:246](../../../ffmpeg/libavfilter/buffersink.c#L246)、[259](../../../ffmpeg/libavfilter/buffersink.c#L259)） |
| **本文 → 滤镜作者（调度）** | `activate()` 契约：只能"吐帧/转发状态/转发 wanted"，都不满足就 `FFERROR_NOT_READY` | `filter_activate_default()`（[avfilter.c:1303](../../../ffmpeg/libavfilter/avfilter.c#L1303)） |
| **本文 → 滤镜作者（格式）** | 一次 `query_func2(ctx, cfg_in[], cfg_out[])`，往里塞候选列表 | `ff_set_common_formats2()`（[formats.c:1023](../../../ffmpeg/libavfilter/formats.c#L1023)） |
| **本文 → 滤镜作者（尺寸）** | srcpad 与 dstpad 各一次 `config_props(link)` | `ff_filter_config_links()`（[avfilter.c:367](../../../ffmpeg/libavfilter/avfilter.c#L367)） |
| **source 端 → 本文** | 一帧 + pts/duration；`NULL` 表示 EOF | `av_buffersrc_add_frame_flags()`（[buffersrc.c:221](../../../ffmpeg/libavfilter/buffersrc.c#L221)） |
| **本文 → sink 端** | 已协商格式的帧，pts 单位 = `av_buffersink_get_time_base()` | `av_buffersink_get_frame()` / `_get_frame_flags()`（[buffersink.c:77](../../../ffmpeg/libavfilter/buffersink.c#L77)、[138](../../../ffmpeg/libavfilter/buffersink.c#L138)） |
| **本文 → 调度方** | 三态：`0` 有进展 / `EAGAIN` 都闲着 / `FFERROR_BUFFERSRC_EMPTY` 源空 | `ff_filter_graph_run_once()`（[avfiltergraph.c:1684](../../../ffmpeg/libavfilter/avfiltergraph.c#L1684)） |

### H5：链路尾部为何用 `format`/`scale` 滤镜而不是直接调 `sws`

**因为转换必须是图的一部分，不能是图外的一步。**

1. **协商需要它落地**。`format` 把用户要的像素格式变成**只有 1 个候选**的清单
（[vf_format.c:165-180](../../../ffmpeg/libavfilter/vf_format.c#L165-L180) 的 `ff_set_common_formats2`）。有了硬约束，上游链路才能一路合并收敛；否则 `count_delayed` 永不清零 →
`AVERROR(EIO)`（[avfiltergraph.c:754-772](../../../ffmpeg/libavfilter/avfiltergraph.c#L754-L772)）。图外的 `sws` 调用**完全不参与协商**，中间滤镜仍按它自己以为的格式跑
2. **插入是自动的，且能被禁用**。不写 `format`/`scale` 而两侧不兼容时，`query_formats()` 会自己插
`auto_scale_N`（[649-680](../../../ffmpeg/libavfilter/avfiltergraph.c#L649-L680)），但那是**按 merger 的 `conversion_filter` 猜的**，不一定符合用户意图；`-noauto_conversion_filters`
会封死这条路（[avfiltergraph.c:167](../../../ffmpeg/libavfilter/avfiltergraph.c#L167)、调用点 [ffmpeg_filter.c:2309-2310](../../../ffmpeg/fftools/ffmpeg_filter.c#L2309-L2310)），
届时图里**必须**已有显式 `scale`/`format`，否则报 `"automatic conversion is disabled"`（[653-660](../../../ffmpeg/libavfilter/avfiltergraph.c#L653-L660)）
3. **`scale` 承担的不只是像素格式**：同时定 `outlink->w/h`
（[vf_scale.c:653](../../../ffmpeg/libavfilter/vf_scale.c#L653)）、按 `force_original_aspect_ratio` 修正（[660-662](../../../ffmpeg/libavfilter/vf_scale.c#L660-L662)）、重算 SAR
（[675-681](../../../ffmpeg/libavfilter/vf_scale.c#L675-L681)）、尺寸变化时**丢弃 size/色彩相关的 frame side data**（[694-697](../../../ffmpeg/libavfilter/vf_scale.c#L694-L697)、
[699-701](../../../ffmpeg/libavfilter/vf_scale.c#L699-L701)）。这些"图外直接调 `sws_scale`" 完全不会做
4. **`sws` 上下文仍只在 `vf_scale` 里**：`preinit` 时 `sws_alloc_context()`
（[317-331](../../../ffmpeg/libavfilter/vf_scale.c#L317-L331)）、`config_props` 里写 `sws_flags`（[683](../../../ffmpeg/libavfilter/vf_scale.c#L683)）、转换在 `scale_frame` 里
`sws_scale_frame()`（[905](../../../ffmpeg/libavfilter/vf_scale.c#L905)）、`uninit` 里 `sws_free_context()`（[455](../../../ffmpeg/libavfilter/vf_scale.c#L455)）。用滤镜**不是放弃 swscale，而是让
swscale 活在图的生命周期里**：初始化时机由 `config_props` 决定、参数来自协商结果、帧从 link 的 frame pool 出（[835](../../../ffmpeg/libavfilter/vf_scale.c#L835)）
5. **时间基与 pts 归 `vf_scale` 管**（[974](../../../ffmpeg/libavfilter/vf_scale.c#L974)）。
   图外调 `sws_scale` 只拿到像素，pts 换算得另写一遍，容易和 `av_buffersink_get_time_base()` 对不上
6. **`format` 是"零成本"的那一半**：带 `AVFILTER_FLAG_METADATA_ONLY`
（[vf_format.c:209](../../../ffmpeg/libavfilter/vf_format.c#L209)），输入 pad 用 `ff_null_get_video_buffer`（[195-201](../../../ffmpeg/libavfilter/vf_format.c#L195-L201)，实现
[video.c:44-47](../../../ffmpeg/libavfilter/video.c#L44-L47)：**直接借下一个滤镜的 buffer**），零搬运。所以"只想约束格式、不想付费"选 `format` 而非 `scale`

ffmpeg CLI 正是这么拼：尺寸非空且允许 autoscale 先插 `scale`（[ffmpeg_filter.c:1848-1856](../../../ffmpeg/fftools/ffmpeg_filter.c#L1848-L1856)）、再把 `pix_fmts`/色彩属性拼串插
`format`（[1872-1883](../../../ffmpeg/fftools/ffmpeg_filter.c#L1872-L1883)），两者都在 `avfilter_graph_config()`（[2311](../../../ffmpeg/fftools/ffmpeg_filter.c#L2311)）之前；硬件像素格式显式跳过
`scale`（[1833](../../../ffmpeg/fftools/ffmpeg_filter.c#L1833)）。

---

## 6. 读源码时的坑

### 坑 1：`sink_links[]` 的堆根是**最大** pts，但 `request_oldest` 把它当"最老"

`heap_bubble_up` 的比较是 `if (links[parent]->l.current_pts_us >= li->l.current_pts_us) break;`（[avfiltergraph.c:1593](../../../ffmpeg/libavfilter/avfiltergraph.c#L1593)）——父节点**更大**就停，
这是**大顶堆**；`heap_bubble_down` 挑 `current_pts_us` **更小**的孩子（[1615-1617](../../../ffmpeg/libavfilter/avfiltergraph.c#L1615-L1617)），也是大顶堆下沉。可 `request_oldest` 拿的正是
`sink_links[0]` 当 "oldest"（[1638](../../../ffmpeg/libavfilter/avfiltergraph.c#L1638)、[1644](../../../ffmpeg/libavfilter/avfiltergraph.c#L1644)）。

我逐字转写这两段比较（相同比较符、相同下标运算）用脚本验证：依次插入 pts `[47,35,33,28,80,51]` 根是 `80`；`[2,74,99,39,73,0]` 根是 `99`；`[68,18,84,76,0,72]` 根是 `84`。**都是最大值**。真实序列（先
`AV_NOPTS_VALUE`、再逐个更新）下根会在"已更新的大值"与"未更新的 `AV_NOPTS_VALUE`"之间摇摆，并不稳定指向最小 pts 的 link。

所以**"oldest" 这个名字在当前实现下不成立**（最小 pts 应在 `sink_links[count-1]` 方向）。这是历史遗留——原始提交 `2ce7972779`（2012）就是这套比较方向。别按名字推语义，也别据此认为 "多 sink
图会严格按时间顺序出帧"；[avfilter.h:1205-1218](../../../ffmpeg/libavfilter/avfilter.h#L1205-L1218) 的文档本身也只承诺 "in a balanced way"，并声明它 "is not meant to be the sole scheduling
mechanism"。

### 坑 2：`incfg`/`outcfg` 的归属方向与直觉相反

看起来像"输入侧/输出侧配置"，实际按**滤镜角色**分：`link->incfg` 是**下游 dst** 声明的候选集，`link->outcfg` 是**上游 src** 声明的候选集。证据是 `filter_query_formats()` 喂给回调的指针：`cfg_in[i] =
&ctx->inputs[i]->outcfg`（[395-398](../../../ffmpeg/libavfilter/avfiltergraph.c#L395-L398)）、`cfg_out[i] =
&ctx->outputs[i]->incfg`（[410-413](../../../ffmpeg/libavfilter/avfiltergraph.c#L410-L413)）。滤镜写"我的输入支持什么"写的是**它上游的 outcfg**，写"我的输出是什么"写的是**它下游的 incfg**。
按字面理解成"输入 link 的格式"，追协商失败时方向会完全走反。

### 坑 3：`ff_filter_frame()` 根本不处理帧；调度器是 O(n) 线性扫描

(a) `ff_filter_frame()`（[avfilter.c:1112-1165](../../../ffmpeg/libavfilter/avfilter.c#L1112-L1165)）全部工作是校验 + 入 `fifo` + `ready(dst,300)`，**一步都不调 `dst` 的 `filter_frame`**。真正调用在
`filter_frame_to_filter()`（[1235-1266](../../../ffmpeg/libavfilter/avfilter.c#L1235-L1266)），由 `filter_activate_default()` 第 1 级触发。所以 `av_buffersrc_add_frame_flags()` 返回 0
**不代表帧已被处理**，可能只是躺在 fifo 里。

(b) `ff_filter_set_ready()` 只是 `FFMAX` 赋值（[232-236](../../../ffmpeg/libavfilter/avfilter.c#L232-L236)），`ff_filter_graph_run_once()` 线性扫一遍找最大值
（[avfiltergraph.c:1691-1696](../../../ffmpeg/libavfilter/avfiltergraph.c#L1691-L1696)），**一次只激活一个**。注释里的 "Eventually, a priority queue will be used"
（[avfilter.c:1418](../../../ffmpeg/libavfilter/avfilter.c#L1418)）至今没实现。`ready` 相同时**下标小的先跑**（`>` 严格比较），所以加滤镜的顺序会影响同优先级下的执行序——这就是"为什么这个
滤镜先跑"的答案。

### 坑 4：`request_frame` 有两套，混用会撞 `av_assert0` 直接 abort

- `ff_request_frame()` 开头 `av_assert1(!fffilter(link->dst->filter)->activate)`
 （[avfilter.c:531](../../../ffmpeg/libavfilter/avfilter.c#L531)）——**对实现了 `activate` 的目标滤镜用它就是逻辑错误**
- `link_set_out_status()` 的 `av_assert0(!li->frame_wanted_out)` 和 `av_assert0(!li->status_out)`
（[309-310](../../../ffmpeg/libavfilter/avfilter.c#L309-L310)）是**`av_assert0`，永远编译进来**（[avassert.h:42-48](../../../ffmpeg/libavutil/avassert.h#L42-L48)）。"既索要了帧又设了状态"会
**abort**，不是返回错误
- 相对地 `av_assert1` 需要 `ASSERT_LEVEL > 0`
（[avassert.h:55-59](../../../ffmpeg/libavutil/avassert.h#L55-L59)），默认构建里 `ff_request_frame` 那个断言**其实不生效**——错误用法在 release 下静默异常、在 `--assert-level` 构建下直接
abort。排查这类问题必须用带断言等级的重建，别拿默认库"没崩"当证据

### 坑 5：`FFERROR_BUFFERSRC_EMPTY` / `FFERROR_NOT_READY` 是正常返回值

两者定义在 [filters.h:34-35](../../../ffmpeg/libavfilter/filters.h#L34-L35)，都是**负数** （`FFERRTAG` 打的是四字符错误码），所以 `if (ret < 0)` 会误判。框架里两处专门洗掉：`ff_filter_activate()` 的
`if (ret == FFERROR_NOT_READY) ret = 0;`（[avfilter.c:1502-1503](../../../ffmpeg/libavfilter/avfilter.c#L1502-L1503)）；`push_frame()` 与 `request_oldest` 的 `if (ret < 0 && ret !=
FFERROR_BUFFERSRC_EMPTY) return ret;`（[buffersrc.c:207-220](../../../ffmpeg/libavfilter/buffersrc.c#L207-L220)）与 `if (r == FFERROR_BUFFERSRC_EMPTY) r = 0;`
（[avfiltergraph.c:1672-1673](../../../ffmpeg/libavfilter/avfiltergraph.c#L1672-L1673)）。

自己写调度循环漏掉这两个 `if`，会把"源暂时没帧"当致命错误提前退出。反过来，`buffersrc` 的 `activate` 靠返回 `FFERROR_BUFFERSRC_EMPTY` 让 `nb_failed_requests++`
（[buffersrc.c:650-651](../../../ffmpeg/libavfilter/buffersrc.c#L650-L651)），这是 `av_buffersrc_get_nb_failed_requests()`（[373](../../../ffmpeg/libavfilter/buffersrc.c#L373)）的
唯一来源，应用靠它判断"该喂帧了"。

### 坑 6：`avfilter_graph_config()` 不幂等，而且会改图

- 要求**所有 pad 已连**（[avfiltergraph.c:241-258](../../../ffmpeg/libavfilter/avfiltergraph.c#L241-L258)），
  所以 `parse2` 返回的 `inputs`/`outputs` **必须先由调用方接好**才能 config
- 会**往图里插滤镜**（`auto_scale_N`），`graph->filters[]` 会被 `realloc`
 （[208-211](../../../ffmpeg/libavfilter/avfiltergraph.c#L208-L211)）。之前缓存的 `AVFilterContext*` 仍有效（只挪指针数组不挪对象），但**按索引遍历的缓存会失效**
- 阶段 5 直接覆盖 `sink_links[]` 而不 free 旧数组
 （[1470-1485](../../../ffmpeg/libavfilter/avfiltergraph.c#L1470-L1485)），所以**重复调 config 会泄漏**

### 坑 7：`format` 滤镜「不搬数据」，`scale` 才搬；两者不能互换

`vf_format` 的输入 pad 是 `.get_buffer.video = ff_null_get_video_buffer`（[vf_format.c:195-201](../../../ffmpeg/libavfilter/vf_format.c#L195-L201)），实现是 `return
ff_get_video_buffer(link->dst->outputs[0], w, h);`（[video.c:44-47](../../../ffmpeg/libavfilter/video.c#L44-L47)）——**直接向下游借 buffer**，像素一字节不动；它带 `AVFILTER_FLAG_METADATA_ONLY`
（[vf_format.c:209](../../../ffmpeg/libavfilter/vf_format.c#L209)）。

含义：`format=pix_fmts=yuv420p` 只在**协商阶段**起作用（把候选集压成单元素），运行时信任上游已产出 yuv420p。若上游其实产不出（比如关掉自动转换又没人插 `scale`），`format` 不会替你转，帧会带着错的
`frame->format` 继续往下，直到下游某个 `ff_inlink_check_frame_params()`（[avfilter.c:1607-1621](../../../ffmpeg/libavfilter/avfilter.c#L1607-L1621)）才炸，报的还是 "Frame size or format changed
without filter graph reinitialization"——离真正病因很远。这是"链尾为什么必须有 `scale`"的实践理由（见 H5）。
