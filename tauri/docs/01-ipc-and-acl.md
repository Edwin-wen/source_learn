---
doc_id: 01-ipc-acl
title: IPC 调用链与 ACL 授权（一次 invoke 的前端到命令体）
owner: ipc-acl
status: done
confidence: medium
generated_at: 2026-12-14
---

## 一句话定位

`invoke(cmd, args)` 在 TS 侧只是一行转调，真正的链路是：注入脚本里的回调表 + 把命令名塞进自定义协议 URL 的 `POST`（不起本地服务器）→ Rust 侧 `parse_invoke_request` 从 path/header/body 还原 `InvokeRequest` → `Webview::on_message` 依次过 **invoke key / ACL / 命令存在性 / 参数提取** 四道闸门 → 宏生成的 `match` 命中后进入函数体；被拒时绝大多数情况返回的是 HTTP 200 + `Tauri-Response: error`，JS 侧 `catch` 到的是一个**字符串**，而不是 Error 对象。

## 主时序图

```mermaid
sequenceDiagram
    autonumber
    participant TS as "core.ts invoke()"
    participant CORE as "core.js 回调表"
    participant IPC as "ipc.js pattern 路由"
    participant PROTO as "ipc-protocol.js fetch"
    participant RS as "protocol.rs URI scheme"
    participant WV as "webview/mod.rs on_message"
    participant ACL as "authority.rs 查表"
    participant MAC as "generate_handler! match"
    participant CMD as "命令函数体"

    TS->>CORE: window.__TAURI_INTERNALS__.invoke(cmd, args, options)
    CORE->>CORE: registerCallback(成功) / registerCallback(失败) 得两个 id
    CORE->>IPC: __TAURI_INTERNALS__.ipc({cmd, callback, error, payload, options})
    IPC->>PROTO: brownfield 分支 → __TAURI_INTERNALS__.postMessage(message)
    PROTO->>PROTO: processIpcMessage(payload) 得 {contentType, data}
    PROTO->>RS: POST ipc://localhost/<encodeURIComponent(cmd)>
    Note right of PROTO: 请求头 Tauri-Callback / Tauri-Error /<br/>Tauri-Invoke-Key / Content-Type
    RS->>RS: parse_invoke_request → InvokeRequest
    RS->>WV: webview.on_message(request, responder)
    WV->>WV: 闸门2 invoke_key 必须等于 manager.invoke_key
    WV->>ACL: 闸门3 resolve_access(cmd, window, webview, origin)
    ACL-->>WV: Option<Vec<ResolvedCommand>>
    alt acl 为 None 且在检查范围内
        WV-->>PROTO: resolver.reject(...) → 200 + Tauri-Response: error
    else 通过
        WV->>WV: 闸门4/5 plugin: 前缀剥离 → 插件与命令是否存在
        WV->>MAC: run_invoke_handler(Invoke) 或 run_plugin_invoke_handler(plugin, Invoke)
        MAC->>MAC: 闸门6 CommandItem/CommandArg 提取参数
        MAC->>CMD: 命中分支，调用函数
        CMD-->>WV: IpcResponse / Result
    end
    WV-->>RS: responder(InvokeResponse) 组 HTTP 响应
    RS-->>PROTO: 200 + Tauri-Response: ok|error + body
    PROTO->>CORE: 按 Tauri-Response 选 callback 或 error，runCallback(id, data)
    CORE-->>TS: resolve(data) 或 reject(data)
```

## 关键数据结构表

| 结构体 / 类型 | 所在文件:行 | 作用 |
| --- | --- | --- |
| `InvokeRequest` | [mod.rs:135-153](../../../tauri/crates/tauri/src/webview/mod.rs#L135-L153) | 传输层还原出的请求：`cmd` / `callback` / `error` / `url` / `body` / `headers` / `invoke_key` |
| `InvokeBody` | [mod.rs:59-64](../../../tauri/crates/tauri/src/ipc/mod.rs#L59-L64) | 请求体二态：`Json(serde_json::Value)` 或 `Raw(Vec<u8>)` |
| `InvokeResponseBody` | [mod.rs:99-104](../../../tauri/crates/tauri/src/ipc/mod.rs#L99-L104) | 响应体二态：`Json(String)`（**已是序列化后的字符串**）或 `Raw(Vec<u8>)` |
| `Invoke<R>` | [mod.rs:227-236](../../../tauri/crates/tauri/src/ipc/mod.rs#L227-L236) | 交给 handler 的三件套：`message` / `resolver` / `acl` |
| `InvokeMessage<R>` | [mod.rs:514-523](../../../tauri/crates/tauri/src/ipc/mod.rs#L514-L523) | 宏与命令看到的消息：`webview` / `command` / `payload` / `headers` |
| `InvokeResolver<R>` | [mod.rs:302-308](../../../tauri/crates/tauri/src/ipc/mod.rs#L302-L308) | 一次性 responder 的持有者，`resolve`/`reject` 最终都走它 |
| `InvokeError(serde_json::Value)` | [mod.rs:240](../../../tauri/crates/tauri/src/ipc/mod.rs#L240) | 错误被统一成任意 JSON 值；`From<crate::Error>` 会转成字符串 |
| `InvokeResponse` | [mod.rs:274-279](../../../tauri/crates/tauri/src/ipc/mod.rs#L274-L279) | `Ok(InvokeResponseBody)` / `Err(InvokeError)` |
| `CallbackFn(u32)` | [mod.rs:601](../../../tauri/crates/tauri/src/ipc/mod.rs#L601) | 前端回调表里的数字 id，`transformCallback` 的返回值 |
| `CommandItem<'a, R>` | [command.rs:22-41](../../../tauri/crates/tauri/src/ipc/command.rs#L22-L41) | 单次参数提取的上下文：`plugin` / `name` / `key` / `message` / `acl` |
| `RuntimeAuthority` | [authority.rs:28-35](../../../tauri/crates/tauri/src/ipc/authority.rs#L28-L35) | 运行期授权表：`allowed_commands` / `denied_commands` / `scope_manager` |
| `Origin` | [authority.rs:38-46](../../../tauri/crates/tauri/src/ipc/authority.rs#L38-L46) | `Local` 或 `Remote { url }`，ACL 判定的第一维 |
| `ResolvedCommand` | [resolved.rs:55-67](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L55-L67) | 一条授权记录：`context` + `windows` + `webviews` + `scope_id` |
| `Resolved` | [resolved.rs:113-124](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L113-L124) | 构建期摊平的 ACL 总表，被整个塞进二进制 |
| `Capability` | [capability.rs:110-117](../../../tauri/crates/tauri-utils/src/acl/capability.rs#L110-L117) | 手写声明：哪些窗口/远程 URL、引用哪些 permission |
| `Manifest` | [manifest.rs:50-59](../../../tauri/crates/tauri-utils/src/acl/manifest.rs#L50-L59) | 每个插件自己的权限目录（permission / set / default） |

## 逐步走查

### 1. TS 入口：`invoke` 只是转调

[core.ts:443-449](../../../tauri/packages/api/src/core.ts#L443-L449) 的 `async function invoke<T>` 全部内容就是 `return window.__TAURI_INTERNALS__.invoke(cmd, args, options)`。`args` 默认 `{}`；`options` 只有 `headers` 一个字段（[core.ts:408-426](../../../tauri/packages/api/src/core.ts#L408-L426)）。所以所有行为都在注入脚本里。

### 2. 注入脚本四件套的分工

注入不是一段，而是多次 `eval` 拼接。Rust 侧顺序（Linux/X11 同样）：

1. [webview.rs:172-187](../../../tauri/crates/tauri/src/manager/webview.rs#L172-L187) 先放一个内联脚本，`Object.defineProperty(window, '__TAURI_INTERNALS__', { value: { plugins: {} } })`。**`window.__TAURI_INTERNALS__` 这个对象本体是由这里创建的**，不是任何 `.js` 文件。
2. [webview.rs:188](../../../tauri/crates/tauri/src/manager/webview.rs#L188) 推入 `invoke_initialization_script`，即渲染后的 `ipc-protocol.js`（模板声明在 [app.rs:1751-1760](../../../tauri/crates/tauri/src/app.rs#L1751-L1760)，渲染在 [app.rs:1789-1797](../../../tauri/crates/tauri/src/app.rs#L1789-L1797)）。
3. [webview.rs:189-200](../../../tauri/crates/tauri/src/manager/webview.rs#L189-L200) 挂 `metadata`（窗口/视图 label）。
4. [webview.rs:201-206](../../../tauri/crates/tauri/src/manager/webview.rs#L201-L206) 推入 `init.js`，它是第二次拼接：按 [init.js:5-15](../../../tauri/crates/tauri/scripts/init.js#L5-L15) 依次内联 `freeze_prototype` / `pattern.js` / `ipc.js` / `core.js` / 事件脚本。

于是四者分工是：

| 脚本 | 定义了什么 | 负责什么 |
| --- | --- | --- |
| [pattern.js:18-20](../../../tauri/crates/tauri/scripts/pattern.js#L18-L20) | `__TAURI_INTERNALS__.__TAURI_PATTERN__`（深冻结） | 告诉后续脚本走 brownfield 还是 isolation |
| [ipc.js:142-180](../../../tauri/crates/tauri/scripts/ipc.js#L142-L180) | `__TAURI_INTERNALS__.ipc` | **纯 pattern 路由**，自己不碰网络：`brownfield` → 调 `postMessage`（[ipc.js:146-148](../../../tauri/crates/tauri/scripts/ipc.js#L146-L148)）；`isolation` → 序列化后 `contentWindow.postMessage` 给隔离 iframe（[ipc.js:150-165](../../../tauri/crates/tauri/scripts/ipc.js#L150-L165)）；其余只 `console.error` |
| [ipc-protocol.js:22-86](../../../tauri/crates/tauri/scripts/ipc-protocol.js#L22-L86) | `__TAURI_INTERNALS__.postMessage`（[ipc-protocol.js:88-90](../../../tauri/crates/tauri/scripts/ipc-protocol.js#L88-L90)） | **唯一负责 fetch 的地方**：组头、`POST`、解析响应、调 `runCallback`；fetch 失败自动降级到 `window.ipc.postMessage` |
| [core.js:81-113](../../../tauri/crates/tauri/scripts/core.js#L81-L113) | `__TAURI_INTERNALS__.invoke` | **负责把 Promise 挂到回调表**：注册成功/失败两个回调，拿到两个数字 id，再交给 `ipc` |
| [process-ipc-message-fn.js:7-46](../../../tauri/crates/tauri/scripts/process-ipc-message-fn.js#L7-L46) | 一个函数表达式（不是 IIFE） | 通过 `#[raw]` 被内联进 `ipc-protocol.js` 成为 `processIpcMessage`，决定 `Content-Type` 与编码 |

`core.js` 的回调表本体是 [core.js:22](../../../tauri/crates/tauri/scripts/core.js#L22) 的 `const callbacks = new Map()`；`registerCallback` 见 [core.js:24-33](../../../tauri/crates/tauri/scripts/core.js#L24-L33)，`runCallback` 见 [core.js:39-48](../../../tauri/crates/tauri/scripts/core.js#L39-L48)（找不到 id 只 `console.warn`，不抛错——见坑 3）。`core.js` 还用 `ipcQueue` 兜住"`ipc` 尚未定义"的窗口期（[core.js:68-79](../../../tauri/crates/tauri/scripts/core.js#L68-L79)、[core.js:102-110](../../../tauri/crates/tauri/scripts/core.js#L102-L110)），但在默认拼接顺序下 `ipc.js` 排在 `core.js` 之前，这条队列基本是给自定义注入顺序兜底的。

### 3. 传输层：没有 localhost 服务器，只有自定义协议

`ipc` scheme 是逐 webview 注册的 URI scheme：[webview.rs:290-296](../../../tauri/crates/tauri/src/manager/webview.rs#L290-L296) → [protocol.rs:38](../../../tauri/crates/tauri/src/ipc/protocol.rs#L38) 的 `pub fn get`。最终落到 wry 的 `with_asynchronous_custom_protocol`（[lib.rs:4954-4962](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4954-L4962)），在 Linux 上还与 web context 绑定（[lib.rs:4934-4952](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4934-L4952)）。全程没有监听端口。

URL 由 `convertFileSrc` 拼（[core.js:13-20](../../../tauri/crates/tauri/scripts/core.js#L13-L20)）：Linux/macOS 是 `ipc://localhost/<path>`，Windows/Android 是 `http(s)://ipc.localhost/<path>`。`path` 是 `encodeURIComponent(cmd)`，所以 `plugin:fs|read` 会变成 `plugin%3Afs%7Cread`。

三个请求头的用途（常量在 [protocol.rs:24-30](../../../tauri/crates/tauri/src/ipc/protocol.rs#L24-L30)，写入在 [ipc-protocol.js:31-35](../../../tauri/crates/tauri/scripts/ipc-protocol.js#L31-L35)）：

- `Tauri-Callback` / `Tauri-Error`：两个回调 id，Rust 侧解析成 `CallbackFn`。注意它们的角色是"成功走哪个、失败走哪个"，而不是"谁发的"。
- `Tauri-Invoke-Key`：每次启动随机生成的 z85 串（[lib.rs:1265-1269](../../../tauri/crates/tauri/src/lib.rs#L1265-L1269)），值来自 [ipc-protocol.js:12](../../../tauri/crates/tauri/scripts/ipc-protocol.js#L12)，故意声明在 `invoke` 定义之外以免被 `toString()` 泄漏（注释见 [ipc-protocol.js:6-11](../../../tauri/crates/tauri/scripts/ipc-protocol.js#L6-L11)）。它是"这个请求来自被我们注入过的 frame"的凭证。
- `Content-Type`：决定 body 走 `Raw` 还是 `Json`（[process-ipc-message-fn.js:8-16](../../../tauri/crates/tauri/scripts/process-ipc-message-fn.js#L8-L16) 判 `ArrayBuffer`/视图/数组 → `application/octet-stream`，否则 `application/json`）。

`parse_invoke_request`（[protocol.rs:434-550](../../../tauri/crates/tauri/src/ipc/protocol.rs#L434-L550)）的还原规则：

1. `cmd` 取自 **path**：去掉开头 `/` 再 percent-decode（[protocol.rs:441-445](../../../tauri/crates/tauri/src/ipc/protocol.rs#L441-L445)）。
2. `has_payload = !body.is_empty()`（[protocol.rs:449](../../../tauri/crates/tauri/src/ipc/protocol.rs#L449)），专为 Android 读不到 body 的场景准备。
3. `content_type` 来自头，缺省 `application/octet-stream`（[protocol.rs:452-458](../../../tauri/crates/tauri/src/ipc/protocol.rs#L452-L458)）。
4. `invoke_key`（[protocol.rs:479-485](../../../tauri/crates/tauri/src/ipc/protocol.rs#L479-L485)）、`url` 来自 **`Origin` 头**（[protocol.rs:487-495](../../../tauri/crates/tauri/src/ipc/protocol.rs#L487-L495)）、`callback`/`error`（[protocol.rs:497-516](../../../tauri/crates/tauri/src/ipc/protocol.rs#L497-L516)）逐个取头。
5. body：octet-stream → `Raw`；json → `serde_json::from_slice::<Value>`（[protocol.rs:521-534](../../../tauri/crates/tauri/src/ipc/protocol.rs#L521-L534)）；其他 MIME 直接 `Err`。
6. `headers` 是**整个 `parts.headers`**（[protocol.rs:545](../../../tauri/crates/tauri/src/ipc/protocol.rs#L545)），也就是 `Tauri-*` 这些内部头会原样进入 `Request::headers()` 暴露给命令。

### 4. 响应侧：`Tauri-Response` 决定 JS 走 resolve 还是 reject

`get` 的响应组装在 [protocol.rs:107-139](../../../tauri/crates/tauri/src/ipc/protocol.rs#L107-L139)：按 `InvokeResponse` 写 `Tauri-Response: ok|error`，`Json` 用 `application/json`，`Raw` 用 `application/octet-stream`，`Err` 也走 `application/json`（body 是 `InvokeError.0` 序列化后的字节，[protocol.rs:121-124](../../../tauri/crates/tauri/src/ipc/protocol.rs#L121-L124)），**状态码始终 200**。另外 [protocol.rs:48-57](../../../tauri/crates/tauri/src/ipc/protocol.rs#L48-L57) 给每个响应加 `Access-Control-Allow-Origin: *` 并只 `Expose-Headers: Tauri-Response`——所以 JS 读不到 `Tauri-Callback`。

JS 侧对应逻辑在 [ipc-protocol.js:42-57](../../../tauri/crates/tauri/scripts/ipc-protocol.js#L42-L57)：`Tauri-Response === 'ok'` 就选成功回调，否则选失败回调；再按 content-type 决定 `json()` / `text()` / `arrayBuffer()`。

### 5. 命令分派：三层函数调用 + 一个宏生成的 `match`

- [mod.rs:485-487](../../../tauri/crates/tauri/src/manager/mod.rs#L485-L487) `run_invoke_handler` 就是 `(self.webview.invoke_handler)(invoke)`，返回 `bool` 表示"有没有人认领"。
- [mod.rs:492-498](../../../tauri/crates/tauri/src/manager/mod.rs#L492-L498) `run_plugin_invoke_handler` 转给 `PluginStore`；实现在 [plugin.rs:989-1001](../../../tauri/crates/tauri/src/plugin.rs#L989-L1001)：按名字找到插件就 `p.extend_api(invoke)`，**找不到插件时 `reject("plugin {plugin} not found")` 并返回 `true`**（已认领）。
- `#[command]` 宏展开（[wrapper.rs:312-367](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L312-L367)）产出三样东西：原函数本身；一个只返回命令名字面量的 `__tauri_command_name_{fn}` 宏（改名逻辑在 [wrapper.rs:288-297](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L288-L297)）；以及名为 `__cmd__{fn}` 的 wrapper 宏（命名规则见 [mod.rs:15-17](../../../tauri/crates/tauri-macros/src/command/mod.rs#L15-L17)），后者有两个 arm：`@metadata` 和 `($path, $invoke)`。
- 运行时 arm（[wrapper.rs:343-360](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L343-L360)）第一件事是把 `$invoke` 解构成 `Invoke { message, resolver, acl }`（[wrapper.rs:353](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L353)）。
- 参数提取：每个形参变成一次 `CommandArg::from_command(CommandItem { plugin, name, key, message: &message, acl: &acl })`（[wrapper.rs:495-503](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L495-L503)）。同步命令用 `match arg { Ok(a) => a, Err(e) => { resolver.invoke_error(e); return true } }` 短路（[wrapper.rs:432-435](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L432-L435)）；异步命令用 `#(#args?)` 把错误升进 future（[wrapper.rs:402-409](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L402-L409)）。
- `generate_handler!`（[handler.rs:144-184](../../../tauri/crates/tauri-macros/src/command/handler.rs#L144-L184)）拼出 `move |invoke| { let cmd = invoke.message.command(); match cmd { <名字宏>() => <wrapper>!(path, invoke), ... _ => return false } }`。关键点：match 的 pattern 是**命令名字符串字面量**（[handler.rs:171](../../../tauri/crates/tauri-macros/src/command/handler.rs#L171)、[handler.rs:177](../../../tauri/crates/tauri-macros/src/command/handler.rs#L177)），不是 Rust 函数名，这正是 `rename = "..."` 能生效的机制。
- 落空返回 `false`，由 [mod.rs:2315](../../../tauri/crates/tauri/src/webview/mod.rs#L2315) / [mod.rs:2319-2321](../../../tauri/crates/tauri/src/webview/mod.rs#L2319-L2321) 转成 `Command {command} not found`。

### 6. ACL：三层结构，构建期摊平，运行期只查表

三个阶段分别由三个文件负责：

1. **声明期 —— `capability.rs`**：`Capability`（[capability.rs:110-117](../../../tauri/crates/tauri-utils/src/acl/capability.rs#L110-L117)）是 app 作者手写的那份 JSON，字段本体在 [capability.rs:163](../../../tauri/crates/tauri-utils/src/acl/capability.rs#L163) 的 `windows`、[capability.rs:174](../../../tauri/crates/tauri-utils/src/acl/capability.rs#L174) 的 `webviews`、`local`/`remote`（远程形态见 [capability.rs:241-249](../../../tauri/crates/tauri-utils/src/acl/capability.rs#L241-L249)）以及 `permissions`。`PermissionEntry`（[capability.rs:23-34](../../../tauri/crates/tauri-utils/src/acl/capability.rs#L23-L34)）支持两种写法：纯引用，或"引用 + 就地追加 scope"。平台过滤在 [capability.rs:209-215](../../../tauri/crates/tauri-utils/src/acl/capability.rs#L209-L215)。
2. **目录期 —— `manifest.rs`**：`PermissionFile`（[manifest.rs:35-46](../../../tauri/crates/tauri-utils/src/acl/manifest.rs#L35-L46)）是插件仓库里写的 toml/json 片段，被 `Manifest::new`（[manifest.rs:63-97](../../../tauri/crates/tauri-utils/src/acl/manifest.rs#L63-L97)）合并成 `Manifest`（[manifest.rs:50-59](../../../tauri/crates/tauri-utils/src/acl/manifest.rs#L50-L59)）——即"这个插件一共定义了哪些 permission / set / default"。它只描述可能性，不描述任何窗口。
3. **摊平期 —— `resolved.rs`**：`Resolved::resolve_with_base_scope_id`（[resolved.rs:146-258](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L146-L258)）把 capability × permission 展开成运行期表格：`allowed_commands`、`denied_commands`、`command_scope`、`global_scope`（[resolved.rs:113-124](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L113-L124)）。每条 `ResolvedCommand`（[resolved.rs:272-310](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L272-L310)）带上 `context`（由 capability 的 `local`/`remote` 展开，[resolved.rs:280-291](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L280-L291)）、窗口/视图 glob（[resolved.rs:303-304](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L303-L304)）和 `scope_id`。

时间上它发生在 **build 期**：`tauri-build` 收集清单并写 `acl-manifests.json`（[acl.rs:408-430](../../../tauri/crates/tauri-build/src/acl.rs#L408-L430)，app manifest 只在非空时插入 [acl.rs:425](../../../tauri/crates/tauri-build/src/acl.rs#L425)），`tauri-codegen` 读取后调用 `Resolved::resolve`（[context.rs:401](../../../tauri/crates/tauri-codegen/src/context.rs#L401)）并用 `runtime_authority!` 宏（[context.rs:410](../../../tauri/crates/tauri-codegen/src/context.rs#L410)）把结果编成常量。`RuntimeAuthority::new`（[authority.rs:108-130](../../../tauri/crates/tauri/src/ipc/authority.rs#L108-L130)）只是把这些表搬进字段。

`resolve_access`（[authority.rs:458-489](../../../tauri/crates/tauri/src/ipc/authority.rs#L458-L489)）的判定顺序是 **deny → allow → 标签过滤**：

1. `is_denied(command, origin)`（[authority.rs:454-456](../../../tauri/crates/tauri/src/ipc/authority.rs#L454-L456)）：只要 `denied_commands` 里有一条该 command 的记录且 `origin.matches(&cmd.context)` 为真，立即 `None`。**这一步完全不看 window/webview**，注释在 [authority.rs:459-461](../../../tauri/crates/tauri/src/ipc/authority.rs#L459-L461) 明说。
2. 取 `allowed_commands.get(command)`，过滤条件是 `origin.matches(context) && (webviews 任一匹配 webview || windows 任一匹配 window)`（[authority.rs:472-481](../../../tauri/crates/tauri/src/ipc/authority.rs#L472-L481)）。注意是 **OR**：窗口匹配或视图匹配，任一即可。
3. 过滤后为空 → `None`。

`ResolvedCommand` 里 `allow`/`deny` 的作用域语义差别就在这：`deny` 只按 `context`（本地/远程）生效，是"全局否决"；`allow` 额外受 `windows`/`webviews` 约束，是"按窗口放行"。

scope 是另一件事：它**不参与命令是否被拒**。`ResolvedCommand.scope_id` 由 `CommandScope::resolve`（[authority.rs:520-551](../../../tauri/crates/tauri/src/ipc/authority.rs#L520-L551)）在参数提取阶段读出来，作为 `CommandScope<T>` 参数注入命令（[authority.rs:627-643](../../../tauri/crates/tauri/src/ipc/authority.rs#L627-L643)），匹配逻辑在命令自己手里（`matches`，[authority.rs:612-624](../../../tauri/crates/tauri/src/ipc/authority.rs#L612-L624)，deny 先判，allow 为空则视为通过）。

### 7. 命令名规则：`plugin:<name>|cmd` 必须在三处对齐

同一个字符串在四个地方被独立拼出来：

1. **宏侧**：`__tauri_command_name_{fn}` 返回裸函数名（或 `rename` 值），**不带任何前缀**（[wrapper.rs:288-297](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L288-L297)）。
2. **ACL 摊平侧**：`format!("plugin:{key}|{cmd}")`，其中 `core:` 前缀要被剥掉（[resolved.rs:190-205](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L190-L205) 的 allow 与 [resolved.rs:207-222](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L207-L222) 的 deny 各写一遍同样的分支）。
3. **TS 侧**：模板串 `` `plugin:${plugin}|${cmd}` ``（例如 [core.ts:248](../../../tauri/packages/api/src/core.ts#L248)、[core.ts:336](../../../tauri/packages/api/src/core.ts#L336)）。
4. **分派侧**：先剥 `plugin:` 再按 `|` 切（[mod.rs:2220-2226](../../../tauri/crates/tauri/src/webview/mod.rs#L2220-L2226)），然后 [mod.rs:2264](../../../tauri/crates/tauri/src/webview/mod.rs#L2264) 把 `message.command` **改写回裸命令名**，宏的 match 才可能命中。

另外 `removeUnusedCommands` 用的白名单文件是第五处（[build.rs:486-515](../../../tauri/crates/tauri-utils/src/acl/build.rs#L486-L515)，同样有 `core:` 剥离分支）。

插件名的来源也不止一处：`generate_handler![...]` 的 `#![plugin(x)]` 内属性会把 `x` 的 `_` 换成 `-`（[handler.rs:76-81](../../../tauri/crates/tauri-macros/src/command/handler.rs#L76-L81)），否则从 `CARGO_PKG_NAME` 里剥 `tauri-plugin-` 前缀（[handler.rs:85-89](../../../tauri/crates/tauri-macros/src/command/handler.rs#L85-L89)）；而构建期读权限时不仅剥前缀还 `to_lowercase().replace('_', "-")`（[build.rs:153](../../../tauri/crates/tauri-utils/src/acl/build.rs#L153)）。见坑 4。

### 8. 拒绝路径一览

| 触发点 | Rust 侧产物 | TS 侧形态 |
| --- | --- | --- |
| `parse_invoke_request` 返回 `Err(String)` | HTTP **500**、`text/plain`、body 是那句错误文本（[protocol.rs:143-151](../../../tauri/crates/tauri/src/ipc/protocol.rs#L143-L151)） | 无 `Tauri-Response` 头 ⇒ 选 error 回调；`text()` ⇒ `reject("missing Tauri-Invoke-Key header")` 之类**字符串** |
| 找不到 webview label | HTTP 500、`text/plain`、`"failed to acquire webview reference"`（[protocol.rs:153-161](../../../tauri/crates/tauri/src/ipc/protocol.rs#L153-L161)） | 同上 |
| 方法不是 POST/OPTIONS | HTTP **405**、`text/plain`（[protocol.rs:172-180](../../../tauri/crates/tauri/src/ipc/protocol.rs#L172-L180)） | 同上 |
| `invoke_key` 不匹配 | **什么都不返回**，函数直接 `return`（[mod.rs:2163-2177](../../../tauri/crates/tauri/src/webview/mod.rs#L2163-L2177)） | Promise 永挂起（见坑 1） |
| ACL 拒绝（debug） | 200 + `Tauri-Response: error`，body 是 `resolve_access_message(...)` 的长文本 | `reject(<那段多行说明文字>)` |
| ACL 拒绝（release） | 200 + `Tauri-Response: error`，`"Command {cmd} not allowed by ACL"`（[mod.rs:2256-2259](../../../tauri/crates/tauri/src/webview/mod.rs#L2256-L2259)） | 同上，字符串 |
| 插件未注册 | 200 + error，`"plugin {plugin} not found"`（[plugin.rs:997-998](../../../tauri/crates/tauri/src/plugin.rs#L997-L998)） | 同上 |
| 命令不在 match 里 | 200 + error，`"Command {cmd} not found"`（[mod.rs:2315](../../../tauri/crates/tauri/src/webview/mod.rs#L2315)、[mod.rs:2320](../../../tauri/crates/tauri/src/webview/mod.rs#L2320)） | 同上 |
| 参数提取失败 | 200 + error，`invalid args \`{key}\` for command \`{name}\`: {serde}`（[error.rs:58-60](../../../tauri/crates/tauri/src/error.rs#L58-L60) 的 `Display`） | 同上 |

规律：只有传输层的失败会用到非 200 状态码。业务层的拒绝一律是 **200 + `Tauri-Response: error`**，所以从 `fetch` 的角度看它们是"成功"的；`catch` 拿到的东西在默认情况下都是字符串，需要一个 JSON 值才能得到对象——即命令里显式 `reject` 一个可序列化结构体时。

### 9. 必须回答：不进入命令函数体的所有闸门（按执行顺序）

| # | 闸门 | 位置 | 判定依据 |
| --- | --- | --- | --- |
| 0 | pattern 无法识别 | [ipc.js:167-177](../../../tauri/crates/tauri/scripts/ipc.js#L167-L177) | `__TAURI_PATTERN__.pattern` 既不是 `brownfield` 也不是 `isolation`：只打日志，消息根本不发出，Promise 永挂 |
| 1 | 请求格式非法 | [protocol.rs:434-534](../../../tauri/crates/tauri/src/ipc/protocol.rs#L434-L534) | 缺 `Tauri-Invoke-Key` / `Origin` / `Tauri-Callback` / `Tauri-Error` 任一；`Content-Type` 不是 json 或 octet-stream；JSON body 解析失败 |
| 2 | invoke key 不匹配 | [mod.rs:2163-2177](../../../tauri/crates/tauri/src/webview/mod.rs#L2163-L2177) | `request.invoke_key != manager.invoke_key()`，即请求不是被我们注入过的 frame 发的 |
| 3 | ACL 未命中 | [mod.rs:2232-2261](../../../tauri/crates/tauri/src/webview/mod.rs#L2232-L2261) | 三个前提任一成立（是 `plugin:` 命令 / app 定义了 ACL manifest / 来源非 local），且不是 fetch-channel 特例，且 `resolve_access` 返回 `None` |
| 4 | 插件不存在 | [plugin.rs:989-1001](../../../tauri/crates/tauri/src/plugin.rs#L989-L1001) | `PluginStore` 里没有该 `name()` |
| 5 | 命令名不在 match 中 | [handler.rs:177-181](../../../tauri/crates/tauri-macros/src/command/handler.rs#L177-L181) | 宏生成的字符串字面量集合里没有这个 `cmd` |
| 6 | 参数无法提取 | [command.rs:96-118](../../../tauri/crates/tauri/src/ipc/command.rs#L96-L118) | 形参键为空 / 用了 `Raw` body 但要 JSON 值 / payload 里缺这个键；或反序列化类型不匹配 |
| 7 | scope 反序列化失败 | [authority.rs:526-551](../../../tauri/crates/tauri/src/ipc/authority.rs#L526-L551) | capability 里写的 scope 值与该命令声明的 `ScopeObject` 类型不兼容，`CommandScope::resolve` 返回 `Err` |

注意闸门 3 的**跳过条件**：纯本地的 app 自定义命令，只要 app 侧完全没定义权限清单（`has_app_manifest()` 为假，[authority.rs:132-134](../../../tauri/crates/tauri/src/ipc/authority.rs#L132-L134) → [mod.rs:296-298](../../../tauri/crates/tauri-utils/src/acl/mod.rs#L296-L298) → `acl.contains_key("__app-acl__")`），ACL 检查整段不执行。这是"没写 capability 也能调自定义命令"的原因，也是为什么"加了第一条 app 权限之后原本能跑的命令突然被拒"。

另外 `Tauri-Channel-Id` 相关的 `plugin:__TAURI_CHANNEL__|fetch` 被显式豁免（[mod.rs:2233-2234](../../../tauri/crates/tauri/src/webview/mod.rs#L2233-L2234)，命令名定义在 [channel.rs:29-31](../../../tauri/crates/tauri/src/ipc/channel.rs#L29-L31)），否则大响应体回传会被自己的 ACL 掐死。

## handoff

**H4 —— 交给 07（插件命令如何注册）**：本文只讲到 `run_plugin_invoke_handler` 按 `p.name() == plugin` 找到插件并调 `extend_api`（[plugin.rs:989-1001](../../../tauri/crates/tauri/src/plugin.rs#L989-L1001)）。07 需要接着讲清：`Builder::invoke_handler` 如何把 `generate_handler!` 的闭包塞进 plugin 的 `invoke_handler` 字段、`extend_api` 默认实现返回 `false`（[plugin.rs:113-115](../../../tauri/crates/tauri/src/plugin.rs#L113-L115)）与覆盖实现（[plugin.rs:854-856](../../../tauri/crates/tauri/src/plugin.rs#L854-L856)）的差别，以及 `#![plugin(name)]` 内属性在真实插件里怎么和 `Cargo.toml` 的 `tauri-plugin-` 前缀对齐。注意 `CommandItem.plugin`（[command.rs:23-24](../../../tauri/crates/tauri/src/ipc/command.rs#L23-L24)）的值来自**宏展开期的 `CARGO_PKG_NAME`**（[wrapper.rs:236-240](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L236-L240)），不是来自请求里的 `plugin:` 段，这个事实 07 必须继承。

**H4 —— 交给 11（TS 侧如何拼命令名）**：本文只确认了拼串格式 `plugin:${plugin}|${cmd}`（[core.ts:248](../../../tauri/packages/api/src/core.ts#L248)）和 URL 里的 percent-encoding（[core.js:15-18](../../../tauri/crates/tauri/scripts/core.js#L15-L18) → [protocol.rs:443-445](../../../tauri/crates/tauri/src/ipc/protocol.rs#L443-L445)）。11 需要覆盖：`packages/api` 各模块里插件名的字面量约定、`invoke` 的 `args` 键名为何是 camelCase（宏侧 `to_lower_camel_case`，[wrapper.rs:541-545](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L541-L545)）、`SERIALIZE_TO_IPC_FN`（`__TAURI_TO_IPC_KEY__`）在 [core.ts:59](../../../tauri/packages/api/src/core.ts#L59) / [ipc.js:99](../../../tauri/crates/tauri/scripts/ipc.js#L99) / [process-ipc-message-fn.js:22](../../../tauri/crates/tauri/scripts/process-ipc-message-fn.js#L22) 三处的同步要求，以及 `Channel` 的 `plugin:resources|close` 这类反例。

## 读源码时的坑

1. **`invoke_key` 不匹配不是报错，是永不返回。** [mod.rs:2176](../../../tauri/crates/tauri/src/webview/mod.rs#L2176) 只有 `return`，没有 `resolver.reject`。自定义协议路径下就更隐蔽：[protocol.rs:75-141](../../../tauri/crates/tauri/src/ipc/protocol.rs#L75-L141) 传给 `on_message` 的 responder 闭包再也不会被调用，那次 `fetch` 拿不到任何响应，前端 `await invoke(...)` 既不 resolve 也不 reject。对比之下"缺 `Tauri-Invoke-Key` 头"（[protocol.rs:479-485](../../../tauri/crates/tauri/src/ipc/protocol.rs#L479-L485)）会老实返回 500。同一个凭证的两个失败模式完全不一样。（WebView 最终会不会给一个网络错误兜底，取决于 wry/WebKitGTK，本仓库内无法确认——未确认。）

2. **`format_callback` 那条 eval 路径不是主路径。** Linux/X11 的 brownfield 正常流程里，响应是 HTTP body，`format_callback`/`format_result`（[format_callback.rs:111-119](../../../tauri/crates/tauri/src/ipc/format_callback.rs#L111-L119)）一次都不会被调用；它只在 postMessage 兜底路径（[protocol.rs:370-418](../../../tauri/crates/tauri/src/ipc/protocol.rs#L370-L418)）里出现，那时才需要把结果拼进 JS 源码，才需要 `JSON.parse('...')`（[format_callback.rs:64-72](../../../tauri/crates/tauri/src/ipc/format_callback.rs#L64-L72)）和 `'`/`\` 转义（逃逸风险的解释在 [format_callback.rs:36-42](../../../tauri/crates/tauri/src/ipc/format_callback.rs#L36-L42) 的 Safety 注释里）。换句话说：**JSON 注入面只在降级路径上打开**。另外连大小都是分歧的：JSON 超过 `MIN_JSON_PARSE_LEN`（10 KiB，[format_callback.rs:23](../../../tauri/crates/tauri/src/ipc/format_callback.rs#L23)）才走 `JSON.parse`，而 postMessage 路径的普通 JSON 又可能先被 `Channel` 截走（[protocol.rs:371-388](../../../tauri/crates/tauri/src/ipc/protocol.rs#L371-L388)），阈值是 8192（[channel.rs:36](../../../tauri/crates/tauri/src/ipc/channel.rs#L36)）。

3. **`deny` 一旦命中，窗口白名单就是废纸。** [authority.rs:469-471](../../../tauri/crates/tauri/src/ipc/authority.rs#L469-L471) 先判 `is_denied`，而 `denied_on`（[authority.rs:440-451](../../../tauri/crates/tauri/src/ipc/authority.rs#L440-L451)）只按 `context`（本地/远程）过滤，**完全不看 `windows`/`webviews`**。所以给 `secondary-window` 写一条 deny 会连带把 `main` 上的同名命令一起干掉，只要 origin 相同。照抄 `caps` 里 `windows: ["*"]` 的直觉在这里会踩坑。

4. **插件名有三个不同的归一化规则。** `#![plugin(my_plugin)]` → `my-plugin`（[handler.rs:76-81](../../../tauri/crates/tauri-macros/src/command/handler.rs#L76-L81)）；从 `CARGO_PKG_NAME` 剥前缀 → **原样保留**，不转换大小写和 `_`（[wrapper.rs:236-240](../../../tauri/crates/tauri-macros/src/command/wrapper.rs#L236-L240)）；构建期读权限 → `to_lowercase().replace('_', "-")`（[build.rs:153](../../../tauri/crates/tauri-utils/src/acl/build.rs#L153)）。三者只有在"包名全小写且不含下划线、且以 `tauri-plugin-` 开头"时才一致。包名不以此开头时 `CARGO_PKG_NAME` 分支直接给出 `None`，`CommandItem.plugin` 变 `None`，`GlobalScope` 会退回用 `APP_ACL_KEY` 查表（[authority.rs:672-681](../../../tauri/crates/tauri/src/ipc/authority.rs#L672-L681)），而 ACL 侧用的仍是插件自己的 key——两边悄悄错开。

5. **两种传输给 ACL 的 `url` 来源不同。** 自定义协议路径的 `url` 来自 `Origin` **请求头**（[protocol.rs:487-495](../../../tauri/crates/tauri/src/ipc/protocol.rs#L487-L495)）；postMessage 路径来自 `request.uri()` 并 `.expect("invalid IPC request URL")`（[protocol.rs:305](../../../tauri/crates/tauri/src/ipc/protocol.rs#L305)，畸形 URI 会 panic）。而 `is_local_url`（[mod.rs:2106-2154](../../../tauri/crates/tauri/src/webview/mod.rs#L2106-L2154)）就吃这个值来决定 `Origin::Local` 还是 `Origin::Remote`。也就是说：同一次 `invoke`，走自定义协议和走降级路径可能被判成不同的 origin，进而命中不同的 `ExecutionContext`。

6. **`InvokeBody::Json` 和 `InvokeResponseBody::Json` 不是一个东西。** 前者是已解析的 `serde_json::Value`（[mod.rs:59-64](../../../tauri/crates/tauri/src/ipc/mod.rs#L59-L64)），后者是已经序列化好的 `String`（[mod.rs:99-104](../../../tauri/crates/tauri/src/ipc/mod.rs#L99-L104)）。两者之间只有单向的 `From`（[mod.rs:118-125](../../../tauri/crates/tauri/src/ipc/mod.rs#L118-L125)）。所以"请求里能按 key 取值、响应里不能"不是遗漏，是设计：请求侧要给 `CommandItem` 的 deserializer 按键取值（[command.rs:96-118](../../../tauri/crates/tauri/src/ipc/command.rs#L96-L118)），响应侧只需要能塞进 HTTP body 或 eval 字符串。

7. **capability 没写 `windows` 时，`allow` 退化成"任何窗口都不匹配"——等于什么都不允许。** [resolved.rs:303-304](../../../tauri/crates/tauri-utils/src/acl/resolved.rs#L303-L304) 把空数组原样存成空 `Vec<glob::Pattern>`，而 [authority.rs:477-478](../../../tauri/crates/tauri/src/ipc/authority.rs#L477-L478) 是 `windows.iter().any(...)`——空集合恒为 `false`。仓库里也没有任何地方把空 `windows` 补成 `["*"]`（`RuntimeAuthority::__allow_command` 是唯一显式用 `"*"` 的地方，[authority.rs:136-146](../../../tauri/crates/tauri/src/ipc/authority.rs#L136-L146)，但它只给内部测试/动态授权用）。`CapabilityBuilder::new` 同样把 `windows` 初始化成空（[capability_builder.rs:31-42](../../../tauri/crates/tauri/src/ipc/capability_builder.rs#L31-L42)），忘了 `.window(...)` 就什么都调不动。
