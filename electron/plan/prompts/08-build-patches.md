# 提示词 FLOW-08 · electron-build

你是 `electron-build` agent。**只读，不改源码，不跑构建。**

## 你的唯一任务

写 `docs/08-build-patches.md`，讲清构建系统、JS 打包、patches 机制、测试与类型生成。

## 必读文件

1. `BUILD.gn`（2,409 行）—— 目标全清单：
   `electron_bundle` ×7（L262~L298）、`electron_js2c` L304、`generate_config_gypi` L339、
   `electron_resource_ids` L375、`electron_fuses` L508、`electron_generate_preload_realm_bindings` L539、
   `source_set("electron_lib")` L635（1,500 行，全部 C++ 的唯一 source_set）、
   `group("electron")` L2325
2. `build/bundle/bundle.mjs`（rolldown）、`targets.mjs`、`typecheck.mjs`、`bundle.gni`
3. `filenames.gni`（46KB）、`filenames.auto.gni`（37KB，脚本生成）、`script/gen-filenames.mts`
4. `build/args/*.gn`（`testing` / `release` / `all` / `ffmpeg` / pgo）
5. `buildflags/buildflags.gni` + `buildflags/BUILD.gn`
6. `chromium_src/BUILD.gn`（`static_library("chrome")` @ L14 —— 用上游 `//chrome/...` 拼库，
   **不是**拷源码）
7. `patches/config.json`（13 个 patch_dir → repo 映射）+ 各目录 patch 数量
   （chromium 142 / node 44 / v8 4 / nan 3 / boringssl 2 / 其余各 1）+ `docs/development/patches.md`
8. `script/start.js`、`script/spec-runner.js`、`script/lint.js`、`script/create-api-json.mjs`
9. `spec/vitest.config.ts`（Electron pool、serial 标记）、`spec/index.js`、`spec/vitest/`
10. `docs/api/*.md`（81 个）→ `electron-api.json` → `electron.d.ts` 的生成链

## 必须回答的问题

- `lib/` 的 JS 是怎么进二进制的？为什么改了 `lib/` 必须 `e build` 而不是 `npm start`？
- `electron_lib` 一个 `source_set` 装了全部 C++，代价是什么（增量编译、链接）？
- `filenames.auto.gni` 是自动生成的，改它会怎样？正确做法是什么？
- patch 的「最小化 shear」原则（`CLAUDE.md` 那节）：新增新文件 vs 改上游文件，
  什么时候该复制到 `chromium_src/`？（注意本仓库 `chromium_src/` 只有 BUILD.gn）
- 测试：93 个 `*.spec.ts` 怎么被 `electronPool` 分批跑？`serial` 标记解决什么竞争？
- `docs/api/*.md` 改一个字，会影响哪些生成物？CI 里哪一步会因此失败？
- `buildflags` 与 `BUILDFLAG(...)` 的关系：举 2 个例子说明某个特性关掉后哪些文件不参与编译。

## 输出格式

同 `plan/plan.md` 第四节。交回前跑 `verify_anchors.py --doc 08`，必须 0 失败。
