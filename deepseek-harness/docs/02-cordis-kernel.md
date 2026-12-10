---
doc_id: FLOW-02
title: Cordis 插件内核
owner: flow-cordis
status: done
confidence: high
source_root: /home/edwin/SourceCode/deepseek-harness
source_rev: da0d984253
scope_in: ["vendor/cordis: Context/Fiber/Service/RegistryService/events", "vendor/loader: Loader/EntryTree", "服务注入与作用域", "effect 与回滚", "fiber reload/dispose", "HMR", "插件导出形态"]
scope_out: ["DSH 具体业务服务(FLOW-03+)", "浏览器端 Cordis(FLOW-11 一句带过)"]
entry_anchor: "`Context` @ vendor/cordis/src/context.ts:42"
exit_anchor: "`Loader` @ vendor/loader/src/index.ts:77"
handoff:
  - peer: FLOW-08
    direction: out
    anchor_id: "H-CTX-TO-PLUGIN"
    from: "Loader 装载插件，插件向 ctx 贡献服务/事件"
    to: "`Loader` @ vendor/loader/src/index.ts:77"
  - peer: FLOW-08
    direction: out
    anchor_id: "H-CTX-TO-SERVICE"
    from: "Service 基类提供 ctx.<key> 代理与生命周期"
    to: "`Service` @ vendor/cordis/src/service.ts:12"
  - peer: FLOW-14
    direction: out
    anchor_id: "H-PLUGIN-TO-EFFECT"
    from: "注册即 effect，卸载即回收"
    to: "`Fiber` @ vendor/cordis/src/fiber.ts:214"
  - peer: FLOW-03
    direction: out
    anchor_id: "H-TREE-TO-AGENT"
    from: "插件树就绪后可创建/恢复 Agent"
    to: "`AgentRegistry` @ packages/core/agent/src/index.ts:291"
unverifiable: ["运行时行为（本树无依赖，不可执行）"]
conflicts:
  - "docs/postmortem/0001-acp-default-export-drops-inject.md 粘贴的 reflect.ts 片段（fiber.store?.[prop] / fiber.parent[symbols.isolate]）不是当前代码：现实现经 locate() 走 fiber.provisions 与 fiber.committed，服务存储键是 isolate symbol。以代码为准；该片段是示意伪码，其结论（祖先链行走、走到 root fiber 抛错）仍然成立"
  - "packages/AGENTS.md 与 postmortem 都称 default export 会让 Loader『丢弃命名空间』；代码里更准确的说法是 unwrapExports 先取 `.default` 再判 __esModule，一旦取到裸函数，函数对象上本来就没有同名 inject/name/Config 兄弟属性，命名空间是被绕开而不是被清空"
open_questions:
  - "`Loader.exit()` 在本树内找不到任何覆盖或赋值点（基类是空方法），但 dsh-hmr 与 vendored hmr 都把它当作『请宿主重启』的唯一信号。谁在真实部署里实现该钩子，树内无证据"
---

# Cordis 插件内核

> 说明：`vendor/` 是 pinned 源码副本而非黑盒，下文当作源码引用。vendored，上游 SHA 见 [vendor/README.md](../../../deepseek-harness/vendor/README.md)（cordis 4.0.0-rc.12、loader 1.0.0-rc.9，同一上游提交 `01b3962`）；本地补丁编号（P2/P7/P9/U3/U4）也在同一文件的 Local modifications 段。本树无 node_modules、无法执行，任何「运行时会怎样」的结论都只能由代码路径推导，已在 `unverifiable` 标注。

## 1. 一句话总览

Cordis 把「插件树」实现成**上下文代理 + 依赖纪元 + 可回滚注册**三件套：`Context` 是代理（属性读取走 `ReflectService.handler`），`Fiber` 是每个插件实例的运行时（`inject` 的可用性决定 `epoch`，`epoch` 决定 reload/unload），一切注册（服务、监听器、accessor、mixin、子插件）都通过 `fiber.effect()` 挂到 `_disposables` 上，随该 fiber 卸载按反向顺序回收；`Loader` 只负责把模块命名空间规范成插件、把 YAML/JSON 条目树映射成 fiber 树，并在条目变更时调用 `fiber.update()` / 重新 `registry.plugin()`。

## 2. 时序图

```mermaid
sequenceDiagram
  autonumber
  participant App as 启动器
  participant Ctx as Context
  participant Refl as ReflectService
  participant Reg as RegistryService
  participant Fib as Fiber
  participant Ev as EventsService
  participant Ld as Loader
  participant Tree as EntryTree
  participant Hmr as Hmr

  App->>Ctx: new Context()
  Note over Ctx: 构造 Proxy(ReflectService.handler)、root Fiber(uid=0)、<br/>RegistryService/EventsService/LoggerService
  App->>Reg: ctx.plugin(Loader, { baseUrl })
  Ld->>Refl: ctx.reflect.provide('loader', this, Service.check)
  Ld->>Reg: ctx.plugin(isolate)

  Tree->>Tree: import(name) -> module namespace
  Tree->>Ld: unwrapExports(namespace) -> plugin
  Ld->>Reg: registry.plugin(plugin, options.config)
  Reg->>Fib: new Fiber(ctx, config, Inject.resolve(plugin.inject), runtime)
  Fib->>Ev: emit('internal/plugin', fiber)
  Ev-->>Ld: Loader 把 entry.options.inject 并入 fiber.inject
  Fib->>Refl: _checkImpl(name) x inject 集合
  Fib->>Fib: _refresh() -> _setEpoch(epoch)
  Fib->>Fib: _reload() 执行插件体
  Fib->>Refl: ctx.provide / ctx.accessor / ctx.mixin (均为 effect)
  Fib->>Ev: ctx.on(...) -> events.register() -> fiber.effect()

  Note over Fib: 依赖或配置变化
  Fib->>Fib: _setEpoch -> _unload() 或 _reload()
  Fib->>Fib: _disposables.clear() 反向执行
  Fib->>Refl: provide disposer: 删除 store 槽位
  Refl->>Reg: notify([name]) 遍历 runtime.fibers
  Reg->>Fib: _checkImpl + _refresh（依赖者 epoch 变 INACTIVE）
  Fib->>Fib: 依赖者 _unload()

  Note over Hmr: 热重载
  Hmr->>Hmr: runExclusive(partialReload)
  Hmr->>Ld: import(filename) 重新求值
  Hmr->>Reg: registry.delete(previousPlugin)
  Hmr->>Reg: registry.plugin(replacement, previousConfig)
  Hmr->>Ld: updateEntries() 改写 entry.moduleNamespace
```

## 3. 分阶段正文

### A. `Context` 是一个代理，不是容器

**做什么**：`new Context()` 建立 `symbols.isolate` / `symbols.intercept` 两张原型链表，给自己包一层 `Proxy(this, ReflectService.handler)`，把 `symbols.root` 指向这个代理，然后依次构造 root `Fiber`（`uid = 0`，`runtime = null`）与四个内建 service（`reflect` / `registry` / `events` / `logger`），最后返回代理而不是 `this`。`extend()` / `isolate()` / `intercept()` 都用 `Object.create(parent)` 造子上下文，不改父对象。

**代码锚点**：
- `Context` @ [vendor/cordis/src/context.ts:42](../../../deepseek-harness/vendor/cordis/src/context.ts#L42)
- `Context.constructor` @ [vendor/cordis/src/context.ts:73](../../../deepseek-harness/vendor/cordis/src/context.ts#L73)（`Proxy` 包装在 76 行）
- `Context.extend` @ [vendor/cordis/src/context.ts:101](../../../deepseek-harness/vendor/cordis/src/context.ts#L101)（`symbols.shadow` 分支在 108 行）
- `Context.isolate` @ [vendor/cordis/src/context.ts:126](../../../deepseek-harness/vendor/cordis/src/context.ts#L126)
- `Context.intercept` @ [vendor/cordis/src/context.ts:145](../../../deepseek-harness/vendor/cordis/src/context.ts#L145)
- `ReflectService.handler` @ [vendor/cordis/src/reflect.ts:187](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L187)

**为什么这么设计**：仓库把「一切皆插件、没有可打补丁的特权核心」写成了架构前提（`docs/architecture.md:11`），而「服务按 key 从上下文取，而不是 import 具体实现」是同一份文档的插件模型（`docs/cordis-primer.md:10`）。代理是这两条的实现手段：属性读取在运行时解析成「当前 fiber 拓扑允许我看到哪个实现」，因此同一个 `ctx` 对象在不同调用方眼里可以是不同实现（isolate 场景），也不需要构造期注入。

**常见误解**：
- 误解：`ctx.foo = bar` 能注册服务。事实：`set` trap 只允许改写本 fiber 已 provide 的服务，否则抛 `cannot set property "<name>" without provide`，跨 fiber 改写抛 `in multiple fibers`（`ReflectService.set` @ [vendor/cordis/src/reflect.ts:301](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L301)，两处错误在 305/308 行）。
- 误解：`extend()` 会拷贝父属性。事实：子上下文靠原型链继承，只在 `meta` 的自有属性上 `defineProperty` 覆盖。
- 误解：`Context.is()` 是 `instanceof`。事实：它读 `Symbol.for('cordis.is')` 品牌，跨 realm、跨多份 cordis 副本都成立（`Context` @ [vendor/cordis/src/context.ts:42](../../../deepseek-harness/vendor/cordis/src/context.ts#L42) 的 `static is`）。

### B. `Fiber` 用 `epoch` 表示「依赖是否满足」

**做什么**：每个插件实例一个 `Fiber`。构造时 `uid = registry.counter`、`ctx = parent.extend({ fiber: this })`、写 `_runner`（`execute` 就是「跑插件体」：构造函数则 `new`，否则直接 `callback(ctx, config)`）。`inject` 的每个名字经 `_checkImpl()` 落到 `_store`，`_refresh()` 把 `_revision` 与每个 impl 的 `uid` 拼成 `epoch` 字符串；`_setEpoch()` 比较新旧 epoch 决定进 `_reload()` 还是 `_unload()`。

**代码锚点**：
- `Fiber` @ [vendor/cordis/src/fiber.ts:214](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L214)
- `FiberState` @ [vendor/cordis/src/fiber.ts:177](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L177)（PENDING/LOADING/ACTIVE/FAILED/DISPOSED/UNLOADING）
- `Fiber._checkImpl` @ [vendor/cordis/src/fiber.ts:625](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L625)
- `Fiber._refresh` @ [vendor/cordis/src/fiber.ts:639](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L639)
- `Fiber._setEpoch` @ [vendor/cordis/src/fiber.ts:652](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L652)
- `Fiber._reload` @ [vendor/cordis/src/fiber.ts:703](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L703)
- `Fiber._updateState` @ [vendor/cordis/src/fiber.ts:609](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L609)（跨 ACTIVE 边界时按 isolate 逐个 `notify`，617–621 行）

**为什么这么设计**：`epoch` 把「依赖身份」压进一个字符串，避免了对依赖图做增删维护：只要任一 impl 的 `uid` 变了（提供者重载）或某个名字缺失，字符串就不同，状态机自己走 reload/unload。这正是 `inject` 能表达加载顺序而不需要手工 boot 序列的原因（`docs/cordis-primer.md:11`）。注意 `_setEpoch` 对 `FAILED` fiber 直接 return（[`vendor/cordis/src/fiber.ts:656`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L656)），即失败只能靠 `update()` 恢复——`vendor/cordis/README.md:115` 把这条写成了公开契约。

**常见误解**：
- 误解：`inject` 是「启动前检查一次」。事实：它是持续约束，提供者掉线会立刻把依赖者 epoch 打成 `INACTIVE`。
- 误解：`state` 是 `epoch` 的别名。事实：`state` 还编码了 `uid === null`（DISPOSED）与 `_error`（FAILED），见 `_getState()`（[`vendor/cordis/src/fiber.ts:602`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L602)）。
- 误解：构造完就能读 `ctx.xxx`。事实：构造末尾才 `emit('internal/plugin')`、才 `_checkImpl` + `_refresh`，插件体在 `_reload()` 里才跑。

### C. 「注册即 effect」到底指什么【必答 1】

**做什么**：所有注册 API 内部都调用 `fiber.effect(execute, label)`。`effect()` 立刻执行 `execute`，把它返回的 disposer（或生成器逐个 yield 的 disposer）收进**局部** `disposables` 数组，同时把**包装 disposer** 提前 `push` 进 `fiber._disposables`。回收由两个层次完成：

1. **局部层**：调用返回的 disposer → `disposables.splice(0).reverse()` 反向执行（`Fiber.effect` 内 `dispose`，[`vendor/cordis/src/fiber.ts:459`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L459)）。
2. **所有权层**：fiber 卸载时 `_unload()` 执行 `this._disposables.clear()`，`DisposableList.clear()` 本身返回 `values.reverse()`（[`vendor/cordis/src/utils.ts:31`](../../../deepseek-harness/vendor/cordis/src/utils.ts#L31)），于是**后注册的先撤**（`Fiber._unload` @ [vendor/cordis/src/fiber.ts:734](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L734)，清理在 742 行）。

**谁在什么时候回收**（四个触发点，全部落在 fiber 上，不由注册方管理）：
- `fiber.dispose()`：`dispose` 本身是注册在**父** fiber 上的一个 effect（[`vendor/cordis/src/fiber.ts:292`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L292)），所以父卸载会连带子卸载；它先把 `uid` 置 `null`、`emit('internal/plugin')`，再 `_setEpoch(INACTIVE)` 触发 `_unload()`（同一段 294–324 行）。
- 依赖失效：`_setEpoch` → `_unload()`。
- `fiber.restart()` / `fiber.update()`：`_revision++` 后刷新 epoch，走 unload→reload。
- 注册方主动调用返回的 disposer（单发，重复调用返回同一个 `disposalTask`）。

**代码锚点**：
- `Fiber.effect` @ [vendor/cordis/src/fiber.ts:446](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L446)（`assertActive` 在 447，`UNLOADING` 拒绝在 448–450）
- 包装 disposer 提前可见：`removeWrapper = this._disposables.push(wrapper)` @ [vendor/cordis/src/fiber.ts:548](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L548)
- 反向清理：`for (const disposable of disposables.splice(0).reverse())` @ [vendor/cordis/src/fiber.ts:459](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L459)
- 所有权清理：`await Promise.all(this._disposables.clear()...)` @ [vendor/cordis/src/fiber.ts:742](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L742)
- 事件监听注册即 effect：`EventsService.register` @ [vendor/cordis/src/events.ts:318](../../../deepseek-harness/vendor/cordis/src/events.ts#L318)（`this.ctx.fiber.effect(...)` 在 320）
- 服务提供注册即 effect：`ReflectService.provide` @ [vendor/cordis/src/reflect.ts:324](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L324)（`this.ctx.fiber.effect(...)` 在 325）
- accessor / mixin 同理：`ReflectService.accessor` @ [vendor/cordis/src/reflect.ts:396](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L396)、`ReflectService.mixin` @ [vendor/cordis/src/reflect.ts:415](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L415)

**为什么这么设计**：这是全局硬约定——「Registrations are effects：每个 contribution 都走 `ctx.effect()` / `ctx.on()`，registry 的 `register()` 直接或经其登记句柄返回 disposer」（`AGENTS.md:141`），primer 里对应「每个注册都应有 disposer；顺序重要时把相关工作放进同一个 effect」（`docs/cordis-primer.md:45`）。它把「卸载」从「谁注册谁记得反注册」变成框架不变量，插件作者不需要维护 teardown 清单。

`effect` 接受四种形态：单个 disposer、disposer 的 Promise、同步生成器、异步生成器（`Effect` 类型，[`vendor/cordis/src/fiber.ts:113`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L113)）。生成器是 DSH 里表达**顺序**的主要手段，例如工具注册要「先插工具、再挂 system prompt section」（`ToolsService.register` @ [packages/core/tools/src/index.ts:168](../../../deepseek-harness/packages/core/tools/src/index.ts#L168)），AgentRegistry 要「先 enter、再 announce」（`AgentRegistry` @ [packages/core/agent/src/index.ts:291](../../../deepseek-harness/packages/core/agent/src/index.ts#L291) 附近的 `register()`）。

**常见误解**：
- 误解：`ctx.effect(fn)` 只是「延迟执行的 try/finally」。事实：`execute` 是**立即**跑的，只有清理被推迟；`fn` 返回非法值会抛 `TypeError('Invalid effect')`（[`vendor/cordis/src/fiber.ts:391`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L391)）。
- 误解：重复调用 disposer 会重复清理。事实：`disposing` 门闩保证单发并复用同一个 `disposalTask`（[`vendor/cordis/src/fiber.ts:455`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L455)）。
- 误解：`PENDING` 期间不能注册。事实：`PENDING`/`LOADING` 合法，只有 `UNLOADING` 被拒——这是本地补丁 P2 的语义（`vendor/README.md` 的 P2 条目），目的是防止清理阶段的注册逃出卸载快照。
- 误解：effect 抛错会让 fiber 卡死。事实：同步 setup 失败会回滚已收集的清理并重抛；异步清理失败被 `ctx.logger.error` 吞掉（[`vendor/cordis/src/fiber.ts:551`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L551)、`_unload` 内的 `catch`）。

### D. 事件派发与 waterfall 的短路语义【必答 2】

**做什么**：`EventsService` 用 `_hooks: Record<name, Hook[]>`（普通数组）存监听器。`on()` 先 `assertActive()`，把 listener 过一遍 `ctx.reflect.bind()`（让 `this`/参数带 trace），再 `bail('internal/listener', ...)` 给特殊事件拦截机会，最后 `register()` 落成 effect。`once()` 是 `on()` 的包装，首次调用时先 dispose 自己。`_resolve()` 负责取出 `thisArg`、`name`，做 `internal/dispatch` 观测，并按 `hook.global || filter(thisArg, hook.ctx)` 过滤。

`waterfall` 的派发实现是一个**内联的、同步的**递归：

```
waterfall(...args):
  hooks = _resolve('waterfall', args)
  inner = args.pop()              // 最内层 = 框架内置行为
  index = 0
  dispatch():
    while hooks[index]?.removed: index++
    hook = hooks[index++]
    if !hook: return inner()
    next() = 只允许调用一次，重复抛 'next() called multiple times'
    return Reflect.apply(hook.callback, thisArg, [...args, next])
```

**不调 `next()` 会发生什么**：该监听器的返回值直接成为整个 `waterfall()` 的返回值，链上**后面的监听器**和**最内层的 `inner()`** 都不再运行——即「短路/veto」，不是「报错」，也不是「跳过本监听器」。

**派发实现位置**：`EventsService.waterfall` @ [vendor/cordis/src/events.ts:299](../../../deepseek-harness/vendor/cordis/src/events.ts#L299)（`inner` 在 301，removed 跳过在 304，单次 `next` 门闩在 307–312，`Reflect.apply` 在 313）。

**代码锚点**：
- `EventsService` @ [vendor/cordis/src/events.ts:143](../../../deepseek-harness/vendor/cordis/src/events.ts#L143)
- `EventsService._resolve` @ [vendor/cordis/src/events.ts:184](../../../deepseek-harness/vendor/cordis/src/events.ts#L184)
- `EventsService.dispatch` @ [vendor/cordis/src/events.ts:207](../../../deepseek-harness/vendor/cordis/src/events.ts#L207)
- `EventsService.emit` @ [vendor/cordis/src/events.ts:242](../../../deepseek-harness/vendor/cordis/src/events.ts#L242)
- `EventsService.waterfall` @ [vendor/cordis/src/events.ts:299](../../../deepseek-harness/vendor/cordis/src/events.ts#L299)
- `EventsService.register` @ [vendor/cordis/src/events.ts:318](../../../deepseek-harness/vendor/cordis/src/events.ts#L318)
- `EventsService.unregister` @ [vendor/cordis/src/events.ts:328](../../../deepseek-harness/vendor/cordis/src/events.ts#L328)（置 `removed = true` 再 splice，供派发快照跳过）
- `internal/listener` @ [vendor/cordis/src/events.ts:152](../../../deepseek-harness/vendor/cordis/src/events.ts#L152)（把 `internal/update` 监听器改道到 fiber 私有 hook 链，156 行起）
- `isBailed` @ [vendor/cordis/src/events.ts:12](../../../deepseek-harness/vendor/cordis/src/events.ts#L12)

**为什么这么设计**：primer 把 waterfall 定义为 around-middleware：「调 `next()` 把（可能被包裹的）结果交给下一个；不调就直接短路」（`docs/cordis-primer.md:31`），并且明确「单决策事件里短路就是设计意图，只观察/注释的监听器必须委托」（同文件 35 行）。仓库把「waterfall 监听器必须调 `next()`」升格为硬规则（`AGENTS.md:144`）。`emit` 的隔离语义是本地补丁 U4：一个监听器同步抛错不会阻止其余监听器，最后聚合成 `AggregateError`；返回 Promise 的 rejection 走该监听器自己的 logger（`vendor/README.md` 的 U4 条目，代码在 `emit` 内 242–257 行）。

**常见误解**：
- 误解：不调 `next()` 会得到 `undefined` 并继续。事实：返回值就是短路值，`inner()` 不执行。
- 误解：waterfall 会 await。事实：它同步返回，`next()` 的返回值（可能是 Promise）原样透传；primer 的派发表里 waterfall 一列 `Awaited? = No`（`docs/cordis-primer.md:22`）。
- 误解：`emit` 里一个监听器抛错就中断。事实：收集后统一抛 `AggregateError`（`aggregate` @ [vendor/cordis/src/events.ts:16](../../../deepseek-harness/vendor/cordis/src/events.ts#L16)）。
- 误解：被移除的监听器仍会被调用一次。事实：派发快照检查 `hook.removed`，waterfall 模式还替它调 `next`（`EventsService.dispatch` @ [vendor/cordis/src/events.ts:207](../../../deepseek-harness/vendor/cordis/src/events.ts#L207)，210–212 行）；这是 U4 的上游 #242。

### E. 服务提供、注入与两种读法【必答 3】【必答 4】

**提供**：`Service` 子类构造时 `super(ctx, name)` 就完成注册——`self.ctx.reflect.provide(name, self, this[Service.check])`（`Service` @ [vendor/cordis/src/service.ts:12](../../../deepseek-harness/vendor/cordis/src/service.ts#L12)，provide 调用在 60 行）。所以「new 一个 Service 实例」本身就是一次注册，且立即返回（可能被 `createCallable` 换成可调用对象，53–58 行）。`provide()` 内部：写 `props[name] = { type: 'service' }`、在 **root** context 的 isolate 表里给该名字分配稳定 symbol（`this.ctx[symbols.root][symbols.isolate][name] ??= Symbol(name)`）、建 `Impl` 记录、`store[key] = impl`、`fiber.provisions.add(impl)`，若 fiber 已 ACTIVE 则立刻 `notify([name])`。

**两种读法的差别**：

| 维度 | `ctx.<key>`（属性代理） | `ctx.get(name)` |
|---|---|---|
| 入口 | `ReflectService.handler.get` @ [vendor/cordis/src/reflect.ts:187](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L187) | `ReflectService.get` @ [vendor/cordis/src/reflect.ts:280](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L280) |
| 解析方式 | `locate(defSite, name)`，从 def site 的 fiber **沿祖先链**上溯，遇 provisions / committed / `name in fiber.inject` 即停 | `ctx[symbols.isolate][name]` 直接查全局 `store` |
| 是否要求声明 | 是：目标 fiber 未在 `inject` 里声明就抛 `cannot get property "<p>" without inject`（196 行） | 不要求 |
| 未提供时 | 若有人声明但 provider 未活跃：`cannot get required service "<p>" in inactive context`（211 行） | 返回 `undefined` |
| 可拦截 | 是，走 `internal/get` waterfall（207 行） | 否 |
| 拓扑敏感 | 是（只看祖先，且 `table !== fiber.ctx[isolate]` 时还会因 isolate 重定界而放弃，locate 168–171 行） | 否 |
| cognizant of 状态 | 通过 `result.impl` 是否存在 | `strict = true` 时 provider fiber 必须 ACTIVE（288 行） |

**适用拓扑**：`ctx.<key>` 用于**自己 `inject` 里声明过的**服务，也就是「树上有明确依赖边」的场景——Typed 上下文、静态接线、想被 `internal/get` 干预的场合。`ctx.get(name)` 用于**可选/兄弟分支**服务：provider 与自己不在同一条祖先链上，或不想让该依赖成为加载前置条件。仓库把这条写成了包级规则（`packages/AGENTS.md:6`），事故报告给了完整推理（`docs/postmortem/0001-acp-default-export-drops-inject.md`，结论段在 87 行）；代码实例见 `sessionPersistence` @ [packages/core/agent-loop/src/index.ts:793](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L793)。

**必答 3：被 inject 的服务，提供者先卸载会怎样**

链路（全部同步推进，只有清理 await）：

1. 提供者 fiber 进入 `_unload()`，它的 effect 里包含 `provide()` 注册的那个 async disposer。
2. disposer 先 `delete this.store[impl.isolate]`（[`vendor/cordis/src/reflect.ts:345`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L345)），再 `this.ctx.isolate(name, impl.isolate).reflect.notify([name])`（346 行）。
3. `notify()` 遍历 `ctx.registry.values()` 的每个 `runtime.fibers`，跳过 `!(name in fiber.inject)` 的，对命中者 `_checkImpl(name)`（此时 impl 已不存在 → 从 `_store` 删除）再 `_refresh()`（`ReflectService.notify` @ [vendor/cordis/src/reflect.ts:368](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L368)，`_checkImpl` 在 376 行）。
4. `_refresh()` 发现缺 impl，把 epoch 置 `INACTIVE`，`_setEpoch` 对依赖者调用 `_unload()`（`Fiber._refresh` @ [vendor/cordis/src/fiber.ts:639](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L639) → 644 行 `epoch = INACTIVE`）。
5. 提供者的 disposer 随后 `await new Promise(resolve => { impl.release = resolve; if (!impl.dependents.size) resolve() })`（351–354 行），**等依赖者清理完**才撤 `provisions`；`_unload` 开头也有同样的等待（[`vendor/cordis/src/fiber.ts:738`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L738)）。这是为了「依赖者在自己的 teardown 里仍能访问该服务」（738 行注释、`vendor/cordis/README.md:115`）。

**相关错误在哪抛**：依赖者若在这段窗口里**读**该服务，`locate()` 会因 `name in fiber.inject` 返回 `{ fiber, impl: undefined }`（[`vendor/cordis/src/reflect.ts:172-173`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L172-L173)），代理于是把占位错误的 message 改成 `cannot get required service "<name>" in inactive context` 并抛出（[`vendor/cordis/src/reflect.ts:211`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L211)），最终由 `enhanceAccessError()` 换成带调用方栈的原生 `Error`（[`vendor/cordis/src/reflect.ts:76`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L76)）。若该名字根本没人声明，抛的是 `cannot get property "<name>" without inject`（196 行）。

**常见误解**：
- 误解：provider 卸载只影响自己。事实：`notify` 会级联让依赖者 unload，且是**先**通知、**后**撤 provision。
- 误解：卸载顺序是「注册顺序」。事实：是反向（`DisposableList.clear()` 反转），见 C 段。
- 误解：`ctx.get()` 会拿到半死实例。事实：`strict` 默认 true，provider 非 ACTIVE 时返回 `undefined`（`_getImpl` @ [`vendor/cordis/src/reflect.ts:285`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L285)）。
- 误解：isolate 隔离只是「换个 key」。事实：`locate()` 在祖先链行走时，一旦中间层重新 isolate 了同名服务就停止上溯（[`vendor/cordis/src/reflect.ts:158`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L158) 的 `while (table !== fiber.ctx[symbols.isolate])` 段），所以**永远不回退**到外层注入的实现——`Context.isolate` 的 JSDoc 明确写了这一点（[`vendor/cordis/src/context.ts:126`](../../../deepseek-harness/vendor/cordis/src/context.ts#L126) 上方注释）。
- 误解：`intercept` 是「覆盖服务」。事实：它只合并元数据，合并顺序为「注入方 metadata → 由近及远的祖先 intercept」，由 `Service[symbols.mergeIntercept]` 合并（`Service.resolveIntercept` @ [vendor/cordis/src/service.ts:99](../../../deepseek-harness/vendor/cordis/src/service.ts#L99)）。

### F. dispose / reload 生命周期

**做什么**：状态迁移只有两条主干：`_reload()`（epoch 从 INACTIVE 变有效）与 `_unload()`（epoch 变 INACTIVE）。`_reload` 先 `committed = { ..._store }` 并把自身登记进每个 impl 的 `dependents`，再 `await Promise.resolve()` 让出一次微任务检查 epoch 是否已被取代，然后 `_execute(_runner)` 跑插件体；失败只 log 并置 `_error`/INACTIVE，**不会**把错误抛给调用方（`await()` 才重抛）。`_unload` 先等 dependents、再反向清理 `_disposables`、最后从 `committed` 里摘除自己并唤醒等待的 provider。

`fiber.restart()` = `_revision++` + `_refresh()` + `await()`；`fiber.update(config, noSave)` 走 `internal/config` 解析候选 → `internal/commit` 持久化通知 → `internal/update` waterfall（监听器可以被短路以「保留现有实例」，否则默认 `restart`）。

**代码锚点**：
- `Fiber.dispose`（父 fiber 上的 effect）@ [vendor/cordis/src/fiber.ts:292](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L292)
- `Fiber._reload` @ [vendor/cordis/src/fiber.ts:703](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L703)
- `Fiber._unload` @ [vendor/cordis/src/fiber.ts:734](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L734)
- `Fiber.restart` @ [vendor/cordis/src/fiber.ts:790](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L790)
- `Fiber.update` @ [vendor/cordis/src/fiber.ts:805](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L805)
- `Fiber.resolveConfig` @ [vendor/cordis/src/fiber.ts:698](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L698)
- `CordisError` @ [vendor/cordis/src/fiber.ts:187](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L187)（`INACTIVE_EFFECT` 是唯一内置 code，`assertActive` 在 379）
- `ValidationError` @ [vendor/cordis/src/fiber.ts:19](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L19)（`resolveConfig` 自由函数在 80，schema 校验失败聚合 issues）

**为什么这么设计**：reload 与 unload 都「记录日志而不抛给 owner」，是为了让一次失败的激活不破坏替换状态、也不把上层 await 卡死——`vendor/cordis/README.md:115` 把「superseded activation 的错误只记录」「失败 fiber 必须显式 `update()` 才能恢复」写成了契约。`dispose` 被建模成**父 fiber 的 effect**，于是「父先卸载」不需要任何特殊代码：父的清理会调用子的 disposer。这属于本地补丁 P2（`vendor/README.md` 的 `cordis/src/fiber.ts` lifecycle hardening 条目），要点是重入卸载的四个缺口都被封住：wrapper 先入表再跑 setup、异步清理在 quiescence 前对 owner 可见、`UNLOADING` 期拒绝新建 effect、子 fiber 在 `internal/plugin` 发布前就拿到父拥有的 disposer。

**常见误解**：
- 误解：`await fiber.dispose()` 之后还能读 `ctx.xxx`。事实：`uid` 已置 `null`，任何 `assertActive()` 都会抛 `INACTIVE_EFFECT`；服务读也会走 211 行的错误。
- 误解：`update()` 一定重启。事实：`internal/update` 是 waterfall，监听器不调 `next()` 就等于「保留实例」（[`loader/src/index.ts:143`](../../../deepseek-harness/vendor/loader/src/index.ts#L143) 的 Loader 监听器只是打日志后 `next()`；Group 的监听器则直接消费 config）。
- 误解：`restart()` 会清掉 config。事实：它 `_revision++` 后按当前 `this.config` 重跑。
- 误解：插件抛错会让整个树挂掉。事实：`_reload` 捕获并 `logger.error`，fiber 停在 FAILED。

### G. `Loader` / `EntryTree`：插件树如何被装载【必答 5】

**做什么**：`Loader` 继承 `EntryTree`，把自己 provide 成 `loader` 服务（`Loader` @ [vendor/loader/src/index.ts:77](../../../deepseek-harness/vendor/loader/src/index.ts#L77)，provide 在 102 行），随后挂四个 `internal/*` 监听器（config 两个、commit、update、plugin）并 `ctx.plugin(isolate)`（197 行）。`EntryTree` 持有 `store: Dict<Entry>` 与 `root: EntryGroup`；`Entry.init()` 做三件事：导入模块、`unwrapExports()` 规范化、`_patchContext([])` 之后 `ctx.registry.plugin(plugin, config, getOuterStack)`。

**导出形态的判定代码【必答 5】**：

```
unwrapExports(exports) {
  if (isNullable(exports)) return exports
  exports = exports.default ?? exports        // ← 有 default 就取 default
  if (!exports.__esModule) return exports      // ← esbuild interop 兜底
  return exports.default ?? exports
}
```

位置：`Loader.unwrapExports` @ [vendor/loader/src/index.ts:230](../../../deepseek-harness/vendor/loader/src/index.ts#L230)（三行判定在 232 / 235 / 236）。调用点：`Entry._init` @ [vendor/loader/src/config/entry.ts:263](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L263)（271 行），以及 HMR 的 `partialReload` 与 `ReloadModules`。`Loader.unwrapExports` 还被 app-boot 的 config-schema 采集直接 `Loader.prototype.unwrapExports` 调用，说明它被当作纯函数契约使用。

**为什么「默认导出与具名导出混用会让 Loader 丢弃命名空间」**：模块若同时 `export const name/inject/Config` 和 `export default apply`，`exports.default ?? exports` 取到的是**裸 `apply` 函数**；`inject`/`name`/`Config` 只存在于命名空间对象的兄弟属性上，函数对象上没有，于是 `Inject.resolve(plugin.inject)` 得到空 map（`RegistryService.plugin` @ [vendor/cordis/src/registry.ts:316](../../../deepseek-harness/vendor/cordis/src/registry.ts#L316)，330 行构造 `Fiber`），插件跑在「没有任何注入」的 fiber 里，第一次 `ctx.agents` 就抛 `cannot get property "agents" without inject`。事故报告把这条完整记了下来（`docs/postmortem/0001-acp-default-export-drops-inject.md`，判定代码引用在 39 行、机制在 50 行），并固化成包级规则（`packages/AGENTS.md:5`）。

**两种合法形态**：
- **service 包：默认导出 Service 子类**。类被 `isConstructor` 判为构造器 → `new runtime.callback(ctx, config)`（[`vendor/cordis/src/fiber.ts:278-280`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L278-L280)），`static inject` / `static Config` 是类自己的属性，所以 default 导出不会丢元数据。例：`AgentRegistry` @ [packages/core/agent/src/index.ts:291](../../../deepseek-harness/packages/core/agent/src/index.ts#L291)（`export default AgentRegistry` 在同文件 748 行）、`Hmr` @ [packages/boot/hmr/src/index.ts:213](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L213)（default 在 1140 行）。
- **函数插件：具名导出 `name`/`inject`/`Config`/`apply`，无 default**。`unwrapExports` 取不到 `.default`，返回命名空间本身，`plugin.inject` 等兄弟属性可用。例：tools 的 `register` 宿主插件 `packages/core/tool-registry-native/src/index.ts`。

**条目 → fiber 的其余关键点**：
- `Entry.update()` 先合并 options，`disabled` 直接 dispose，然后按 `deepEqual` 求变更集；只有「config 单字段 + fiber ACTIVE + 上下文原型未变 + `equalExceptVolatile` 通过」才走 volatile-only 的原地提交，其余走 `_patchContext(pending)`（[`vendor/loader/src/config/entry.ts:138`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L138)，volatile 判定 160–164 行，`_commitVolatile` 在 178 行）。
- `EntryTree.import()` 处理 `cordis:` builtins、Windows 盘符路径、相对 specifier、bare specifier 解析，并把「条目自身找不到」翻译成 `ModuleNotFoundError`（`EntryTree.import` @ [vendor/loader/src/config/tree.ts:226](../../../deepseek-harness/vendor/loader/src/config/tree.ts#L226)）。
- `EntryGroup.create/remove/update` 是文件驱动与 runtime 驱动的汇合点；`remove()` 先 `delete tree.store[id]` 再 dispose，好让 Loader 的 `internal/plugin` 监听器区分「自卸载」与「被删除」（`EntryGroup` @ [vendor/loader/src/config/group.ts:8](../../../deepseek-harness/vendor/loader/src/config/group.ts#L8)，`remove` 在 74，注释在 77 行）。

**为什么这么设计**：Loader 的职责边界被刻意收窄成「条目树 + 导入 + 配置」，插件语义全部由 Cordis 提供；`vendor/loader/README.md` 把 entry options、resolve、commit 报告写成了独立接口，`Loader.commit()` 在内存树里是 no-op，只有 Include 覆盖它写文件。这样 HMR 与配置文件写入可以共用同一棵树的变更通知。

**常见误解**：
- 误解：`ctx.plugin(NamespaceImport)` 也能暴露 `inject`。事实：`unwrapExports` 只被 Loader（和 HMR）调用；手工 `ctx.plugin` 传命名空间对象时 `resolve()` 会取 `plugin.apply`——能跑，但你若传的是整个命名空间对象，`inject` 恰好也在对象上，所以能跑；真正的坑是**默认导出把命名空间换成了裸函数**。
- 误解：`unwrapExports` 会「合并」default 与具名导出。事实：它是**二选一**，没有合并分支。
- 误解：Loader 只是配置解析器。事实：它还用 `internal/plugin` 监听器在 fiber 自卸载时把条目写回 `disabled: true`（`internal/plugin` 监听 @ [vendor/loader/src/index.ts:149](../../../deepseek-harness/vendor/loader/src/index.ts#L149)，`commit` @ :194）。

### H. 作用域：`isolate` / `intercept` / agent scope

**做什么**：`Context.isolate(name, label?)` 在 `symbols.isolate` 上原型继承并写入新 label；`Context.intercept(name, config)` 同理写 `symbols.intercept`。Loader 侧把条目选项 `isolate` / `intercept` 翻译成这两张表：`isolate: true` 得到 entry 私有 realm（suffix `#<id>`），字符串 label 得到跨条目共享的 `GlobalRealm`（suffix `@<label>`），并在 `loader/patch-context` 里做「生成新 map → 算 diff → 换原型 → `next()` 重载 → 迁移 store 槽位 → `notify` → 清 delimiter」七步（`isolate` @ [vendor/loader/src/config/isolate.ts:71](../../../deepseek-harness/vendor/loader/src/config/isolate.ts#L71)）。

DSH 把「一个作用域的注册边界」做成 `createScope()`：`ctx.plugin(空插件)` 造一个只用于承载所有权的新 fiber，再 `fiber.ctx.extend({ [kScope]: key })`，返回 `{ ctx, rawDispose, dispose }`（`createScope` @ [packages/core/scope/src/index.ts:137](../../../deepseek-harness/packages/core/scope/src/index.ts#L137)）。Agent 就是这么拿到自己的注册边界的（[`packages/core/agent-loop/src/agent.ts:146`](../../../deepseek-harness/packages/core/agent-loop/src/agent.ts#L146)），其 teardown 由 loop 的 effect 收养（[`packages/core/agent-loop/src/index.ts:576`](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L576)）。

**为什么这么设计**：`isolate` 让「同一个服务名在不同子树里是不同的实现」不需要改类型或改名字；`intercept` 让「同一实现、不同子树看到不同元数据」不需要包装对象。二者都只写在自己的原型链表上，所以父上下文零污染。DSH 侧用 `createScope` 而不是「再起一个 Context」，是为了让 scope 仍然共享整棵服务树的注入解析，同时拥有独立的 disposer。

**常见误解**：
- 误解：`isolate` 之后还能回退到外层实现。事实：JSDoc 明确「即使 label 与父相同也绝不回退到外层注入的实现；新作用域里没人 provide 之前读取会抛」（[`vendor/cordis/src/context.ts:126`](../../../deepseek-harness/vendor/cordis/src/context.ts#L126)）。
- 误解：`createScope` 创建了新树。事实：它只多了一个空插件 fiber 作为所有权锚点，服务解析仍走原上下文。

### I. HMR：借 fiber reload + 模块缓存驱逐实现热重载

**做什么**：`Hmr` 是一个 `Service`（`Hmr` @ [packages/boot/hmr/src/index.ts:213](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L213)），`static Config` 是 schemastery，`[Service.init]` 是异步生成器：先 yield 关闭 watcher 的清理、再注册 profile 配置监听、最后建模块 watcher（`[Service.init]` @ [packages/boot/hmr/src/index.ts:355](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L355)）。它把三类变更塞进**同一个串行队列** `runExclusive()`（`Hmr.runExclusive` @ [packages/boot/hmr/src/index.ts:268](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L268)）：模块文件变化、Include 配置刷新、profile/manifest 重组。

模块替换的核心在 `partialReload()`（`Hmr.partialReload` @ [packages/boot/hmr/src/index.ts:590](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L590)）：
1. `analyzeChanges()` 用 Node 内部 `loadCache` 的 `linked` 图算出 accepted/declined（`analyzeChanges` 在 535）。
2. 按 baseUrl 收集每个 entry 的 `name` 与 `moduleNamespace`（600–606 行），`names.resolve()` 找到模块 URL，`unwrapExports(job.module.getNamespace())` 得到当前插件对象。
3. `evict(accepted)` 从 ESM `loadCache` 与 CJS `require.cache` 里删条目，返回回滚闭包（`Hmr.evict` @ [packages/boot/hmr/src/index.ts:765](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L765)）。
4. 重新 `loader.import(filename)` 求值 → `unwrapExports` → `ReloadModules.importRemaining()` 补齐同 runtime 的其它模块（671–676 行）。
5. 对每个 generation：`registry.delete(previousPlugin)` 停掉旧 runtime（711 行）→ `previousFiber.fiber.parent.registry.plugin(replacement, previousFiber.config)` 在**原父上下文**上重挂（691 行），并把 `fiber.entry` 接回原条目（694–696 行）。
6. `loader.await()` → `replacements.updateEntries(loader)` 把 `entry.moduleNamespace` 改写成新命名空间（`ReloadModules.updateEntries` @ [packages/boot/hmr/src/index.ts:201](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L201)）→ `emit('hmr/reload')`。

**为什么这么设计**：它完全不碰 Cordis 的生命周期，只做「换模块 + 重新 `ctx.plugin`」。这正是「注册即 effect」的红利：旧 fiber 一 dispose，它贡献的服务/监听器/工具全部按反向顺序消失，新模块重新注册即可，不需要增量 diff。`module-files.ts` 的 `ModuleFiles`（`ModuleFiles` @ [packages/boot/hmr/src/module-files.ts:39](../../../deepseek-harness/packages/boot/hmr/src/module-files.ts#L39)）负责另一类判定：profile 目录下「加载后文件被改过」的模块（inode/size/mtime 三元组 + 2 秒时间戳分辨率，`compare` 在 72 行），用于 profile 重组时的代码替换。

**常见误解**：
- 误解：HMR 会「原地改」运行中的插件对象。事实：是 `registry.delete` + `registry.plugin` 的整实例替换。
- 误解：HMR 复用了 Loader 的条目更新。事实：模块替换走 `registry`，**不**走 `Entry.update()`；只有 Include/profile 重组才走条目更新，两者共用 `runExclusive` 队列与 `loader.await()`。
- 误解：框架自身依赖变化也能热更。事实：`externals` 命中就 `loader.exit()` 请求整进程重启（[`packages/boot/hmr/src/index.ts:476`](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L476)）；而 `Loader.exit()` 在本树是空方法（见第 7 节）。
- 误解：失败的替换会回滚到旧版本。事实：代码有 rollback（缓存恢复 + 重挂旧插件），但 README 明确「a replacement that fails to import or start stays inactive … the previous version is not restored」（`packages/boot/hmr/README.md` 的 Known Limitations）。

## 4. 锚点表

> vendored，上游 SHA 见 [vendor/README.md](../../../deepseek-harness/vendor/README.md)。所有行号按 `da0d984253` 实测。

| # | 符号 | 位置 | 说明 |
|---|------|------|------|
| 1 | `Context` | [`vendor/cordis/src/context.ts:42`](../../../deepseek-harness/vendor/cordis/src/context.ts#L42) | 根/子依赖容器；运行时被代理 |
| 2 | `Context.constructor` | [`vendor/cordis/src/context.ts:73`](../../../deepseek-harness/vendor/cordis/src/context.ts#L73) | 建 isolate/intercept 表、包 Proxy、装四个内建 service |
| 3 | `Context.extend` | [`vendor/cordis/src/context.ts:101`](../../../deepseek-harness/vendor/cordis/src/context.ts#L101) | 原型继承造子上下文，父不变 |
| 4 | `Context.isolate` | [`vendor/cordis/src/context.ts:126`](../../../deepseek-harness/vendor/cordis/src/context.ts#L126) | 给某个服务名开独立作用域标签 |
| 5 | `Context.intercept` | [`vendor/cordis/src/context.ts:145`](../../../deepseek-harness/vendor/cordis/src/context.ts#L145) | 给某个服务名加拦截元数据 |
| 6 | `ReflectService.handler` | [`vendor/cordis/src/reflect.ts:187`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L187) | 上下文代理的 get/set/has 三个陷阱 |
| 7 | `locate` | [`vendor/cordis/src/reflect.ts:158`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L158) | 从 def site 沿 fiber 祖先链解析服务 |
| 8 | `ReflectService.get` | [`vendor/cordis/src/reflect.ts:280`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L280) | `ctx.get(name)`：按 isolate key 直接查 store |
| 9 | `ReflectService.provide` | [`vendor/cordis/src/reflect.ts:324`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L324) | 注册服务，本身是一个 effect |
| 10 | `ReflectService.notify` | [`vendor/cordis/src/reflect.ts:368`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L368) | 服务变更后重算依赖者 epoch |
| 11 | `ReflectService.accessor` | [`vendor/cordis/src/reflect.ts:396`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L396) | 注册计算属性（effect） |
| 12 | `ReflectService.mixin` | [`vendor/cordis/src/reflect.ts:415`](../../../deepseek-harness/vendor/cordis/src/reflect.ts#L415) | 把服务方法混到 ctx（生成器 effect） |
| 13 | `Service` | [`vendor/cordis/src/service.ts:12`](../../../deepseek-harness/vendor/cordis/src/service.ts#L12) | 服务基类；构造即注册 |
| 14 | `Service.resolveIntercept` | [`vendor/cordis/src/service.ts:99`](../../../deepseek-harness/vendor/cordis/src/service.ts#L99) | 合并注入方 metadata 与祖先 intercept |
| 15 | `Fiber` | [`vendor/cordis/src/fiber.ts:214`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L214) | 一个插件实例的运行时与所有权边界 |
| 16 | `FiberState` | [`vendor/cordis/src/fiber.ts:177`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L177) | PENDING/LOADING/ACTIVE/FAILED/DISPOSED/UNLOADING |
| 17 | `Fiber.effect` | [`vendor/cordis/src/fiber.ts:446`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L446) | 注册即 effect 的唯一入口 |
| 18 | `Fiber.assertActive` | [`vendor/cordis/src/fiber.ts:379`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L379) | uid 已清空时抛 `INACTIVE_EFFECT` |
| 19 | `Fiber._checkImpl` | [`vendor/cordis/src/fiber.ts:625`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L625) | 把某个 inject 名字解析进 `_store` |
| 20 | `Fiber._refresh` | [`vendor/cordis/src/fiber.ts:639`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L639) | 用 revision + impl uid 拼 epoch |
| 21 | `Fiber._setEpoch` | [`vendor/cordis/src/fiber.ts:652`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L652) | epoch 变化驱动 reload 或 unload |
| 22 | `Fiber._reload` | [`vendor/cordis/src/fiber.ts:703`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L703) | 登记 dependents 后执行插件体 |
| 23 | `Fiber._unload` | [`vendor/cordis/src/fiber.ts:734`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L734) | 等 dependents、反向清理、摘除登记 |
| 24 | `Fiber.dispose` | [`vendor/cordis/src/fiber.ts:292`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L292) | 注册在父 fiber 上的卸载 effect |
| 25 | `Fiber.restart` | [`vendor/cordis/src/fiber.ts:790`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L790) | 按当前 config 重跑 |
| 26 | `Fiber.update` | [`vendor/cordis/src/fiber.ts:805`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L805) | config 候选解析 + update waterfall |
| 27 | `Fiber.resolveConfig` | [`vendor/cordis/src/fiber.ts:698`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L698) | 走 `internal/config` 求值候选，不发布 |
| 28 | `CordisError` | [`vendor/cordis/src/fiber.ts:187`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L187) | 唯一内置 code：`INACTIVE_EFFECT` |
| 29 | `ValidationError` | [`vendor/cordis/src/fiber.ts:19`](../../../deepseek-harness/vendor/cordis/src/fiber.ts#L19) | 配置 schema 校验失败的聚合错误 |
| 30 | `DisposableList` | [`vendor/cordis/src/utils.ts:6`](../../../deepseek-harness/vendor/cordis/src/utils.ts#L6) | 有序可删容器；`clear()` 返回反转后的列表 |
| 31 | `EventsService` | [`vendor/cordis/src/events.ts:143`](../../../deepseek-harness/vendor/cordis/src/events.ts#L143) | 事件总线；构造时装三条 internal 钩子 |
| 32 | `EventsService._resolve` | [`vendor/cordis/src/events.ts:184`](../../../deepseek-harness/vendor/cordis/src/events.ts#L184) | 取 thisArg/name、发 `internal/dispatch`、按 filter 过滤 |
| 33 | `EventsService.dispatch` | [`vendor/cordis/src/events.ts:207`](../../../deepseek-harness/vendor/cordis/src/events.ts#L207) | 枚举回调并跳过已移除监听器 |
| 34 | `EventsService.emit` | [`vendor/cordis/src/events.ts:242`](../../../deepseek-harness/vendor/cordis/src/events.ts#L242) | 全跑、聚合同步错误、记录 rejection |
| 35 | `EventsService.waterfall` | [`vendor/cordis/src/events.ts:299`](../../../deepseek-harness/vendor/cordis/src/events.ts#L299) | around-middleware；不调 next 即短路 |
| 36 | `EventsService.register` | [`vendor/cordis/src/events.ts:318`](../../../deepseek-harness/vendor/cordis/src/events.ts#L318) | 监听器注册即 effect |
| 37 | `EventsService.unregister` | [`vendor/cordis/src/events.ts:328`](../../../deepseek-harness/vendor/cordis/src/events.ts#L328) | 置 removed 标记后 splice |
| 38 | `EventsService.on` | [`vendor/cordis/src/events.ts:351`](../../../deepseek-harness/vendor/cordis/src/events.ts#L351) | 公开注册入口；过 bind 与 `internal/listener` |
| 39 | `internal/listener` | [`vendor/cordis/src/events.ts:152`](../../../deepseek-harness/vendor/cordis/src/events.ts#L152) | 把 `internal/update` 监听器改道到 fiber 私有链 |
| 40 | `RegistryService` | [`vendor/cordis/src/registry.ts:195`](../../../deepseek-harness/vendor/cordis/src/registry.ts#L195) | 插件 registry；runtime 以 callback 为 key |
| 41 | `RegistryService.plugin` | [`vendor/cordis/src/registry.ts:316`](../../../deepseek-harness/vendor/cordis/src/registry.ts#L316) | 规范化插件形状并构造 Fiber |
| 42 | `RegistryService.resolve` | [`vendor/cordis/src/registry.ts:222`](../../../deepseek-harness/vendor/cordis/src/registry.ts#L222) | 函数 → 自身，`{apply}` 对象 → `apply` |
| 43 | `Inject.resolve` | [`vendor/cordis/src/registry.ts:71`](../../../deepseek-harness/vendor/cordis/src/registry.ts#L71) | 数组/对象/继承形态归一成 name→config map |
| 44 | `Plugin` | [`vendor/cordis/src/registry.ts:92`](../../../deepseek-harness/vendor/cordis/src/registry.ts#L92) | 支持的三种插件形状与 `name`/`Config`/`inject` |
| 45 | `Loader` | [`vendor/loader/src/index.ts:77`](../../../deepseek-harness/vendor/loader/src/index.ts#L77) | 插件树装载服务；继承 EntryTree |
| 46 | `Loader.unwrapExports` | [`vendor/loader/src/index.ts:230`](../../../deepseek-harness/vendor/loader/src/index.ts#L230) | 默认导出/命名空间二选一的判定处 |
| 47 | `Loader.exit` | [`vendor/loader/src/index.ts:226`](../../../deepseek-harness/vendor/loader/src/index.ts#L226) | 宿主重启钩子；基类空实现 |
| 48 | `Loader.locate` | [`vendor/loader/src/index.ts:216`](../../../deepseek-harness/vendor/loader/src/index.ts#L216) | 由 fiber 反查所属 entry id |
| 49 | `EntryTree` | [`vendor/loader/src/config/tree.ts:81`](../../../deepseek-harness/vendor/loader/src/config/tree.ts#L81) | 条目树；`sep = ':'` |
| 50 | `EntryTree.import` | [`vendor/loader/src/config/tree.ts:226`](../../../deepseek-harness/vendor/loader/src/config/tree.ts#L226) | builtins/相对/bare 三类导入与 `ModuleNotFoundError` |
| 51 | `Entry` | [`vendor/loader/src/config/entry.ts:43`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L43) | 一个配置条目；持有 `moduleNamespace` |
| 52 | `Entry.init` | [`vendor/loader/src/config/entry.ts:251`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L251) | 导入失败上报后等 fiber 就绪并 notify loader |
| 53 | `Entry._init` | [`vendor/loader/src/config/entry.ts:263`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L263) | import → unwrapExports → registry.plugin |
| 54 | `EntryGroup` | [`vendor/loader/src/config/group.ts:8`](../../../deepseek-harness/vendor/loader/src/config/group.ts#L8) | 一组条目；先反注册再 dispose |
| 55 | `isolate` | [`vendor/loader/src/config/isolate.ts:71`](../../../deepseek-harness/vendor/loader/src/config/isolate.ts#L71) | 条目级 isolate/intercept 的七步 patch |
| 56 | `Hmr` | [`packages/boot/hmr/src/index.ts:213`](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L213) | 热重载服务；串行队列 + 模块替换 |
| 57 | `Hmr.runExclusive` | [`packages/boot/hmr/src/index.ts:268`](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L268) | 串行化配置与模块替换，拒绝嵌套 |
| 58 | `Hmr.watchConfig` | [`packages/boot/hmr/src/index.ts:289`](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L289) | 精确路径监听并登记 disposer |
| 59 | `Hmr.partialReload` | [`packages/boot/hmr/src/index.ts:590`](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L590) | 驱逐缓存、重导入、重挂 fiber |
| 60 | `ReloadModules.updateEntries` | [`packages/boot/hmr/src/index.ts:201`](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L201) | 替换成功后改写 entry 的模块命名空间 |
| 61 | `Hmr.evict` | [`packages/boot/hmr/src/index.ts:765`](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L765) | 从 ESM/CJS 缓存删除模块，返回恢复闭包 |
| 62 | `ModuleFiles` | [`packages/boot/hmr/src/module-files.ts:39`](../../../deepseek-harness/packages/boot/hmr/src/module-files.ts#L39) | 用 inode/size/mtime 判定 profile 模块是否过期 |
| 63 | `createScope` | [`packages/core/scope/src/index.ts:137`](../../../deepseek-harness/packages/core/scope/src/index.ts#L137) | 以空插件 fiber 为锚点的作用域注册边界 |
| 64 | `ToolsService.register` | [`packages/core/tools/src/index.ts:168`](../../../deepseek-harness/packages/core/tools/src/index.ts#L168) | 「注册即 effect」的业务侧范例（工具 + guidance） |
| 65 | `AgentRegistry` | [`packages/core/agent/src/index.ts:291`](../../../deepseek-harness/packages/core/agent/src/index.ts#L291) | Agent 服务；default 导出 Service 子类 |
| 66 | `sessionPersistence` | [`packages/core/agent-loop/src/index.ts:793`](../../../deepseek-harness/packages/core/agent-loop/src/index.ts#L793) | 可选兄弟服务用 `ctx.get()` 而非属性代理 |

## 5. 边界说明

- **本文只覆盖框架层**。DSH 各业务服务（`ctx.tools`、`ctx.llm`、`ctx.sessions`、`ctx.agents` 的方法语义）属于 FLOW-03 及之后；本文只在需要说明 Cordis 契约时引用它们作为消费者样例。
- **不覆盖浏览器端 Cordis**（FLOW-11）。仅一句：Web 端在页面里直接 `new Context()`（[`packages/client/web/src/boot.ts:84`](../../../deepseek-harness/packages/client/web/src/boot.ts#L84)），由 Client 模块清单按行装载，不经过 Node 的 `Loader`/`EntryTree`，因此本文的 `unwrapExports`、`EntryTree.import`、HMR 模块驱逐都不适用；两端的共同点只有 `Context`/`Fiber`/`Service`/`EventsService` 这套内核。
- **不覆盖 Include 的 YAML 持久化细节**。本文只提到 `include` 是 `EntryGroup`/`EntryTree` 的一个子类消费者（`Entry.subtree`），以及 `loader/patch-context` 由 `isolate` 插件实现。
- **静态源码结论**。本树没有 node_modules、没有构建产物、pnpm 不可用，未执行任何构建/测试/`dsh`；所有「运行时会发生」的判断都由代码路径推导，未经验证的部分列在第 7 节。
- **行号漂移**。锚点按 `da0d984253` 实测；vendor 目录的本地补丁（P2/P7/P9/U3/U4）会改变行号，重新 sync 后需重测。

## 6. 与其他流程的衔接

本流程向外提供的四个契约锚点（只列 id，语义见 front-matter `handoff`）：

| anchor_id | 方向 | 对端 | 契约内容 |
|---|---|---|---|
| `H-CTX-TO-PLUGIN` | out | FLOW-08 | `Loader` 把模块装载成插件、把条目树映射成 fiber 树；插件向 ctx 贡献服务与事件 |
| `H-CTX-TO-SERVICE` | out | FLOW-08 | `Service` 基类构造即注册，`ctx.<key>` 代理与生命周期由它定义 |
| `H-PLUGIN-TO-EFFECT` | out | FLOW-14 | 注册即 effect、卸载即反向回收；FLOW-14 的清理契约以此为基 |
| `H-TREE-TO-AGENT` | out | FLOW-03 | 插件树就绪后（Loader 装载完成、依赖满足）才可创建/恢复 Agent |

衔接要点：

- 给 **FLOW-08**：插件从「模块命名空间」变成「可运行 fiber」的唯一路径是 `Entry._init` → `Loader.unwrapExports` → `RegistryService.plugin`；任何绕过 Loader 的手工 `ctx.plugin()` 都拿不到 `entry`、不参与条目持久化，也复现不了导出形态问题（`docs/postmortem/0001-acp-default-export-drops-inject.md` 的「Why every test missed it」）。
- 给 **FLOW-14**：清理的可预期性来自两条不变量——(a) 一切注册都在 `_disposables` 上，(b) 反向顺序（`DisposableList.clear()` 反转 + effect 内 `reverse()`）。若某能力需要「先于消费者清理」，正确做法是在同一个生成器 effect 里按顺序 `yield`，而不是拆成两个 effect。
- 给 **FLOW-03**：Agent 的注册边界是 `createScope()` 造出的子 fiber，其 teardown 由 `AgentLoop` 的 effect 收养；因此 Agent 生命周期可以被父 fiber 的卸载整体带走，不需要额外全局清理。

## 7. open_questions

1. **`Loader.exit()` 的宿主实现不在树内**。vendored Loader 的 `exit()` 是空方法（`Loader.exit` @ [vendor/loader/src/index.ts:226](../../../deepseek-harness/vendor/loader/src/index.ts#L226)），注释只说「Hook for hosts that can restart the process on full-reload requests」；`dsh-hmr` 在 externals 命中时调用它（[`packages/boot/hmr/src/index.ts:476`](../../../deepseek-harness/packages/boot/hmr/src/index.ts#L476)），vendored HMR 同样调用（[`vendor/hmr/src/index.ts:136`](../../../deepseek-harness/vendor/hmr/src/index.ts#L136)）。全仓搜索 `loader.exit`、`.exit =`、`extends Loader` 都找不到覆盖点或子类。因此「框架依赖变更后进程如何重启」在本树无代码证据：要么由 tree 外的宿主注入，要么该路径当前是 no-op（README 只说「calls the host-provided `loader.exit()` hook」，`packages/boot/hmr/README.md` 的 Known Limitations）。**未确认，不做推断。**
2. **`vendor/hmr` 与 `packages/boot/hmr` 的职责边界未在本文展开**。`vendor/hmr`（`@deepseek-ai/cordis-plugin-hmr`）仍在树内且仍调用 `loader.exit()`，而 profile 实际装载的是 `@deepseek-ai/dsh-hmr`（`packages/bundle/base/cordis.patch.yml` 的 `hmr` 行）。谁在什么部署下装载 vendored 版本未确认。
3. **volatile config 的完整语义未展开**。`Entry.update` 的 volatile-only 快路径（[`vendor/loader/src/config/entry.ts:160`](../../../deepseek-harness/vendor/loader/src/config/entry.ts#L160)）依赖 schemastery 的 `.volatile()` 与 `equalExceptVolatile`（`vendor/loader/src/config/diff.ts`），其边界（哪些字段算 volatile、引用何时提交）属于配置流程，本文只标注存在该快路径。
4. **未验证的运行时行为**。`unverifiable`：本树无依赖不可执行，因此「`next()` 不调导致的具体调用方症状」「HMR 驱逐缓存在 Node 24 上的实际效果」「`_unload` 等待 dependents 的死锁可能性」等均只有代码路径推导，无运行时证据。
