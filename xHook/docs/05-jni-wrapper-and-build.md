---
doc_id: FLOW-05
title: JNI 桥、Java Wrapper、biz/test 示例与构建
owner: jni-build
status: done
confidence: high
generated_at: 2026-12-24
source_root: /home/edwin/SourceCode/xHook
source_rev: 391d0c410362
---

# FLOW-05 · JNI 桥、Java Wrapper、biz/test 示例与构建

## 1. 一句话总览

xHook 的 native 库是 `libxhook.so`；Java 侧提供 `XHook` 单例（加载库 + 转发
refresh/clear/debug/SFP 开关）和 `NativeHandler`（4 个 native 方法），经 `xh_jni.c`
转到 `xhook_*` 公共 C API。**Java 层没有 register/ignore 的包装**，注册 hook 通常在
业务 native 库（示例 `libbiz.so`）里直接调用 `xhook_register/xhook_ignore`。
`xhookwrapper` 用三个模块（app/biz/xhook）和一次“先注册→refresh→加载目标库→再 refresh”
的演示说明接入顺序。本文不展开 native 的注册/刷新/ELF 细节（FLOW-01~04）。

## 2. 时序图

```mermaid
sequenceDiagram
    autonumber
    participant MA as MainActivity
    participant XH as XHook.java
    participant NH as xhook.NativeHandler
    participant JNI as xh_jni.c
    participant CORE as xhook.c/xh_core.c
    participant Biz as libbiz.so
    participant Test as libtest.so

    MA->>XH: init(applicationContext)
    XH->>XH: System.loadLibrary("xhook")（失败则 System.load(<data>/lib/libxhook.so)）
    MA->>XH: isInited()
    MA->>Biz: Biz.init() -> System.loadLibrary("biz")
    MA->>Biz: Biz.start() -> NativeHandler.start()
    Biz->>CORE: xhook_register ×3 + xhook_ignore ×2
    MA->>XH: refresh(false)
    XH->>NH: refresh(async)
    NH->>JNI: Java_..._refresh
    JNI->>CORE: xhook_refresh(0)
    MA->>Test: Test.init() -> System.loadLibrary("test")
    MA->>Test: Test.start() -> NativeHandler.start()
    Test->>Test: 启动线程循环调用 __android_log_print
    MA->>XH: refresh(false) 再次扫描新加载的 libtest.so
    MA->>XH: 后台线程每 5s refresh(true)
```

## 3. 分阶段详解

### 3.1 JNI 导出

`xh_jni.c` 用宏 `JNI_API_DEF(f) Java_com_qiyi_xhook_NativeHandler_##f` 生成 4 个导出：

- `refresh(env,obj,jboolean async)` → `xhook_refresh(async?1:0)`，返回 jint；
- `clear` → `xhook_clear()`；
- `enableDebug` → `xhook_enable_debug(flag?1:0)`；
- `enableSigSegvProtection` → `xhook_enable_sigsegv_protection(flag?1:0)`：
  [xh_jni.c:27-59](../../../xHook/libxhook/jni/xh_jni.c#L27-L59)。

`xhookwrapper/xhook` 的 `NativeHandler.java` 对应 4 个 native 声明（refresh 返回 int，
其他 void）：[NativeHandler.java:7-24](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/NativeHandler.java#L7-L24)。

### 3.2 Java `XHook` 包装

`XHook` 是静态单例，`inited` 初始 false：

- `init(Context)`：若已初始化返回 true；先 `System.loadLibrary("xhook")`，异常时再尝试
  `ctx.getFilesDir().getParent()+"/lib/libxhook.so"`；都失败返回 false：
  [XHook.java:10-52](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/XHook.java#L10-L52)。
- `refresh(boolean async)`、`clear()`、`enableDebug(boolean)`、
  `enableSigSegvProtection(boolean)`：只有 `inited` 为真才调用 `NativeHandler`，捕获
  Throwable 并打 Android `Log.e`；注意 Java 侧 `refresh` 声明是 `void`，丢弃了 native 的
  int 返回值：
  [XHook.java:59-121](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/XHook.java#L59-L121)。

### 3.3 `MainActivity` 的接入顺序

[MainActivity.java:10-57](../../../xHook/xhookwrapper/app/src/main/java/com/qiyi/xhookwrapper/MainActivity.java#L10-L57)：

1. `XHook.getInstance().init(getApplicationContext())`；`isInited()` 为 false 直接 return；
2. 注释掉的两个开关：`enableDebug(true)` 默认关闭；`enableSigSegvProtection(false)` 默认开启；
3. `Biz.getInstance().init()`（加载 `libbiz.so`）→ `Biz.start()`（JNI 调 `biz.c` 的
   `Java_com_qiyi_biz_NativeHandler_start`），在 native 里注册 3 条 hook + 2 条 ignore；
4. `XHook.refresh(false)`：此时系统中已加载的匹配 SO（`^/system/.*\\.so$`、`^/vendor/.*\\.so$`）
   先被 hook；
5. `Test.getInstance().init()`（加载 `libtest.so`）→ `Test.start()` 启动 `test.c` 的工作线程；
6. `Thread.sleep(200)` 等待 libtest 加载稳定，再 `XHook.refresh(false)`：这次能扫描到刚刚
   加载的 `libtest.so`，hook 它的 `__android_log_print` 调用；
7. 新线程每 5s 调用 `XHook.refresh(true)`（异步），覆盖后续 `System.loadLibrary`/`System.load`
   的动态库。

### 3.4 `libbiz` 与 `libtest` 示例

- `libbiz/jni/biz.c` 的 `Java_com_qiyi_biz_NativeHandler_start` 注册
  `^/system/.*\\.so$`、`^/vendor/.*\\.so$`、`.*/libtest\\.so$` 三条
  `__android_log_print` hook，并 ignore `liblog.so` 的该符号、ignore `libjavacore.so` 的全部
  hooks：
  [biz.c:36-48](../../../xHook/libbiz/jni/biz.c#L36-L48)。
- `libtest/jni/test.c` 在 `new_thread_func` 中每秒以 4 种形态调用
  `__android_log_print`：直接调用、全局函数指针、局部函数指针、局部函数指针2（注释称
  -O0 下 local ptr2 必然失败）：
  [test.c:6-36](../../../xHook/libtest/jni/test.c#L6-L36)。
- `Biz.java`/`Test.java` 各自在 `init()` 里 `System.loadLibrary`，`start()` 转发给各自
  `NativeHandler` 的 native start；`Biz.start`/`Test.start` 对应的 JNI 函数分别在上面两个
  C 文件：
  [Biz.java:7-23](../../../xHook/xhookwrapper/biz/src/main/java/com/qiyi/biz/Biz.java#L7-L23)、
  [Test.java:7-23](../../../xHook/xhookwrapper/app/src/main/java/com/qiyi/test/Test.java#L7-L23)。

### 3.5 构建脚本

- `build_libs.sh` 依次 `ndk-build -C ./libxhook/jni`、`./libbiz/jni`、`./libtest/jni`：
  [build_libs.sh:1-5](../../../xHook/build_libs.sh#L1-L5)。
- `libxhook/jni/Android.mk`：`LOCAL_MODULE=xhook`，源文件 xhook.c/xh_core.c/xh_elf.c/
  xh_jni.c/xh_log.c/xh_util.c/xh_version.c，`-Wall -Wextra -Werror -fvisibility=hidden`、
  `-std=c11`、`-llog`、`BUILD_SHARED_LIBRARY`；`Application.mk` 指定 5 个 ABI 和
  `APP_PLATFORM := android-14`：
  [Android.mk:1-16](../../../xHook/libxhook/jni/Android.mk#L1-L16)、
  [Application.mk:1-2](../../../xHook/libxhook/jni/Application.mk#L1-L2)。
- `install_libs.sh` 在每个 ABI 下建 `xhookwrapper/{xhook,biz,app}/libs/<abi>` 并
  `cp -f` 三个 `.so`；`xhookwrapper/settings.gradle` include `:app/:xhook/:biz`；
  app/xhook/biz 的 `build.gradle` 都设 `compileSdkVersion 29`、`minSdkVersion 14`、
  `targetSdkVersion 29`、`jniLibs.srcDirs = ['libs']`：
  [install_libs.sh:1-37](../../../xHook/install_libs.sh#L1-L37)、
  [settings.gradle:1](../../../xHook/xhookwrapper/settings.gradle#L1)、
  [app/build.gradle:1-31](../../../xHook/xhookwrapper/app/build.gradle#L1-L31)。

## 4. 关键数据结构

| 接口/字段 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `JNI_API_DEF` | [xh_jni.c:27](../../../xHook/libxhook/jni/xh_jni.c#L27) | JNI 函数名前缀宏 |
| `XHook.init` | [XHook.java:34](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/XHook.java#L34) | 加载 libxhook + 设置 inited |
| `NativeHandler.refresh` | [NativeHandler.java:17](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/NativeHandler.java#L17) | Java→native refresh 声明 |
| `MainActivity.onCreate` | [MainActivity.java:10](../../../xHook/xhookwrapper/app/src/main/java/com/qiyi/xhookwrapper/MainActivity.java#L10) | 演示接入顺序 |
| `Java_com_qiyi_biz_NativeHandler_start` | [biz.c:36](../../../xHook/libbiz/jni/biz.c#L36) | 注册/ignore 示例 |
| `Java_com_qiyi_test_NativeHandler_start` | [test.c:29](../../../xHook/libtest/jni/test.c#L29) | 调用点示例 |

## 5. 读源码时的坑

1. **Java `XHook` 没有 register/ignore API**：`xh_jni.c` 只导出 refresh/clear/debug/SFP，
   `XHook.java` 也对应只有这些方法；想注册 hook 必须在自己的 native 库（如 `biz.c`）直接
   调 `xhook_register`/`xhook_ignore`。只看 Java 代码会误以为调用 `XHook.refresh` 就能 hook。
   证据：[xh_jni.c:27-59](../../../xHook/libxhook/jni/xh_jni.c#L27-L59)、
   [XHook.java:59-121](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/XHook.java#L59-L121)、
   [biz.c:41-47](../../../xHook/libbiz/jni/biz.c#L41-L47)。
2. **`XHook.refresh` 的 Java 返回类型是 void**：native `refresh` 返回 jint（0/错误码），
   但 `XHook.java` 的 `refresh` 声明为 `void` 且不读取结果；所以 Java 侧无法知道
   `xhook_refresh` 是否返回错误（例如 `xh_core_init_once` 失败）。
   证据：[NativeHandler.java:17](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/NativeHandler.java#L17)、
   [XHook.java:59-73](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/XHook.java#L59-L73)。
3. **示例顺序里 `refresh` 至少需要两次**：第一次 refresh 在 `Test.init()`（加载 libtest.so）
   之前，只能 hook 当时已加载的系统/厂商库；第二次 refresh 才扫描到刚加载的 libtest.so。
   若只调用一次，libtest 的 PLT 不会被替换。
   证据：[MainActivity.java:23-39](../../../xHook/xhookwrapper/app/src/main/java/com/qiyi/xhookwrapper/MainActivity.java#L23-L39)。
4. **`XHook.init` 的兜底路径依赖应用包路径**：`ctx.getFilesDir().getParent() + "/lib/libxhook.so"`
   是 `/data/user/0/<pkg>/lib/libxhook.so` 形式，而非标准的 `nativeLibraryDir` 拼接；
   若设备把 native 库放在其他位置，第二次 `System.load` 也可能失败，最终只打 Log.e 返回
   false。
   证据：[XHook.java:39-51](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/XHook.java#L39-L51)。

## 6. 与其他流程的衔接

| 方向 | 对方 | 传递内容 | 锚点 |
| --- | --- | --- | --- |
| out | FLOW-01 | `xh_jni.c` 的 refresh/clear 直接进入 `xh_core_*` | H-JNI-CORE |
| out | FLOW-01 | `biz.c` 的 register/ignore 通过 `xhook.c` 入队 | H-API-CORE |
| in | FLOW-04 | debug/SFP 开关经 JNI 调到 `xh_core.c` | H-SFP-HANDLER |

## 7. 锚点表

| 符号 | 文件:行号 | 作用 |
| --- | --- | --- |
| `JNI_API_DEF` | [xh_jni.c:27](../../../xHook/libxhook/jni/xh_jni.c#L27) | JNI 导出宏 |
| `JNI_API_DEF(refresh)` | [xh_jni.c:29](../../../xHook/libxhook/jni/xh_jni.c#L29) | Java refresh 桥接 |
| `XHook.init` | [XHook.java:34](../../../xHook/xhookwrapper/xhook/src/main/java/com/qiyi/xhook/XHook.java#L34) | 加载库 |
| `MainActivity.onCreate` | [MainActivity.java:10](../../../xHook/xhookwrapper/app/src/main/java/com/qiyi/xhookwrapper/MainActivity.java#L10) | 示例接入顺序 |
| `biz.c start` | [biz.c:36](../../../xHook/libbiz/jni/biz.c#L36) | 示例注册/ignore |
| `test.c start` | [test.c:29](../../../xHook/libtest/jni/test.c#L29) | 示例目标调用 |
| `build_libs.sh` | [build_libs.sh:3](../../../xHook/build_libs.sh#L3) | NDK 构建入口 |
| `Android.mk` | [Android.mk:1](../../../xHook/libxhook/jni/Android.mk#L1) | libxhook 编译配置 |
