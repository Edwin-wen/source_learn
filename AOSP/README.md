# AOSP_Learn

Pixel 5a（`barbet`）的 AOSP 14 源码学习笔记与构建脚手架。

本仓库**不含 AOSP 源码**（96 GB，1355 个项目），只收录两类内容：

1. **运行时关键流程的源码分析文档** —— 每条结论都带 `file:line`，可机械校验
2. **编译与烧录脚本** —— 以及让它们在任意位置可用的包装器

---

## 一、这套文档解决什么问题

AOSP 代码量大（`frameworks/base` 单目录 2.2 GB，`ActivityManagerService.java` 就有 20876 行），
网上的分析资料大多基于 Android 11/12/13，与本树的 `android-14.0.0_r75` 差异很大。

这套文档的特点是：

- **以本树实测代码为准**，不引用网上结论
- **每条结论都标注 `file:line`**，1206 条锚点 + 28 张图全部经脚本校验
- **7 条流程有明确的接口契约**，跨文档引用不会断链
- **明确标出「本树查不到」的内容**，不用推测填充（共 36 条 open_questions）

---

## 二、文档导航

从 **[docs/flow/INDEX.md](docs/flow/INDEX.md)** 开始，那里有完整索引、衔接图和按场景的阅读路径。

| 文档 | 内容 | 行数 | 锚点 |
| --- | --- | ---: | ---: |
| [00-overview.md](docs/flow/00-overview.md) | 全链路总览 + 系统级时序图 | — | — |
| [01-boot-init.md](docs/flow/01-boot-init.md) | 上电 → init 三阶段 → zygote 拉起 | 515 | 53 |
| [02-zygote-process.md](docs/flow/02-zygote-process.md) | fork → 进程诞生 → attachApplication | 550 | 79 |
| [03-activity-launch.md](docs/flow/03-activity-launch.md) | startActivity → 生命周期回调 | 449 | 85 |
| [04-binder-ipc.md](docs/flow/04-binder-ipc.md) | 一次 Binder 事务的完整路径 | 491 | 74 |
| [05-display-render.md](docs/flow/05-display-render.md) | vsync → 绘制 → 合成 → 上屏 | 534 | 74 |
| [06-input.md](docs/flow/06-input.md) | 触摸 → 事件分发 → App 收到 | 497 | 47 |
| [07-build-image.md](docs/flow/07-build-image.md) | 脚本 → Soong/Kati → 镜像 → flashall | 542 | 73 |

```
docs/flow/
├── _contract.md          流程边界 + 8 个接口锚点 + 文档格式契约
├── INDEX.md              总索引（从这里开始）
├── 00-overview.md        全链路总览
├── _audit.md             锚点校验报告（脚本生成）
├── verify_anchors.py     锚点校验脚本（Python，零依赖）
├── verify_mermaid.mjs    图表语法校验脚本（Node）
├── render_mermaid.mjs    mermaid → PNG 渲染脚本
├── insert_images.py      把图片插入文档（源码折叠进 details）
├── images/               28 张渲染好的流程图 PNG
├── README-verify.md      两个校验工具的用法说明
└── 01 ~ 07              七条流程正文
```

---

## 三、构建与烧录

### 3.1 环境要求

| 项 | 值 |
| --- | --- |
| AOSP 版本 | `android-14.0.0_r75` |
| 设备 | Pixel 5a（`barbet`） |
| 构建目标 | `aosp_barbet-trunk_staging-eng` |
| 主机 | Ubuntu 24.04，`git 2.43`，`repo 2.51` |
| 磁盘 | 源码 ~96 G + `out/` ~110 G + `.repo/` ~156 G + ccache |

### 3.2 脚本说明

`scripts/buildandinstall/` 下是**原件**，与 AOSP 源码根目录里的版本逐字节相同。
它们原本按「位于 AOSP 根目录、用 `$PWD` 取路径」编写，所以**不能直接在本仓库里执行**。

| 脚本 | 作用 |
| --- | --- |
| `buildPixel5a.sh` | 主力编译：ccache + lunch + `make -j$(nproc)` |
| `installImage.sh` | 烧录：`adb reboot bootloader` + `fastboot flashall -w` |
| `initBuildEnv.sh` | 只初始化 ccache 环境，不编译 |
| `initEnv.sh` | 初始化模拟器环境（x86_64），不编译 |
| `buildSim.sh` | 编译模拟器版本 |
| **`run-in-aosp.sh`** | **包装器：自动定位 AOSP 根目录后调用上述任一脚本** |

### 3.3 用法

**推荐用包装器**（可放在任意位置）：

```bash
# 自动向上查找含 build/envsetup.sh 的目录
./scripts/buildandinstall/run-in-aosp.sh buildPixel5a.sh

# 或显式指定 AOSP 根目录
AOSP_ROOT=/home/edwin/AOSP/aosp ./scripts/buildandinstall/run-in-aosp.sh installImage.sh
```

**或者手动 cd 到 AOSP 根目录后直接执行原件**：

```bash
cd /path/to/aosp
bash /path/to/AOSP_Learn/scripts/buildandinstall/buildPixel5a.sh
bash /path/to/AOSP_Learn/scripts/buildandinstall/installImage.sh
```

### 3.4 两个容易踩的坑

1. **`ccache` 必须设 `CCACHE_EXEC`**。只设 `USE_CCACHE=1` 不生效，
   [`build/make/core/ccache.mk:31`](../../../AOSP/aosp/build/make/core/ccache.mk#L31) 会先判断 `CCACHE_EXEC` 是否非空。脚本已包含。
2. **`fastboot flashall -w` 只擦 3 个分区**：`userdata`、`cache`、`metadata`
   （[`fastboot.cpp:2607`](../../../AOSP/aosp/system/core/fastboot/fastboot.cpp#L2607) 硬编码），不是擦全盘。

---

## 三之二、图片形式的流程图

GitHub 手机版**不渲染 mermaid**，所以每张图都渲染成 PNG 插在文档里，
源码折叠在 `<details>` 里——手机上直接看图片，要改图再展开源码。

```bash
cd docs/flow
npm install                    # 首次
node render_mermaid.mjs --all  # 渲染全部（需本地 Chrome）
python3 insert_images.py       # 插入文档
```

详见 [docs/flow/README-verify.md](docs/flow/README-verify.md)。

## 四、校验文档

所有文档都经过**两道机械校验**，可随时重跑。完整说明见
[docs/flow/README-verify.md](docs/flow/README-verify.md)。

| 脚本 | 检查什么 | 依赖 |
| --- | --- | --- |
| `verify_anchors.py` | 每条 `file:line` 锚点是否真实 | Python 3（无第三方库） |
| `verify_mermaid.mjs` | 每张 mermaid 图语法是否可渲染 | Node 18+、`npm install` |

### 4.1 锚点校验

所有文档的 `file:line` 都可以机械复验：

```bash
# 在 AOSP 源码树内（或指定 AOSP_ROOT）
python3 docs/flow/verify_anchors.py

# 显式指定源码根
python3 docs/flow/verify_anchors.py /path/to/aosp
AOSP_ROOT=/path/to/aosp python3 docs/flow/verify_anchors.py
```

脚本会逐条读取每个 `文件:行号` 的第 N 行，检查声明的符号是否真的在那里，
并把结果写入 `docs/flow/_audit.md`。

**当前状态：1206 条锚点，1206 通过，0 失败。**

> 说明：本仓库本身不含 AOSP 源码，所以校验脚本需要能找到源码树才能运行。
> 找不到时脚本会明确提示，不会静默给出错误结果。

### 4.2 图表语法校验

```bash
cd docs/flow && npm install     # 首次
node docs/flow/verify_mermaid.mjs
```

mermaid 的语法陷阱靠肉眼看代码块配对发现不了。已遇到的真实案例：
**stateDiagram 的迁移标签里不能有半角冒号**（`X --> Y: 标签:1386` 会解析中断，
必须用全角 `：`）。这个错误最初被漏掉，直到引入真实解析器才发现。

**当前状态：28 张图，28 通过，0 失败。**

---

## 五、几个被纠正的常见误解

这些结论都与流传较广的说法相反，均已在文档中标注依据：

| 常见说法 | 本树实际情况 | 出处 |
| --- | --- | --- |
| 子进程在 `handleChildProc` 里 `_exit` | 本树没有，靠 `mIsForkChild` 控制流提前 return + `Looper.loop()` 阻塞 | [02](docs/flow/02-zygote-process.md) |
| 一次 Binder 事务限 1 MB | 是**每进程 1 MB 且所有并发事务共享** | [04](docs/flow/04-binder-ipc.md) |
| `Binder.checkParcel` 的 800 KB 检查生效 | `CHECK_PARCEL_SIZE=false`，是死代码 | [04](docs/flow/04-binder-ipc.md) |
| 超时 trace 在 `/data/anr/app_slow*` | `logAppTooSlow` 被 `if (true ... Build.IS_USER) return;` 短路，永不落盘 | [03](docs/flow/03-activity-launch.md) |
| ANR 输入超时固定 5000 ms | 是 `5000ms × ro.hw_timeout_multiplier`，且可被 WMS 覆盖 | [06](docs/flow/06-input.md) |
| zygote 运行时是 permissive | policy 加载后即 enforcing | [01](docs/flow/01-boot-init.md) |
| barbet 会生成 `super.img` | `PRODUCT_BUILD_SUPER_PARTITION := false`，只有 `super_empty.img` | [07](docs/flow/07-build-image.md) |
| 渲染的 dequeue/queue 是 Binder 调用 | BLAST 下在应用进程内完成，不是 Binder | [05](docs/flow/05-display-render.md) |

---

## 六、已知局限

- 锚点校验只验证「该行确实有这个名字」，**不验证对该代码的解读是否正确**
- 本树**不含内核源码**，涉及 Binder 驱动内部结构的结论只能做符号级佐证，
  已在 [04](docs/flow/04-binder-ipc.md) 明确标注
- 36 条 open_questions 集中在两类：需要实机验证的（HWC 策略、phase offset 实测值）
  和本树不含源码的（`drivers/android/binder.c`）

---

## License

[MIT](LICENSE)
