# 提示词 FLOW-02 · electron-binding

你是 `electron-binding` agent。**只读，不改源码。**

## 你的唯一任务

写 `docs/02-native-js-bridge.md`，讲清「C++ 对象怎么变成 JS 里的 `require('electron')`」。

## 必读文件

1. `shell/common/node_bindings.cc`（1,260 行）—— 五张 `V(...)` 表（L66 / L105 / L116 / L130 / L137）、
   `RegisterBuiltinBindings` L602、`Initialize` L689、`SetUpIsolate` L765、
   `CreateEnvironment` L834/L967、`LoadEnvironment` L1001、`ProcessType` L1050、`JoinAppCode` L1111
2. `shell/common/node_bindings.h`（`class NodeBindings` @ L132）
3. `shell/common/js2c_bundle_ids.h` 全文（7 个 bundle id + params）
4. `shell/common/node_util.cc:53` `CompileAndCall`；`shell/common/node_natives_code_cache.cc`
5. `shell/common/gin_helper/`（59 个文件）重点：
   `wrappable.h:22`、`event_emitter.h:19`、`object_template_builder.h:23`、
   `node_event_emitter.cc`（1,566 行）、`destroyable.h`、`handle.h`、`callback.h`
6. `shell/common/gin_converters/`（46 个文件）—— 挑 3 个代表性转换器读懂即可
7. `lib/browser/api/module-list.ts`（40 条）、`lib/renderer/api/module-list.ts`（6 条）、
   `lib/common/api/module-list.ts`（2 条）、`lib/utility/api/module-list.ts`（4 条）
8. `lib/*/api/exports/electron.ts` 四个文件
9. `build/bundle/targets.mjs`（7 个 target 的参数语义）

## 必须回答的问题

- 三层绑定（宏定义 54 处 / 注册表 56 条 / JS module-list）之间的**字符串契约**是什么？
  拼错在哪一步暴露？（编译期 / 启动期 / 首次 require）
- `ELECTRON_BROWSER_BINDINGS` 37 条里，哪几条同时出现在 UTILITY 表里？为什么？
- `_linkedBinding` 与 `require('electron')` 的差别：前者给什么、后者多包装了什么？
- 7 个 js2c bundle 与 4 种进程类型的映射关系（`ProcessType()` → `bundle_id`）。
- `gin_helper::Wrappable` / `EventEmitter` / `ObjectTemplateBuilder` 各自解决什么问题？
  为什么不用原生 `ObjectTemplate`？
- V8 code cache（`electron_natives_codecache_main.cc`）为什么要求 bundle id + params 完全一致？

## 输出格式

同 `plan/plan.md` 第四节。交回前跑
`python3 .../plan/verify_anchors.py --doc 02`，必须 0 失败。
