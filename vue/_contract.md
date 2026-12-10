# Vue 3 源码梳理契约（_contract.md）

> 本文件在启动任何子 Agent **之前**冻结，子 Agent 不得修改。
> 源码根：`/home/edwin/SourceCode/vue`
> 版本：`3.5.47`（`package.json`）· 分支 `main` · commit `5cef53d1a8de26cde91e4d2ee0ac26104875679e`
> 文档根：`/home/edwin/SourceCode/source_learn/vue/docs/`

> **契约修订记录**
> - v1.1：补入 `H-SFC-TO-COMPONENT`（FLOW-07 → FLOW-05），原契约缺这条缝，
>   `compileScript` 产出的 `setup()` 无落点。
> - v1.2：第三节实验约定改用 `--experimental-transform-types`，并登记无后缀导入的坑。
>   原因：FLOW-01 实测 `--experimental-strip-types` 在本树报 `ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX`。
>   同批更正：`reactive` 的缓存 WeakMap 是四个不是三个（[`reactive.ts:26/27/31/32`](../../vue/packages/reactivity/src/reactive.ts#L26)）。
> - v1.6：新增结构豁免（`STRUCTURE_EXEMPT`）：FLOW-00 是路由文档、FLOW-10 是实验报告，
>   两者不套用 7 节模板，只保留「第 1 节总览 + 第 2 节 mermaid」两条硬要求。
>   其余 9 份必须严格 7 节。脚本已按 doc_id 判断，不是按文件名。
> - v1.5：再更正三处任务书描述（均由子 Agent 实测证伪，总控已逐条 grep 复核）：
>   ① `RendererOptions` 是 14 个成员、`nodeOps` 只实现 12 个；`cloneNode` 只有接口声明
>   （[`renderer.ts:147`](../../vue/packages/runtime-core/src/renderer.ts#L147)）、解构处无、全树零调用，是**死选项**（[`renderer.ts:368-382`](../../vue/packages/runtime-core/src/renderer.ts#L368-L382)）。
>   ② `parentComponent` 的用途不是 `useSsrContext`（runtime-dom 内无此引用），
>   而是错误处理上下文（[`events.ts:135`](../../vue/packages/runtime-dom/src/modules/events.ts#L135)）与 `__COMPAT__` 弃用告警（[`props.ts:78`](../../vue/packages/runtime-dom/src/modules/props.ts#L78)）。
>   ③ `compiler-dom` 的 `v-if`/`v-for` 优先级只在 compat 构建下告警，非 compat 静默。
> - v1.4：任务书里两处按旧版本写的符号被实测证伪并更正——
>   ① `invalidateJob` / `queuePreFlushCb` / `activePreFlushCbs` 在 3.5.47 全树 grep 均无命中
>   （`SchedulerJobFlags` 实际是 6 位：QUEUED/PRE/ALLOW_RECURSE/DISPOSED/
>   REQUEUE_ON_SUSPENSE_DISCARD/FLUSH_ON_SUSPENSE_RESOLVE，[`scheduler.ts:6-34`](../../vue/packages/runtime-core/src/scheduler.ts#L6-L34)）。
>   另核实：`compiler-ssr` 的 `compile()` 确实强制 `cacheHandlers: false`、`hoistStatic: false`、
>   `prefixIdentifiers: true`（[`compiler-ssr/src/index.ts:39-47`](../../vue/packages/compiler-ssr/src/index.ts#L39-L47)），任务书此处无误。
>   处置原则：以本树代码为准，任务书描述写进该文档的 `open_questions` 留痕。
> - v1.3：更正 rollup format 为 **7 种**（[`rollup.config.js:24`](../../vue/rollup.config.js#L24) 的 typedef 只有 7 个；
>   `iife` 是 `global` 系列的 output.format，不是独立 format）。`H-BUILD-ALL` 定为广播锚点，
>   单向发出，豁免双向闭合校验。

---

## 一、12 条主线与边界

| ID | Agent | 文档 | scope_in | scope_out |
| --- | --- | --- | --- | --- |
| FLOW-01 | `vue-react` | `01-reactivity-system.md` | `reactive`/`ref`/`computed` 的依赖收集与触发、`Dep`/`Link`/`Subscriber`、`batch`、`effectScope`、`Proxy` 拦截器、`proxyRefs` | 调度器（FLOW-02）、组件更新（FLOW-04） |
| FLOW-02 | `vue-sched` | `02-scheduler-nexttick.md` | `queueJob`/`flushJobs`、三级队列（pre/main/post）、job 去重与父子排序、`nextTick`、`invalidateJob` | 谁调用 `queueJob`（FLOW-04） |
| FLOW-03 | `vue-compile` | `03-compiler-pipeline.md` | `baseParse`→AST、`transform` 与各项 transform、静态提升/`cacheStatic`、`PatchFlags`/`ShapeFlags` 产出、`generate` 生成 render 函数、`runtimeHelpers` 映射 | SFC 解析（FLOW-09）、runtime 侧如何消费 flags（FLOW-04） |
| FLOW-04 | `vue-render` | `04-renderer-vnode.md` | `createVNode`/`h`/`normalizeVNode`、`shapeFlags` 分支、`patch`/`mountElement`/`patchElement`/`unmount`/`move`、`dynamicChildren` diff、key 复用 | 组件实例与生命周期（FLOW-05）、DOM 具体操作（FLOW-06） |
| FLOW-05 | `vue-component` | `05-component-lifecycle.md` | `createComponentInstance`、`setupComponent`/`setupStatefulComponent`、props/slots/emit/expose、生命周期钩子注册与触发、`provide/inject`、`defineAsyncComponent`、错误处理、`KeepAlive`/`Teleport`/`Suspense`/`Transition` 四个内置组件 | vnode diff 主体（FLOW-04）、调度器（FLOW-02） |
| FLOW-06 | `vue-dom` | `06-runtime-dom-patch.md` | `nodeOps`、`patchProp`、class/style/attrs/events/props 五个 module、事件时间戳与 `_vts`、`v-model`/`v-show` 指令、`Transition` DOM 侧、`customElement` | compiler 里的 `v-model` 转换（FLOW-03） |
| FLOW-07 | `vue-sfc` | `07-sfc-compiler.md` | `parse`（块切分、`<script setup>`）、`compileScript` 宏（`defineProps`/`defineEmits`/`defineModel`/`defineExpose`/`defineOptions`）、`compileTemplate`、`compileStyle` 与 scoped/cssVars、`script/` 与 `style/` 子目录 | 模板 AST 本体（FLOW-03）、模板编译产物执行（FLOW-04） |
| FLOW-08 | `vue-ssr` | `08-ssr-hydration.md` | `renderToString`/`renderToStream`、`renderComponentVNode`、SSR 缓冲与 `SSRContext`、`compiler-ssr` 的 transform、`createHydrationFunctions`、mismatch 判定与 `hydrationStrategies` | 客户端挂载主流程（FLOW-04） |
| FLOW-09 | `vue-build` | `09-build-test-toolchain.md` | `scripts/build.js`/`dev.js`、`rollup.config.js` 的 8 种 format 与 `__DEV__`/`__FEATURE_*__` 替换、`scripts/aliases.js`、`vitest.config.ts` 六个 project、`packages/*/package.json` 的 exports 与 dist 产物映射、`vue-compat` 兼容层 | 任何运行时代码语义 |
| FLOW-10 | `vue-dev` | `10-reactivity-playground.md` | **只读实验**：不装依赖，用 node 直接跑最小复现脚本（见第三节），把 FLOW-01/02/04 的关键结论跑出来验证，记录实测输出 | 不得修改源码；不得 `pnpm install`；不得提交任何文件到仓库 |

> **专题补充（第二批，可选）**：`vue-vapor`、`vue-compat` 深挖、`vue-devtools`、`@vue/runtime-test` 测试驱动。
> 第一批不排期，等第一批跑完由总控决定是否追加。

---

## 二、冻结的跨流程接口锚点（anchor_id）

> **任何 Agent 只能使用下列 anchor_id，不得自创。** 需求确实缺失时，
> 在该文档 `open_questions` 里写 `NEED-ANCHOR: <理由>`，由总控修订契约。

| anchor_id | 上游 | 下游 | from（上游产出什么） | to（下游从哪接） |
| --- | --- | --- | --- | --- |
| `H-TPL-TO-COMPILE` | FLOW-03 | FLOW-07 | `compiler-core` 导出 `baseParse`/`transform`/`generate`/`baseCompile` 与 `TransformContext` 结构 | `compiler-sfc.compileTemplate` 调用 `baseCompile` |
| `H-COMPILE-TO-RENDER` | FLOW-03 | FLOW-04 | `codegen` 产出的 render 函数：`_createElementVNode`、`PatchFlags`、`dynamicChildren`、hoist 常量 | `renderer.patch` 读取 `vnode.patchFlag` 与 `dynamicChildren` 走快速路径 |
| `H-REACT-TO-SCHED` | FLOW-01 | FLOW-02 | `TriggerOpTypes` 触发 `Dep.notify` → `Subscriber.notify` | 组件 `Job` 被 `queueJob` 入队 |
| `H-SCHED-TO-RENDER` | FLOW-02 | FLOW-04 | 刷新队列时执行 `component.update`（即 `instance.update`） | `renderer.updateComponent` → `patch(prevTree, nextTree)` |
| `H-RENDER-TO-COMPONENT` | FLOW-04 | FLOW-05 | `patch` 命中 `ShapeFlags.STATEFUL_COMPONENT`，`processComponent` 分发 | `mountComponent`/`updateComponent` 进入组件实例逻辑 |
| `H-RENDER-TO-DOM` | FLOW-04 | FLOW-06 | `renderer` 的 `hostInsert`/`hostPatchProp` 等全部 host 能力调用点 | `runtime-dom` 的 `nodeOps`/`patchProp` 实现 |
| `H-COMPONENT-TO-DOM` | FLOW-05 | FLOW-06 | 组件 `emit`/`attrs` 落到 DOM 元素上的时机、`v-model` 修饰符编译产物 | `runtime-dom` 的 `patchProp`/`events`/`vModelText` |
| `H-SFC-TO-COMPONENT` | FLOW-07 | FLOW-05 | `compileScript` 重写出的 `setup()` 函数、`bindings` 表、`__props`/`__emit` 参数形态 | `setupStatefulComponent` 调用 `setup(props, { attrs, slots, emit, expose })` |
| `H-RENDER-TO-SSR` | FLOW-04 | FLOW-08 | 同一份 vnode 树结构（`type`/`shapeFlag`/`children`/`props`） | `renderVNode` 在服务端遍历同一棵树 |
| `H-SSR-TO-HYDRATE` | FLOW-08 | FLOW-06 | SSR 输出的 HTML 结构与 `data-server-rendered` 标记位 | 客户端 `hydrate` 时按 DOM 节点复用，进入 `runtime-dom` 的 DOM 操作 |
| `H-BUILD-ALL` | FLOW-09 | 全部 | 每个包 dist 产物名 / `package.json exports` / `__DEV__` 替换 | 各文档引用「生产构建里这段代码会被摇掉」时以本锚点为准 |

> 第一批不排 `vue-compat` 深挖。

### 广播型锚点（豁免双向闭合校验）

`H-BUILD-ALL` 是**广播锚点**：FLOW-09 单向发出，指向 FLOW-01~08 全部。
它不要求接收方逐一反向声明（否则 8 份文档都要写一条纯形式主义的 `in`）。
校验脚本把 `H-BUILD-ALL` 列入 `BROADCAST_ANCHORS` 白名单，只校验「发射方存在且 peer 是真实 doc_id」。

需要反向声明的锚点（双向闭合）是**其余 11 条**。

---

## 三、只读实验约定（FLOW-10 专用，其余 Agent 也可用）

本仓库**没有 `node_modules`**，`pnpm install` 会改 `pnpm-lock.yaml` 与工作区状态，**禁止**。
但 `packages/reactivity` 与 `packages/shared` 两个包**零外部依赖**，理论上可以脱离
`node_modules` 跑。本机 node 为 v24.15.0。FLOW-10 只允许：

1. 在 `/tmp/vue-probe/` 下写临时脚本；
2. 用 `node --experimental-transform-types`（**不是** `--experimental-strip-types`：
   本树 [`ref.ts:375`](../../vue/packages/reactivity/src/ref.ts#L375)、[`dep.ts:102`](../../vue/packages/reactivity/src/dep.ts#L102)、[`effect.ts:116`](../../vue/packages/reactivity/src/effect.ts#L116)、[`effectScope.ts:47`](../../vue/packages/reactivity/src/effectScope.ts#L47) 都用了 TS **参数属性**，
   strip-types 会报 `ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX`）；
   另需解决裸导入：reactivity 的 `index.ts` 用 `./ref`（无 `.ts` 后缀）导入，
   直接跑会 `ERR_MODULE_NOT_FOUND`，需自行补 `/tmp` 下的软链或先用 tsc 编译到 `/tmp`；
3. 把**命令 + 实际输出**原样贴进文档；
4. 脚本里的路径引用回源码时仍要标 `file:line`。

失败就写 `open_questions`，**不要编造输出**。

---

## 四、文档 front-matter 契约（强制）

每份文档**第一行**起必须是 YAML front-matter，字段一个都不能少：

```yaml
---
doc_id: FLOW-0X
title: <中文标题>
owner: vue-xxx
status: done                    # pending | running | done | blocked
confidence: high                # high | medium | low
repo: /home/edwin/SourceCode/vue
version: 3.5.47
commit: 5cef53d1a8de26cde91e4d2ee0ac26104875679e
scope_in:  ["...", "..."]
scope_out: ["...", "..."]

entry_anchor: "符号 @ 相对路径:行号"
exit_anchor:  "符号 @ 相对路径:行号"

handoff:
  - peer: FLOW-0Y
    direction: out              # in | out | both
    anchor_id: "H-XXX"
    from: "..."
    to:   "..."

open_questions: ["..."]         # 未查实的写这里，不要猜
---
```

---

## 五、正文结构契约

每份文档正文固定 7 节（编号与标题不得改）：

```
## 1. 一句话总览
## 2. 时序图        ← 必须是 ```mermaid 代码块
## 3. 分阶段详解    ← 每步：做什么 / 关键代码 file:line / 为什么这样设计
## 4. 关键数据结构 / 对象模型
## 5. 排查手段      ← 怎么确认代码真的这么跑（断点在哪、什么现象对应哪段代码）
## 6. 与其他流程的衔接  ← 逐一呼应 front-matter 里的每个 handoff
## 7. 锚点表        ← 表格：| 符号 | 文件:行号 | 作用 |
```

- 深度要求：正文 **250–450 行**
- mermaid 陷阱（AOSP 那批踩过）：
  - `stateDiagram` 的迁移标签里**不能有半角冒号**，要用全角 `：`
  - 节点文本里含 `()`、`[]`、`<>` 时用引号包起来
- 第 7 节锚点表必须能被 `plan/verify_anchors.py` 机械校验通过

---

## 六、绝对纪律

1. **每条结论必须带 `file:line`**，路径一律相对 `/home/edwin/SourceCode/vue`，且不带 `file://`
2. **禁止编造行号**：总控用 `plan/verify_anchors.py` 逐条复验，对不上的一律打回
3. **禁止整文件读长文件**：先 `grep` 定位符号，再 `read` 该行 ±80 行
   - 已知长文件：`runtime-core/src/renderer.ts`(2714)、`component.ts`(1322)、
     `compiler-core/src/codegen.ts`(1118)、`runtime-core/src/hydration.ts`(1118)、
     `compiler-core/src/parser.ts`(1090)、`compiler-sfc/src/compileScript.ts`(1417)
4. **禁止修改 `packages/` 下任何源码**；禁止 `pnpm install`（会改 lock 与工作区）；禁止 `git` 写操作
5. **禁止引用网上资料/博客**：一律以本树代码为准。可以引用仓库内 `CHANGELOG.md`、`changelogs/` 作为「为什么这样设计」的旁证，但要标路径
6. **查不到就写进 `open_questions`**，不要用「通常」「一般来说」蒙混
7. **注意版本陷阱**：本树 `3.5.47` 的 reactivity 已经用 `activeSub`/`Subscriber`/`Link`/`batch`
   新架构，**不是**老教程里的 `activeEffect`/`Dep.target`/`trackEffects`。
   写文档前先 `grep` 确认符号真的存在

---

## 七、产出位置

```
/home/edwin/SourceCode/source_learn/vue/
├── plan/
│   ├── plan.md                 ← 总控：计划、agent 清单、提示词索引、执行顺序
│   ├── prompts/FLOW-XX-*.md    ← 每个子 Agent 的完整提示词（可直接投喂）
│   ├── verify_anchors.py       ← 锚点机械校验脚本（总控维护）
│   ├── verify_structure.py     ← 结构 + handoff 双向闭合校验脚本
│   ├── _audit.md               ← 锚点校验报告（脚本生成）
│   └── _structure.md           ← 结构与 handoff 校验报告（脚本生成）
└── docs/
    ├── INDEX.md                ← 总控生成：总索引 + 衔接图 + 阅读路径
    ├── 00-overview.md          ← 总控生成：全链路总览
    └── 01 ~ 09                 ← 各流程正文
```
