---
doc_id: 10-build-and-tests
title: 构建系统、条件编译与 FATE：configure 怎么把源码裁成一棵对象树
owner: build-test
status: done
confidence: high
generated_at: 2026-12-14
---

# 构建系统、条件编译与 FATE

## 1. 一句话定位

讲清三件事：**`configure` 到底生成了什么**（`config.h` / `config_components.h` /
`ffbuild/config.mak`）、**顶层 Makefile 如何用 `OBJS-$(CONFIG_XXX)` 把源码裁成一棵对象树**、
以及**版本号如何决定 ABI 与测试覆盖**。**不讲**：编译器 flag 调优（`--enable-lto`、`-march`）、
`checkasm` 的汇编测试细节、各 codec 的码流语义（见 03 篇）、硬件上下文（见 09 篇）。

## 2. 主流程图

从 `./configure --disable-everything --enable-decoder=h264` 到 `make fate-h264-xxx`：

```mermaid
flowchart TD
    A["./configure 参数<br/>--enable-* / --disable-*"] --> B["选项解析循环 configure:4699"]
    B --> C["组件状态变量<br/>h264_decoder=yes / unset"]
    C --> D["check_deps configure:849<br/>沿 _select/_suggest 传递"]
    D --> E["print_config configure:892"]
    E --> F["config.h<br/>CONFIG_* HAVE_* ARCH_*"]
    E --> G["config_components.h<br/>仅 ALL_COMPONENTS"]
    E --> H["ffbuild/config.mak<br/>CONFIG_X=yes / !CONFIG_X=yes"]
    E --> I["codec_list.c / demuxer_list.c<br/>print_enabled_components:8887"]
    H --> J["顶层 Makefile:2 → DOSUBDIR:136"]
    J --> L["libavcodec/Makefile<br/>OBJS-$(CONFIG_H264_DECODER) += h264dec.o"]
    L --> M["ffbuild/common.mak:207<br/>OBJS += $(OBJS-yes)"]
    M --> N["*.o"]
    N --> O["ffbuild/library.mak:45<br/>libavcodec.a / .so.63"]
    G -.->|"#if CONFIG_XXX"| P["源码裁剪 h264dec.c:163"]
    F -.->|"HAVE_/ARCH_ 分支"| P
    O --> Q["tests/Makefile:94 ALLOYES 依赖判定"]
    Q -->|"CONFIG 完全未定义"| R["No such config 硬报错"]
    Q -->|"CONFIG=yes"| S["fate-h264-xxx"]
    S --> T["tests/fate-run.sh:16<br/>比对 tests/ref/fate/"]
```

## 3. 关键机制表

| 机制 | 所在文件:行 | 作用 |
| --- | --- | --- |
| 选项解析主循环 | [configure:4699-4799](../../../ffmpeg/configure#L4699-L4799) | 所有 `--enable-*` 都在这里落地 |
| `--disable-everything` | [configure:4728-4730](../../../ffmpeg/configure#L4728-L4730) | **unset** 组件状态变量，但**不删**名称表 |
| `--enable-foo=NAME` | [configure:4750-4759](../../../ffmpeg/configure#L4750-L4759) | 用 `filter` 在名称表匹配，再对匹配项执行 `$action` |
| 依赖闭包 | [configure:849-890](../../../ffmpeg/configure#L849-L890) | `_deps`/`_select`/`_suggest` 递归判定 |
| `_select` 强、`_suggest` 弱 | [configure:879](../../../ffmpeg/configure#L879) | `enable_deep_weak $dep_sel $dep_sgs` |
| `print_config` | [configure:892-921](../../../ffmpeg/configure#L892-L921) | 一次调用写 `.h`/`.mak`/`.asm`/`.texi` 四种格式 |
| `!CONFIG_X` 语义 | [configure:905-911](../../../ffmpeg/configure#L905-L911) | 关闭项写成 `!CONFIG_X=yes`，不是省略 |
| 生成 config.h | [configure:8723-8773](../../../ffmpeg/configure#L8723-L8773) | `ARCH_`/`HAVE_`/`CONFIG_` 三批宏 |
| 生成 config_components.h | [configure:8782-8793](../../../ffmpeg/configure#L8782-L8793) | 只放 `$ALL_COMPONENTS`，与 config.h 平行 |
| 组件注册表 | [configure:8887-8931](../../../ffmpeg/configure#L8887-L8931) | 直接输出 C 数组，只含已启用组件 |
| 顶层包含 config.mak / 逐库递归 | [Makefile:2](../../../ffmpeg/Makefile#L2) / [:136-145](../../../ffmpeg/Makefile#L136-L145) | 共享构建变量；`DOSUBDIR` 重置 `SUBDIR_VARS` 再 include |
| 对象聚合 / 架构对象 | [ffbuild/common.mak:207-212](../../../ffmpeg/ffbuild/common.mak#L207-L212) / [arch.mak:1-31](../../../ffmpeg/ffbuild/arch.mak#L1-L31) | `OBJS += $(OBJS-yes)`；`OBJS-$(HAVE_NEON)` 等 |
| 内部头可见配置 | [ffbuild/library.mak:26-27](../../../ffmpeg/ffbuild/library.mak#L26-L27) | 库内对象才加 `-DHAVE_AV_CONFIG_H` |
| 静态库 / 共享库 | [ffbuild/library.mak:45-58](../../../ffmpeg/ffbuild/library.mak#L45-L58) / [:88-103](../../../ffmpeg/ffbuild/library.mak#L88-L103) | `ar` 打包 / 带 SONAME 的 `.so.$LIBMAJOR` |
| 版本号抽取 | [ffbuild/libversion.sh:11-18](../../../ffmpeg/ffbuild/libversion.sh#L11-L18) | 从 `version.h` + `version_major.h` grep |
| FATE 依赖硬校验 / 注册 / 执行 | [tests/Makefile:94](../../../ffmpeg/tests/Makefile#L94) / [:300-315](../../../ffmpeg/tests/Makefile#L300-L315) / [:354-359](../../../ffmpeg/tests/Makefile#L354-L359) | `$(error)` 硬校验 → 汇总 → 调 `fate-run.sh` |

## 4. 逐步走查

### 步骤 1：选项落成「组件状态变量」

`configure` 维护的是一堆**同名 shell 变量**，值只有 `yes`/`no`/空。`enable`/`disable`
（[configure:726-733](../../../ffmpeg/configure#L726-L733)）最终都调
`set_all`（[configure:664](../../../ffmpeg/configure#L664)）——**无条件赋值**；而
`set_weak`（[configure:672](../../../ffmpeg/configure#L672)）用 `${var:=value}` 只在未设置时填。
这个区别就是「用户显式指定」压过「依赖推导」的来源。

### 步骤 2：`--disable-everything` 只清状态，不清名称表

全篇最关键的一处是 [configure:4728-4730](../../../ffmpeg/configure#L4728-L4730)：

```
--disable-everything)
    map 'eval unset \${$(toupper ${v%s})_LIST}' $COMPONENT_LIST
;;
```

`$COMPONENT_LIST`（[configure:1960-1965](../../../ffmpeg/configure#L1960-L1965)）是
`bsfs decoders encoders hwaccels parsers ... protocols` 这些**复数类别名**；`toupper ${v%s}`
把 `decoders` 变成 `DECODER`，于是展开成 `unset` 掉每个 `h264_decoder`/`aac_decoder` 这类
**组件变量**。但 `DECODER_LIST` 本身是 [configure:4598](../../../ffmpeg/configure#L4598) 由
`find_things_extern`（[configure:4579](../../../ffmpeg/configure#L4579)）从 `libavcodec/allcodecs.c`
sed 出的**名称清单**，**保持不变**（实测：decoder 610 个、demuxer 373、parser 70、bsf 55、
protocol 57）。后果是顺序敏感，我用等价脚本验证过：

```
顺序 A（--disable-everything 在前）：h264_decoder=yes    aac_decoder=<unset>
顺序 B（--enable-decoder 在前）：    h264_decoder=<unset> aac_decoder=<unset>
```

**`--disable-everything` 必须写在所有 `--enable-*` 之前**，否则后者设的值会被一起 unset。

### 步骤 3：`_select` 强制，`_suggest` 可被覆盖

`h264dec.o` 单独编不过，它依赖一串 dsp 对象，关系写在
[configure:3189-3190](../../../ffmpeg/configure#L3189-L3190)：`h264_decoder_select` 带 10 个 dsp 原子
（`bswapdsp cabac golomb h264chroma h264dsp h264parse h264pred h264qpel h264_sei videodsp`），
`h264_decoder_suggest="error_resilience"`。
`mov_demuxer` 同理（[configure:3970-3971](../../../ffmpeg/configure#L3970-L3971)）：`select="iso_media riffdec"`。

传递在 `check_deps`（[configure:849-890](../../../ffmpeg/configure#L849-L890)），关键
[configure:879](../../../ffmpeg/configure#L879) 只在 `$cfg` 已启用时传播，`_select` 走
`enable_deep`（强制递归）、`_suggest` 走 `enable_deep_weak`（弱）。实测 `h264_decoder` 传播结果
全部 `yes`：`bswapdsp cabac golomb h264dsp h264parse h264_sei videodsp error_resilience me_cmp`。
`me_cmp` 是 `error_resilience_select`（[configure:3057](../../../ffmpeg/configure#L3057)）带出的
**二跳依赖**——**所以「只开 h264 解码器」实际会拖进一大串 dsp 对象。**

### 步骤 4：`print_config` 一次写四种格式

[configure:892-921](../../../ffmpeg/configure#L892-L921) 的核心：

```
{  c = "$pfx" toupper($1);  v = $2;
   sub(/yes/, 1, v);  sub(/no/,  0, v);
   for (f in files) { file = files[f];
       if (file ~ /\.h$/)   { printf("#define %s %d\n", c, v) >>file }
       else if (file ~ /\.mak$/) { n = -v ? "" : "!"; printf("%s%s=yes\n", n, c) >>file }
```

`$config_files` 在 [configure:8553](../../../ffmpeg/configure#L8553) 定义为
`$TMPH ffbuild/config.mak doc/config.texi`（x86asm 时追加 `$TMPASM`，见
[configure:8750-8755](../../../ffmpeg/configure#L8750-L8755)）。同一份 `CONFIG_X` 落到 `.h` 是
`#define CONFIG_X 1`/`0`，落到 `.mak` 是 `CONFIG_X=yes`/**`!CONFIG_X=yes`**（理由见坑 1）。

### 步骤 5：`config.h` 与 `config_components.h` 为什么分家

两次 `print_config`、两套模板：[configure:8723-8773](../../../ffmpeg/configure#L8723-L8773) 写
`ARCH_`/`HAVE_`/`CONFIG_`（[configure:8765-8768](../../../ffmpeg/configure#L8765-L8768)）再
`cp_if_changed $TMPH config.h`（[configure:8773](../../../ffmpeg/configure#L8773)）；
[configure:8782-8793](../../../ffmpeg/configure#L8782-L8793) 重开模板只写 `$ALL_COMPONENTS`，
产出 `config_components.h`。

动机不是洁癖，是**增量编译成本**。引入该拆分的提交（a78f136f3f）写得很直白：

```
configure: Use a separate config_components.h header for $ALL_COMPONENTS
This avoids unnecessary rebuilds of most source files if only the
list of enabled components has changed, but not the other properties
of the build, set in config.h.
```

实测：`config.h` 被 412 个 `.c/.h` 直接包含，`config_components.h` 被 205 个——新增一个解码器
只重编后 205 个。

### 步骤 6：`config.mak` 里的 `!CONFIG_X` 被 make 读走

[Makefile:2](../../../ffmpeg/Makefile#L2) `include ffbuild/config.mak`，于是
`libavcodec/Makefile` 里 1139 行 `OBJS-$(CONFIG_XXX)` 全由 make 展开：启用时
`CONFIG_H264_DECODER=yes` → `OBJS-yes += h264dec.o ...`；关闭时变量为空 → 落到 `OBJS-`
前缀 → 被忽略。我用最小 make 文件确认过 `ifdef CONFIG_A` 对 `CONFIG_A=yes` 为真、对
`!CONFIG_B=yes` 的 `CONFIG_B` 为**假**。

[ffbuild/common.mak:207-212](../../../ffmpeg/ffbuild/common.mak#L207-L212) 收口，
[ffbuild/arch.mak:1-31](../../../ffmpeg/ffbuild/arch.mak#L1-L31) 再并入 `HAVE_NEON`/`HAVE_X86ASM`
对象。具体到 H.264 + mp4：[libavcodec/Makefile:435-439](../../../ffmpeg/libavcodec/Makefile#L435-L439)
一个宏带 10 个对象；select 原子各有序条目见
[libavcodec/Makefile:92-123](../../../ffmpeg/libavcodec/Makefile#L92-L123)；mp4 侧是
[libavformat/Makefile:402-405](../../../ffmpeg/libavformat/Makefile#L402-L405)（7 个对象）外加
[libavformat/Makefile:51](../../../ffmpeg/libavformat/Makefile#L51) `CONFIG_ISO_MEDIA→isom.o`、
[:56](../../../ffmpeg/libavformat/Makefile#L56) `→riffdec.o`。

### 步骤 7：编不进去的不只是对象，还有注册表

`avcodec_find_decoder()` 能返回什么，取决于
[libavcodec/allcodecs.c:949](../../../ffmpeg/libavcodec/allcodecs.c#L949)
`#include "libavcodec/codec_list.c"`，而后者是 configure 现生成的
（[configure:8924](../../../ffmpeg/configure#L8924)
`print_enabled_components libavcodec/codec_list.c FFCodec codec_list $CODEC_LIST`）。
生成器在 [configure:8887-8921](../../../ffmpeg/configure#L8887-L8921)，核心是
`if enabled $c; then printf "    &ff_%s,\n" $c`。同族还有
`parser_list.c`（[libavcodec/parsers.c:95](../../../ffmpeg/libavcodec/parsers.c#L95)）、
`demuxer_list.c`（[libavformat/allformats.c:601](../../../ffmpeg/libavformat/allformats.c#L601)）、
以及 `bsf_list.c`/`protocol_list.c`/`muxer_list.c`/`filter_list.c`，`distclean` 要专门删
（[Makefile:205-212](../../../ffmpeg/Makefile#L205-L212)）。

**「裁掉」是双重的**：对象不编译 + 注册表里没这一项。被裁掉的解码器不是「能打开但失败」，
而是 `avcodec_find_decoder()` 直接返回 `NULL`。

### 步骤 8：版本号拆两处，MAJOR 才动 ABI

`<lib>/version_major.h` 只有 MAJOR 加 `FF_API_*` 弃用守卫；`<lib>/version.h` 有 MINOR/MICRO
并 `#include "version_major.h"`（[libavcodec/version_major.h:28-44](../../../ffmpeg/libavcodec/version_major.h#L28-L44)、
[libavcodec/version.h:28-33](../../../ffmpeg/libavcodec/version.h#L28-L33)）。公共头 `avcodec.h`
只包含前者（[libavcodec/avcodec.h:45](../../../ffmpeg/libavcodec/avcodec.h#L45)）。当前全量版本（实测）：

| 库 | MAJOR 定义处 | 版本 |
| --- | --- | --- |
| libavcodec | [version_major.h:28](../../../ffmpeg/libavcodec/version_major.h#L28) | 63.31.100 |
| libavformat | [version_major.h:32](../../../ffmpeg/libavformat/version_major.h#L32) | 63.21.102 |
| libavfilter | [version_major.h:30](../../../ffmpeg/libavfilter/version_major.h#L30) | 12.12.101 |
| libavutil（例外） | [version.h:81-83](../../../ffmpeg/libavutil/version.h#L81-L83) | 61.21.102 |
| libavdevice / swscale / swresample | [avdevice:28](../../../ffmpeg/libavdevice/version_major.h#L28) / [swscale:27](../../../ffmpeg/libswscale/version_major.h#L27) / [swresample:29](../../../ffmpeg/libswresample/version_major.h#L29) | 63.6.100 / 10.6.100 / 7.7.100 |

**libavutil 是唯一三件套都在 `version.h` 的库**，它的 `version_major.h` 是空壳，
注释直言原因（[libavutil/version_major.h:22-23](../../../ffmpeg/libavutil/version_major.h#L22-L23)）：

```
/* This file is intentionally empty; it's only kept to fulfill make
 * dependencies for ffbuild/libversion.sh. It is not installed. */
```

对照 [ffbuild/library.mak:76-77](../../../ffmpeg/ffbuild/library.mak#L76-L77)：`$$^` 把两个头当
`$2 $3` 传给 `libversion.sh`，脚本要文件存在才读第二个
（[ffbuild/libversion.sh:11-14](../../../ffmpeg/ffbuild/libversion.sh#L11-L14)）——libavutil 靠
**文件存在但内容为空**满足 make 依赖，而不是删规则。

**为什么 MAJOR 就是 ABI 不兼容**，三处硬证据：① SONAME 嵌的就是 MAJOR
（[configure:4506](../../../ffmpeg/configure#L4506) `SLIBNAME_WITH_MAJOR='$(SLIBNAME).$(LIBMAJOR)'`，
[configure:4508-4509](../../../ffmpeg/configure#L4508-L4509) 安装名用完整版本再软链出
`libavcodec.so.63`），MAJOR 一换动态链接器就拒绝复用旧库；② 导出符号表版本节点名写死 MAJOR
（[libavcodec/libavcodec.v:1](../../../ffmpeg/libavcodec/libavcodec.v#L1) 就是 `LIBAVCODEC_MAJOR {`，
由 [ffbuild/library.mak:82-83](../../../ffmpeg/ffbuild/library.mak#L82-L83) 替换）；
③ pkg-config 的 `Requires` 用完整版本号做下限
（[ffbuild/pkgconfig_generate.sh:22-27](../../../ffmpeg/ffbuild/pkgconfig_generate.sh#L22-L27)）。

官方规则见 [doc/developer.texi:713-724](../../../ffmpeg/doc/developer.texi#L713-L724)：
破 API 或 ABI → bump MAJOR；纯新增 → bump MINOR；MICRO 从 100 起是 FFmpeg 与 Libav 的区分标志。
MAJOR bump 允许的事被限定在 [doc/developer.texi:760-771](../../../ffmpeg/doc/developer.texi#L760-L771)：
删已弃用 API、以及「只破 ABI 不破 API」（如重排结构体字段）。

### 步骤 9：FATE —— 测试目标本身也是条件编译的

测试注册全在 `tests/fate/*.mak`（本仓库 127 个文件），由
[tests/Makefile:166-298](../../../ffmpeg/tests/Makefile#L166-L298) 逐个 include。H.264 见
[tests/fate/h264.mak:195-208](../../../ffmpeg/tests/fate/h264.mak#L195-L208)、汇总在
[tests/fate/h264.mak:263](../../../ffmpeg/tests/fate/h264.mak#L263)，再由
[tests/Makefile:306-315](../../../ffmpeg/tests/Makefile#L306-L315) 并进 `FATE`。

`FRAMECRC`/`FRAMEMD5`（[tests/Makefile:125-133](../../../ffmpeg/tests/Makefile#L125-L133)）
不只要求 demuxer+decoder，还要
`PCM_S16LE_ENCODER RAWVIDEO_ENCODER FRAMECRC_MUXER PIPE_PROTOCOL FILE_PROTOCOL`。
**所以「只开 h264 解码 + mov demux」的最小构建，即使解码器在，绝大多数 h264 测试也跑不起来。**

参考输出默认取 [tests/fate-run.sh:16](../../../ffmpeg/tests/fate-run.sh#L16)
`ref=${7:-"${base}/ref/fate/${test}"}`，即 `tests/ref/fate/<测试名>`（本仓库 3983 个），失败时
`.err`/`.diff`/`.rep` 落在 `tests/data/fate/`。SAMPLES 开关在
[tests/Makefile:329-340](../../../ffmpeg/tests/Makefile#L329-L340)：只有 `ifdef SAMPLES` 才
`FATE += $(FATE_EXTERN)`，否则只打一行 warning；来源链是
`--samples=PATH`（[configure:519](../../../ffmpeg/configure#L519)）→
[configure:8711](../../../ffmpeg/configure#L8711) `SAMPLES:=${samples:-$(FATE_SAMPLES)}`，
用法见 [doc/fate.texi:43-50](../../../ffmpeg/doc/fate.texi#L43-L50)。

速查（另见 [doc/build_system.txt:22-47](../../../ffmpeg/doc/build_system.txt#L22-L47)）：
`make fate-list`（当前配置下真实存在的全部测试，tests/Makefile:361-362）、
`make fate-list-failing`（上次失败的，tests/Makefile:364-365）、
`make V=1`（打印完整命令行，doc/build_system.txt:6-8）、
`GEN=1 make fate-xxx`（重新生成参考输出，doc/build_system.txt:14-15）。

### 步骤 10：`doc/APIchanges` 与 `doc/examples`

`doc/APIchanges` 是**倒序**流水，格式固定（[doc/APIchanges:5-8](../../../ffmpeg/doc/APIchanges#L5-L8)）：
「日期 - commit hash - 库与版本 - 头文件」；首行 [doc/APIchanges:1](../../../ffmpeg/doc/APIchanges#L1)
记录全库最后一次涨版本的日期。

**判断 ABI 兼容的正确读法**：拿你的 `LIBAVCODEC_VERSION_MAJOR`（63）去 APIchanges 里找
`lavc 63.x` 条目——同 MAJOR 内全部向后兼容；一旦出现 `lavc 64.0.100` 就是断代点。反过来，
62.x 编译的程序，任何 63.x 都不是 drop-in 替代。

`doc/examples/` 是纯 API 用法示例，`decode_video.c`/`demux_decode.c` 正好覆盖 03 篇与 02 篇主链路，
两种编法见 [doc/examples/README:1-25](../../../ffmpeg/doc/examples/README#L1-L25)；源码树内
`make examples` 的目标在 [doc/examples/Makefile:38](../../../ffmpeg/doc/examples/Makefile#L38)，
且每个 example 都受 `EXAMPLES-$(CONFIG_XXX)` 门控——最小构建里可能一个都不出。

## 5. 必须回答：只带 H.264 解码 + mp4 demux 的最小 libavcodec

### 配置命令

```
./configure --disable-everything \
    --enable-decoder=h264 --enable-parser=h264 \
    --enable-demuxer=mov --enable-protocol=file \
    --disable-programs --disable-doc --disable-network --disable-autodetect \
    --disable-avdevice --disable-avfilter --disable-swscale --disable-swresample \
    --disable-encoders --disable-muxers --disable-bsfs \
    --disable-indevs --disable-outdevs --disable-hwaccels
```

四个必须解释清楚的点：

1. **`--disable-everything` 排第一**，理由见步骤 2；顺序反了整个配置失效。
2. **mp4 没有独立的 demuxer 名**。configure 里只有 `mov_demuxer`
   （[configure:3970](../../../ffmpeg/configure#L3970)），它注册的名字是
   `.p.name = "mov,mp4,m4a,3gp,3g2,mj2"`（[libavformat/mov.c:14807-14808](../../../ffmpeg/libavformat/mov.c#L14807-L14808)）。
   `--enable-demuxer=mp4` 匹配不上，只会走 [configure:4756](../../../ffmpeg/configure#L4756) 的
   `warn "Option ... did not match anything"`——**只警告、不报错，构建照样成功，
   但 mp4 根本没编进去**。这是最小构建最常见的静默失败。（`mp4_muxer` 是另一回事，
   select `mov_muxer`，[configure:3976](../../../ffmpeg/configure#L3976)。）
3. **`--enable-protocol=file` 不能省**。`--disable-everything` 会清空 `PROTOCOL_LIST`，
   没有 `file` 协议，`avformat_open_input("x.mp4")` 直接失败。
4. **`--enable-parser=h264` 建议加上**。不加也能解，但 mov 会把 H.264 标记成
   `AVSTREAM_PARSE_HEADERS`（[libavformat/mov.c:3754-3755](../../../ffmpeg/libavformat/mov.c#L3754-L3755)），
   而 [libavformat/demux.c:1671-1677](../../../ffmpeg/libavformat/demux.c#L1671-L1677) 在
   `av_parser_init` 返回 NULL 时只打一条 verbose 日志、然后把 `need_parsing` 置为
   `AVSTREAM_PARSE_NONE`。**不报错，只是时间戳可能不对**——又一个静默降级。

### 源码里被 CONFIG_ 裁掉的部分

| 层次 | 被裁的东西 | 锚点 |
| --- | --- | --- |
| Makefile 变量 / 对象 | `OBJS-$(CONFIG_*)` 共 1139 处；除 `OBJS` 的 39 个无条件对象外全部靠宏 | [libavcodec/Makefile:30-69](../../../ffmpeg/libavcodec/Makefile#L30-L69)、[:435](../../../ffmpeg/libavcodec/Makefile#L435)、[:1299](../../../ffmpeg/libavcodec/Makefile#L1299) |
| 注册表 | `codec_list.c`/`demuxer_list.c` 只含启用项，找不到就是 NULL | [configure:8924-8927](../../../ffmpeg/configure#L8924-L8927) |
| C 源码分支 | `#if CONFIG_XXX` 直接删代码块 | [h264dec.c:163-169](../../../ffmpeg/libavcodec/h264dec.c#L163-L169)、[:1056-1062](../../../ffmpeg/libavcodec/h264dec.c#L1056-L1062)、[:1212-1241](../../../ffmpeg/libavcodec/h264dec.c#L1212-L1241) |
| 跨库行为 | libavformat 按 avcodec 能力改路径：`#if CONFIG_H264_DECODER` 强制用 h264 做 probe | [demux.c:77-83](../../../ffmpeg/libavformat/demux.c#L77-L83)、[:789-794](../../../ffmpeg/libavformat/demux.c#L789-L794) |
| codec 库里的 format 对象 | `CONFIG_MOV_DEMUXER` 会让 **libavcodec** 编 `dca.o` | [libavcodec/Makefile:1147](../../../ffmpeg/libavcodec/Makefile#L1147)、[:1158](../../../ffmpeg/libavcodec/Makefile#L1158) |
| 测试 | `FATE_*` 依赖不满足的测试整个不注册，`fate-list` 里看不到 | [tests/Makefile:300-315](../../../ffmpeg/tests/Makefile#L300-L315) |

补充：`error_resilience` 是 `h264_decoder_suggest`（[configure:3190](../../../ffmpeg/configure#L3190)），
**最小构建里其实带着 error resilience**——它不是被你关掉的，是被 suggest 弱启用进来的。

## 6. 读源码时的坑

### 坑 1：`!CONFIG_X=yes` 不是笔误，是给 Makefile 的 `$(error)` 用的

关闭项写成 `!CONFIG_H264_DECODER=yes`
（[configure:910](../../../ffmpeg/configure#L910) `n = -v ? "" : "!"`），而不是干脆不写这行。
真实原因在 [tests/Makefile:94](../../../ffmpeg/tests/Makefile#L94) 的
`CHKCFG = $(if $($(1))$(!$(1)),$($(1)), $(error No such config: $(1)))`——
`$(CONFIG_X)` 和 `$(!CONFIG_X)` **两个都为空**时走到 else → **`$(error)` 硬失败**。

我用最小 make 文件复现过：写着 `!CONFIG_MPEG4_DECODER=yes`（即关闭）→
`$(!CONFIG_MPEG4_DECODER)`=`yes` → 通过、测试跳过；符号**完全不存在** →
`*** No such config: CONFIG_H264_PARSER。 停止。`。所以 `!` 前缀同时编码两件事：
「它被关掉了」和「它仍是已知符号」。**手写 config.mak 或裁剪测试时，删掉关闭项会让
`make fate` 报错而不是跳过。**

### 坑 2：`#ifdef CONFIG_X` 和 `#if CONFIG_X` 语义相反

`print_config` 对 `.h` 输出 `#define CONFIG_X 0`——**0 也是定义了的**。于是 `#if CONFIG_X`
→ 0，正确跳过；而 `#ifdef CONFIG_X` → **真**，代码被编进去，链接期才炸。全仓库 `.c/.h` 里
`#if CONFIG_` 有 **1906 处**（`grep -rn '#if CONFIG_' --include=*.c --include=*.h .`），
`#ifdef CONFIG_` 只有 **1 处**：
[libavcodec/d3d12va_encode_av1.c:1481](../../../ffmpeg/libavcodec/d3d12va_encode_av1.c#L1481)。
那处恰好能工作，是因为 `.get_coded_data` 是函数指针赋值、缺失只是为 NULL；照抄到别处就是灾难。
**读到 `#ifdef CONFIG_` 要当成 bug 信号。** `configure` 在
[configure:7928](../../../ffmpeg/configure#L7928) 探测 `-Wundef`，未定义宏会**告警**——唯一防线，
不是错误。

### 坑 3：`config_components.h` 不 include `config.h`，你拿到哪个宏取决于包含链

`config_components.h` 的模板（[configure:8782-8786](../../../ffmpeg/configure#L8782-L8786)）
只有 include guard，**没有** `#include "config.h"`，两个头是平行的。而 [libavcodec/h264dec.c:30](../../../ffmpeg/libavcodec/h264dec.c#L30) 只写了
`#include "config_components.h"`，却在 [libavcodec/h264dec.c:163](../../../ffmpeg/libavcodec/h264dec.c#L163)
用了 `CONFIG_ERROR_RESILIENCE`——后者属于 `$CONFIG_LIST`
（[configure:8767](../../../ffmpeg/configure#L8767)），只在 `config.h` 里。它能编译，是因为
[libavcodec/h264dec.c:41](../../../ffmpeg/libavcodec/h264dec.c#L41) 又包含了 `internal.h`，
而 [libavcodec/internal.h:31](../../../ffmpeg/libavcodec/internal.h#L31) `#include "config.h"`。

**结论**：判断某个 `CONFIG_X` 会不会被定义，不能只看 include 列表第一行，要顺整条链找
`config.h`（同类隐式入口还有 `libavutil/internal.h:42`、`libavutil/common.h:47-53`）。反向陷阱：
`HAVE_AV_CONFIG_H` 只在**库内对象**上定义
（[ffbuild/library.mak:26-27](../../../ffmpeg/ffbuild/library.mak#L26-L27)），所以
`libavutil/common.h`/`intreadwrite.h` 里的 `#ifdef HAVE_AV_CONFIG_H` 分支只对 FFmpeg 自己编的
文件生效；你的程序包含同样的头，走的是另一条路。

### 坑 4：目录与库不是一一对应的

[libavcodec/Makefile:1147](../../../ffmpeg/libavcodec/Makefile#L1147)
`OBJS-$(CONFIG_MOV_DEMUXER) += dca.o dca_sample_rate_tab.o`——一个 **format** 开关
决定 **codec 库**编哪些对象。`STLIBOBJS-$(CONFIG_ISO_MEDIA)`
（[libavcodec/Makefile:1152](../../../ffmpeg/libavcodec/Makefile#L1152)）还分静态/共享两条路。
「这个文件属于哪个库」只能看它在哪个 `Makefile` 的 `OBJS` 里，不能按目录名推断用途。

同理 `ffbuild/common.mak` 有 `ifndef SUBDIR` 守卫（[ffbuild/common.mak:5](../../../ffmpeg/ffbuild/common.mak#L5)）——
顶层那次 include 和每个子目录 include 的是**同一个文件**，走的却是不同分支。
读 `common.mak` 前必须先确认自己站在哪个 `SUBDIR` 语境。

### 坑 5：`--disable-everything` 之后 `make fate` 不报错，只是几乎什么都不跑

`fate::` 的 recipe 就是 `@echo "warning: only a subset..."`
（[tests/Makefile:334-335](../../../ffmpeg/tests/Makefile#L334-L335)），`SAMPLES` 未定义时
`FATE_EXTERN` 整个不追加（[tests/Makefile:329-330](../../../ffmpeg/tests/Makefile#L329-L330)）。
最小构建下 `make fate` 可能「成功」但只跑了十几个纯 CPU 测试。**要用
`make fate-list | wc -l` 对比确认，不能只看退出码。**

另外不存在 `fate-%` 通配规则（`tests/Makefile` 里没有任何 `fate-%:` 模式规则），所以
`make fate-h264-lossless` 在没启用 h264 的配置里得到的是 `No rule to make target`，
而不是 SAMPLES 缺失那种「requires external samples」——两种失败长得完全不同。

### 坑 6（未确认）：`--help` 文本与实际可选项不完全同步

`--help` 段落是 [configure:60](../../../ffmpeg/configure#L60) 起手写的 heredoc，而选项真正被接受靠
[configure:4760-4770](../../../ffmpeg/configure#L4760-L4770) 查 `$CMDLINE_SELECT` 和 `$COMPONENT_LIST`，
两者是维护中的两份数据。**我没有逐条比对 187 个 `enable-` 选项与 help 文本的差集，故标「未确认」**；
精确清单请以 `--list-decoders`/`--list-demuxers` 等运行时列表为准。

## 7. handoff：怎么验证你读的代码确实在被编译

给全体一句提醒：**「我读了这个函数」和「这个函数在我这个构建里存在」是两件事。**
下面四步从便宜到贵，任何一篇文档的作者都该至少做完前两步。

### 第一步：查开关（不编译，几秒钟）

```bash
sed -n 's/^[^#]*extern const.*FFCodec *ff_\([^ ]*\)_decoder;/\1/p' libavcodec/allcodecs.c | grep h264
grep -n '^h264_decoder_select=\|^h264_decoder_suggest=' configure      # suggest 是弱的，可能被关
for s in bswapdsp cabac golomb h264dsp h264parse h264_sei videodsp; do
    U=$(echo $s | tr a-z A-Z); grep -n "OBJS-\$(CONFIG_$U)" libavcodec/Makefile
done
```

### 第二步：查生成物（不编译）

```bash
grep -n '^#define CONFIG_H264_DECODER' config.h config_components.h
grep -n '^\(!\)\?CONFIG_H264_DECODER'  ffbuild/config.mak
grep -n 'ff_h264_decoder\|ff_mov_demuxer' libavcodec/codec_list.c libavformat/demuxer_list.c
```

**判据**：`config_components.h` 里是 `1`、`config.mak` 里是 `CONFIG_H264_DECODER=yes`、
`codec_list.c` 里有 `&ff_h264_decoder,` —— 三条同时成立才算「真的在这个构建里」。

### 第三步：让 make 自己说（不产生完整构建）

```bash
make -n libavcodec/h264dec.o          # 这个对象在不在 OBJS 里
make libavcodec/h264dec.o && nm libavcodec/h264dec.o | grep h264_decode_frame
```

`make -n` 无输出通常意味「已是最新」，强制看命令行用 `make -Bn`。

### 第四步：查最终产物（最可信）

```bash
ar t libavcodec/libavcodec.a | grep -E 'h264dec|h264_cabac|h264_slice'
nm -D --defined-only libavcodec/libavcodec.so.63 | grep avcodec_find_decoder
objdump -p libavcodec/libavcodec.so.63 | grep SONAME
```

`ar t` 是唯一能同时回答「这个文件被编了吗」和「它进了哪个库」的检查——对付坑 4 尤其有用。

### 交叉检查清单（可贴到每篇文档的 handoff）

| 断言 | 最小验证 |
| --- | --- |
| 「这个 .c 参与构建」 | `grep OBJS-$(CONFIG_X) libavcodec/Makefile` + `ar t` |
| 「这个 #if 分支会生效」 | `grep '#define CONFIG_X' config.h config_components.h` |
| 「这个 API 在当前版本存在」 | `grep -n 'lavc 63\.' doc/APIchanges` |
| 「这套结构体布局可跨版本」 | 比对两版 `version_major.h` 的 MAJOR 是否相同 |
| 「这个测试覆盖该路径」 | `make fate-list \| grep` + 读 `tests/ref/fate/<name>` |

若你文档描述的路径对应的测试在 `fate-list` 里根本不存在，**大概率是那条路径被你这个配置的
`CONFIG_` 裁掉了**——此时文档必须标注「以下分析基于默认配置，最小构建下不成立」。
