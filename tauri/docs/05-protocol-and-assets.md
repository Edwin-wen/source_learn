---
doc_id: 05-protocol-asset
title: Tauri v2 前端资源协议（tauri:// / asset://）、资源嵌入与 CSP 注入
owner: protocol-asset
status: done
confidence: medium
generated_at: 2026-12-14
---

# 05 · 协议与资源

## 1. 一句话定位

Tauri 不用 HTTP 服务器，而是把 `frontendDist` 目录在**编译期**压成一张 brotli 的 `phf` 表 `include_bytes!` 进二进制，运行时由 wry 注入的**自定义 URI scheme handler** 在进程内把它当作 HTTP 响应回给 WebView；`tauri://` 负责前端资源、`asset://` 负责用户磁盘上的媒体文件（受 scope 约束）、`isolation-<uuid>:` 负责隔离模式的 iframe，CSP 则在同一个 handler 里以响应头（而不是 `<meta>`）的形式动态生成。

### 1.1 为什么没有 localhost HTTP 服务器

`crates/tauri` 里没有任何 `TcpListener` / `axum` / `hyper::Server`（我 grep 过全 crate，仅有 `crates/tauri-cli` 的 dev server 用到 axum）。原因在代码里能读出四条：

1. **origin 必须稳定且不出进程**。`AssetProtocolConfig` 之外，`use_https_scheme` 的文档直接写明「Changing this value between releases will change the IndexedDB, cookies and localstorage location and your app will not be able to access the old data」[mod.rs:1311-1319](../../../tauri/crates/tauri/src/webview/mod.rs#L1311-L1319)。换成随机端口的 localhost 服务器，origin 每次启动都变，Web 存储直接作废。
2. **不占端口、不被本机其他进程访问**。监听 `127.0.0.1:xxxx` 意味着本机任意进程（含浏览器里的恶意页面）都能打这个端口，还要额外做 token / Host 校验。
3. **请求直接进 handler，能做 Range / HEAD / 流式读**，不必为了一个 `<video>` 起一套 tokio HTTP 服务；`asset.rs` 里手写了 206、`multipart/byteranges`、`MAX_LEN` 分片 [asset.rs:99-237](../../../tauri/crates/tauri/src/protocol/asset.rs#L99-L237)。
4. **移动端 dev 才需要真的发网络请求**：`PROXY_DEV_SERVER = cfg!(all(dev, mobile))`，注释说明「we do not get a secure context without the custom protocol that proxies to the dev server」[webview.rs:43](../../../tauri/crates/tauri/src/manager/webview.rs#L43)——即便如此，前端看到的 origin 仍是 `tauri://localhost`，网络请求是 handler 内部用 `reqwest` 反向代理出去的 [tauri.rs:195-272](../../../tauri/crates/tauri/src/protocol/tauri.rs#L195-L272)。

**唯一的例外是开发工具链**：`tauri dev` 在没有 `devUrl` 时会用 `axum` 起一个 lib 在 1430 起的内置 dev server，并把 `build.devUrl` 动态改写成 `http://<addr>` [dev.rs:239](../../../tauri/crates/tauri-cli/src/dev.rs#L239)、[builtin_dev_server.rs:30](../../../tauri/crates/tauri-cli/src/dev/builtin_dev_server.rs#L30)。此时主框架压根不走 `tauri://`，而是直接加载 `http://127.0.0.1:1430`。这是 dev-only 的 CLI 行为，不是运行时行为。

两套协议的 origin 规则集中在 `protocol::origin`：Windows/Android 返回 `http(s)://{scheme}.localhost`，其余平台返回 `{scheme}://localhost` [mod.rs:33-40](../../../tauri/crates/tauri/src/protocol/mod.rs#L33-L40)；wry 侧的注册点在 `with_asynchronous_custom_protocol` [lib.rs:4934-4964](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4934-L4964)。

## 2. 主时序图（release / Linux/X11 主线）

```mermaid
sequenceDiagram
  autonumber
  participant WV as WebView (webkit2gtk)
  participant WRY as tauri-runtime-wry
  participant TP as protocol::tauri::get
  participant AM as AppManager::get_asset
  participant EA as EmbeddedAssets (brotli+phf)
  participant CSP as set_csp

  WV->>WRY: GET tauri://localhost/
  WRY->>TP: handler(label, request, responder)
  TP->>TP: strip_prefix("tauri://localhost") 去掉 query/fragment
  TP->>AM: get_asset("/index.html", request_is_https)
  AM->>AM: percent_decode -> 去前导 / -> AssetKey
  AM->>EA: get(AssetKey("/index.html"))
  EA-->>AM: BrotliDecompress 后的 HTML(含 __TAURI_SCRIPT_NONCE__ 令牌)
  AM->>CSP: HTML + csp_hashes("index.html")
  CSP-->>AM: 就地替换 nonce 令牌 + 生成 DirectiveMap
  AM-->>TP: Asset { bytes, mime_type, csp_header }
  TP-->>WRY: 200 + Content-Type + Content-Security-Policy
  WRY-->>WV: 渲染 index.html(origin = tauri://localhost)

  WV->>WRY: GET asset://localhost/%2Fhome%2Fu%2Fa.png
  WRY->>WRY: protocol::asset::get(scope, window_origin)
  Note over WRY: percent_decode -> SafePathBuf -> scope.is_allowed
  WRY->>WRY: tokio::fs::File::open + 前 8192B 嗅探 MIME
  WRY-->>WV: 200 / 206(Range) / 403 / 404
```

## 3. 关键数据结构表

| 结构 | 位置 | 要点 |
| --- | --- | --- |
| `UriSchemeProtocolHandler` | [mod.rs:64-65](../../../tauri/crates/tauri/src/webview/mod.rs#L64-L65) | `Box<dyn Fn(&str, http::Request<Vec<u8>>, UriSchemeResponder) + Send + Sync>`；第一个 `&str` 是 **webview label**，不是 URI |
| `UriSchemeProtocol<R>` | [webview.rs:63-68](../../../tauri/crates/tauri/src/manager/webview.rs#L63-L68) | 公开注册用的版本，签名换成 `(UriSchemeContext, Request, UriSchemeResponder)` |
| `UriSchemeResponder` | [app.rs:2866-2874](../../../tauri/crates/tauri/src/app.rs#L2866-L2874) | 包一层 `FnOnce(Response)`；异步 handler 靠它回包 |
| `Asset` | [mod.rs:159-168](../../../tauri/crates/tauri/src/manager/mod.rs#L159-L168) | `{ bytes, mime_type, csp_header }`，CSP 只在此处以 header 形态存在 |
| `EmbeddedAssets`（运行时） | [assets.rs:115-121](../../../tauri/crates/tauri-utils/src/assets.rs#L115-L121) | `phf::Map<&'static str, &'static [u8]>` + `global_hashes` + `html_hashes` |
| `EmbeddedAssets`（codegen） | [embedded_assets.rs:78-81](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L78-L81) | `BTreeMap<AssetKey, (PathBuf 原始, PathBuf 压缩后)>`，只用于生成 `TokenStream` |
| `AssetKey(String)` | [assets.rs:30](../../../tauri/crates/tauri-utils/src/assets.rs#L30)、[assets.rs:44-82](../../../tauri/crates/tauri-utils/src/assets.rs#L44-L82) | 规范化为「有根、无尾斜杠、Unix 分隔符」；`index.html` 会变成 `/index.html` |
| `CspHash::{Script,Style}` | [assets.rs:88-94](../../../tauri/crates/tauri-utils/src/assets.rs#L88-L94) | 预计算的 `'sha256-…'` 字符串 |
| `CspHashes`（codegen） | [embedded_assets.rs:157-164](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L157-L164) | `scripts` / `inline_scripts: BTreeMap<html路径, Vec<hash>>` / `styles` |
| `Csp` / `CspDirectiveSources` | [config.rs:2947-2955](../../../tauri/crates/tauri-utils/src/config.rs#L2947-L2955) | `Policy(String)` 或 `DirectiveMap`；字符串形态按 `;` 和空格切成分发表 |
| `Scope` / `ScopeInner` | [fs.rs:41-55](../../../tauri/crates/tauri/src/scope/fs.rs#L41-L55) | `Arc<ScopeInner>`，内含 allowed/forbidden 两个 `HashSet<glob::Pattern>` + `MatchOptions` |
| `SafePathBuf` | [mod.rs:43-52](../../../tauri/crates/tauri/src/path/mod.rs#L43-L52) | 只要出现 `Component::ParentDir` 就 `Err` |
| `Pattern::Isolation` | [pattern.rs:17-36](../../../tauri/crates/tauri/src/pattern.rs#L17-L36) | `{ assets: Arc<EmbeddedAssets>, schema, key, crypto_keys }` |
| `RawIsolationPayload` | [isolation.rs:118-125](../../../tauri/crates/tauri-utils/src/pattern/isolation.rs#L118-L125) | `{ nonce: 12B, payload, contentType }`，AES-GCM 密文信封 |

## 4. 逐步走查

### 步骤 1：编译期把目录变成表

`generate_context!` 展开时 `dev` 由 `cfg!(not(feature = "custom-protocol"))` 决定 [context.rs:155](../../../tauri/crates/tauri-macros/src/context.rs#L155)。`context_codegen` 先按 config 决定是否开 CSP：[context.rs:162-174](../../../tauri/crates/tauri-codegen/src/context.rs#L162-L174)（dev 优先 `devCsp`，release 只用 `csp`）。随后分三条路：

- `assets: Some(expr)` → 用户自带实现；
- `dev && dev_url.is_some()` → **空表** `EmbeddedAssets::default()`，什么都不嵌 [context.rs:178-180](../../../tauri/crates/tauri-codegen/src/context.rs#L178-L180)；
- 否则 `EmbeddedAssets::new(frontendDist, …)`，`FrontendDist::Directory` 与 `Files` 都支持 [context.rs:182-207](../../../tauri/crates/tauri-codegen/src/context.rs#L182-L207)。

### 步骤 2：遍历 + 压缩 + 哈希

`RawEmbeddedAssets::new` 用 `WalkDir`（`follow_links(true)`、`contents_first(true)`）过滤掉目录本身，并对每个条目先跑 `csp_hashes.add_if_applicable` [embedded_assets.rs:105-152](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L105-L152)。`add_if_applicable` 只认 `.js` / `.mjs`，读文件后先 `normalize_script_for_csp` 再 sha256，产出 `'sha256-<base64>'` 塞进 `scripts` [embedded_assets.rs:171-199](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L171-L199)。

`compress_file` 的流程：读原始字节 → `map(...)` 回调让调用方改字节 → blake3 内容哈希定文件名 → 写 `$OUT_DIR/tauri-codegen-assets/<hash>.<ext>` → `backdate` 把 mtime 设回 2000-01-01 [embedded_assets.rs:306-391](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L306-L391)、[lib.rs:105-131](../../../tauri/crates/tauri-codegen/src/lib.rs#L105-L131)。压缩等级：`debug_assertions` 时 brotli quality 2，否则 9 [embedded_assets.rs:288-303](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L288-L303)。

### 步骤 3：生成 `include_bytes!` 与 phf 表

`ToTokens` 为每个 asset 生成 `#key => { const _: &[u8] = include_bytes!(#input); include_bytes!(#output) }` [embedded_assets.rs:394-407](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L394-L407)。原始文件那一行只是为了给 cargo 注册依赖（靠死代码消除不占体积）；压缩文件才是真的进二进制。哈希列表按字符串排序后再生成，注释明说是为了让产物不依赖文件系统遍历顺序 [embedded_assets.rs:409-425](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L409-L425)。

从这里可以回答「index.html 的字节序列什么时候定格」：**在 proc-macro 展开期**，即 `rustc` 编译 app crate 之前。此时 HTML 已经被 `dom_query` 解析过一次、注入了 nonce **令牌**（不是真 nonce）、算完了内联脚本哈希、重新序列化，然后 brotli 压死。运行期只会做两件事：解压 + 把令牌换成真 nonce。

### 步骤 4：运行期取资源

`get_asset` 的路径处理顺序是：去尾斜杠 → `percent_decode` → `strip_prefix('/')` → 空串补 `index.html` [mod.rs:402-418](../../../tauri/crates/tauri/src/manager/mod.rs#L402-L418)。然后四级回退：精确 → `{path}.html` → `{path}/index.html` → `index.html` [mod.rs:420-447](../../../tauri/crates/tauri/src/manager/mod.rs#L420-L447)。

**目录穿越的两道防线不在这里**：`get_asset` 只查表，表里没有的键天然取不到，所以 `tauri://localhost/../../etc/passwd` 不可能读到文件系统。真正需要防穿越的是 `asset://`，它在 `asset.rs` 里做。

### 步骤 5：`tauri://` handler

`protocol::tauri::get` 返回闭包，内部 `async_runtime::spawn` 后调 `get_response` [tauri.rs:27-114](../../../tauri/crates/tauri/src/protocol/tauri.rs#L27-L114)。`get_response` 把整个 URI 串化后 `split(&['?','#']).next()` 丢掉查询串，再 `strip_prefix("tauri://localhost")` [tauri.rs:145-164](../../../tauri/crates/tauri/src/protocol/tauri.rs#L145-L164)。响应构造：先铺 `app.security.headers` 配置的额外头与 `Access-Control-Allow-Origin: {window_origin}` [tauri.rs:166-169](../../../tauri/crates/tauri/src/protocol/tauri.rs#L166-L169)，再依次加 `Content-Type`、`Content-Security-Policy`、body [tauri.rs:175-186](../../../tauri/crates/tauri/src/protocol/tauri.rs#L175-L186)。最后若有 `on_web_resource_request` 回调，让它改响应 [tauri.rs:188-190](../../../tauri/crates/tauri/src/protocol/tauri.rs#L188-L190)。

`use_https_schema` 就是在这里传进去的：`request.uri().scheme() == Some(&Scheme::HTTPS)`。它**只**影响 isolation 分支要往 CSP 的 `default-src` 里补的那个 origin（见步骤 8）。Windows/Android 上同一份代码可能被 `http://tauri.localhost` 或 `https://tauri.localhost` 命中，所以不能写死。

### 步骤 6：三处 handler 的注册点

`prepare_pending_webview` 按顺序注册，且都用 `registered_scheme_protocols` 做去重（用户可以自己先注册同名 scheme）[webview.rs:234-248](../../../tauri/crates/tauri/src/manager/webview.rs#L234-L248)：

- `tauri`：[webview.rs:272-288](../../../tauri/crates/tauri/src/manager/webview.rs#L272-L288)，附带 `web_resource_request_handler`；
- `ipc`：[webview.rs:290-296](../../../tauri/crates/tauri/src/manager/webview.rs#L290-L296)（协议本身属 01）；
- `asset`（feature `protocol-asset`）：从托管的 `Scopes` 里 clone 出 `asset_protocol` scope [webview.rs:370-381](../../../tauri/crates/tauri/src/manager/webview.rs#L370-L381)；
- `isolation`（feature `isolation`）：用 `pattern` 里的 `schema` 注册，把 `assets` 与 `crypto_keys.aes_gcm().raw()` 一起塞进去 [webview.rs:383-402](../../../tauri/crates/tauri/src/manager/webview.rs#L383-L402)。

`window_origin` 的计算在注册之前：`data:` → `"null"`；Windows/Android 且非 http(s) → `protocol::origin(...)`；其他情况 `scheme://host[:port]` [webview.rs:250-270](../../../tauri/crates/tauri/src/manager/webview.rs#L250-L270)。这个字符串就是后面 `Access-Control-Allow-Origin` 的值。

### 步骤 7：`asset://` handler 与 scope

`protocol::asset::get(scope, window_origin)` 收的 `scope` 是 `scope::fs::Scope`（`Clone` 的 `Arc`）[asset.rs:13-31](../../../tauri/crates/tauri/src/protocol/asset.rs#L13-L31)。`get_response` 的处理链：

1. 取 `uri().path()`，去掉开头单个 `/`，`percent_decode` [asset.rs:38-41](../../../tauri/crates/tauri/src/protocol/asset.rs#L38-L41)；
2. `SafePathBuf::new`，含 `..` 直接 403 [asset.rs:45-51](../../../tauri/crates/tauri/src/protocol/asset.rs#L45-L51)、[mod.rs:47-52](../../../tauri/crates/tauri/src/path/mod.rs#L47-L52)；
3. `scope.is_allowed(&safe_path)` 不过就 403 [asset.rs:53-56](../../../tauri/crates/tauri/src/protocol/asset.rs#L53-L56)；
4. `tokio::fs::File::open`，`NotFound`→404、`PermissionDenied`→403 [asset.rs:59-80](../../../tauri/crates/tauri/src/protocol/asset.rs#L59-L80)；
5. 读前 `min(len, 8192)` 字节嗅探 MIME，顺便在「整个文件都被读进 magic_buf」时复用这块 buffer [asset.rs:82-95](../../../tauri/crates/tauri/src/protocol/asset.rs#L82-L95)；
6. 有 `Range` 头走 206：单段截断到 `MAX_LEN = 1000*1024`；多段拼 `multipart/byteranges`；`HEAD` 只回头和 `Content-Length`；否则整文件返回 [asset.rs:99-237](../../../tauri/crates/tauri/src/protocol/asset.rs#L99-L237)。

`Scope` 的匹配选项是安全关键：`require_literal_separator: true`（注释直接引了 GHSA-6mv3-wm7j-h4w5），Unix 上默认 `require_literal_leading_dot: true` [fs.rs:215-242](../../../tauri/crates/tauri/src/scope/fs.rs#L215-L242)。`is_allowed` 先 `try_resolve_symlink_and_canonicalize`（符号链接先 `read_link` 再 canonicalize），再做「forbidden 优先于 allowed」判定 [fs.rs:419-446](../../../tauri/crates/tauri/src/scope/fs.rs#L419-L446)、[fs.rs:469-481](../../../tauri/crates/tauri/src/scope/fs.rs#L469-L481)。

scope 的来源：`app.setup` 时用 `app.config().app.security.asset_protocol.scope` 建 `Scopes` 托管进 state [app.rs:2804-2810](../../../tauri/crates/tauri/src/app.rs#L2804-L2810)；运行时由 `Manager::asset_protocol_scope()` 增删。注意 `scope/mod.rs` 文档里说的 `ScopeManager` **不是**这个模块的东西——`ScopeManager` 在 `ipc/authority.rs`，管的是 ACL 的 command/global scope [authority.rs:684-689](../../../tauri/crates/tauri/src/ipc/authority.rs#L684-L689)，跟 `asset://` 无关。两者同名不同物，见第 6 节坑 6。

### 步骤 8：CSP 注入

`set_csp` 是唯一入口，签名里 `asset: &mut String` 是就地改 HTML [mod.rs:54-60](../../../tauri/crates/tauri/src/manager/mod.rs#L54-L60)。它做两件事：

1. 从 `assets.csp_hashes(asset_path)` 收集 `CspHash::Script/Style`（每个 HTML 路径专属的内联脚本哈希 + 全局的所有 js/style 哈希）[mod.rs:62-80](../../../tauri/crates/tauri/src/manager/mod.rs#L62-L80)、[assets.rs:199-214](../../../tauri/crates/tauri-utils/src/assets.rs#L199-L214)；
2. 对 `script-src` / `style-src` 各调一次 `replace_csp_nonce` [mod.rs:82-105](../../../tauri/crates/tauri/src/manager/mod.rs#L82-L105)。

`replace_csp_nonce` 用 `replace_with_callback` 扫描 `__TAURI_SCRIPT_NONCE__` / `__TAURI_STYLE_NONCE__` 令牌，`OnceCell` 保证**一次响应内只生成一个 nonce**：`getrandom` 取 16 字节 → `u128::from_ne_bytes(...).to_string()` [mod.rs:127-145](../../../tauri/crates/tauri/src/manager/mod.rs#L127-L145)。只要有 nonce 或哈希，就往该指令里补 `'self'`，再 push nonce 和哈希 [mod.rs:146-156](../../../tauri/crates/tauri/src/manager/mod.rs#L146-L156)。

**谁能拿到 nonce**：`inject_nonce_token` 只给 `script[src^='http']`（外链 http 脚本）和 `<style>` 打令牌 [html2.rs:67-77](../../../tauri/crates/tauri-utils/src/html2.rs#L67-L77)、[html2.rs:51-60](../../../tauri/crates/tauri-utils/src/html2.rs#L51-L60)。**内联 `<script>` 完全没有 nonce**，它 100% 依赖 `inject_script_hashes` 算出的哈希 [context.rs:47-66](../../../tauri/crates/tauri-codegen/src/context.rs#L47-L66)。相对路径的 `<script src="index.js">` 也没有 nonce，靠 `'self'` + 该文件的 sha256 进 `global_hashes`。

**CSP 的去向**：`set_csp` 返回 `HashMap<String, CspDirectiveSources>`，被 `Csp::DirectiveMap(...)` 序列化成字符串放进 `Asset.csp_header` [mod.rs:466](../../../tauri/crates/tauri/src/manager/mod.rs#L466)，再由 `tauri.rs` 写成响应头 [tauri.rs:182-184](../../../tauri/crates/tauri/src/protocol/tauri.rs#L182-L184)。`html2::inject_csp`（写 `<meta>` 的那个）在整个仓库里只被 data URL 分支用到 [webview.rs:531-544](../../../tauri/crates/tauri/src/manager/webview.rs#L531-L544)。

### 步骤 9：isolation 的 HTML 流水线

`map_isolation` 在 `EmbeddedAssets::new` 的 `map` 回调里对 isolation 目录的每个 `.html` 做四件事 [context.rs:94-131](../../../tauri/crates/tauri-codegen/src/context.rs#L94-L131)：

1. `inject_codegen_isolation_script` 往 `<head>` 前置一个 `<script nonce="__TAURI_SCRIPT_NONCE__">`，内容是 `IsolationJavascriptCodegen` 的渲染结果 [html2.rs:112-128](../../../tauri/crates/tauri-utils/src/html2.rs#L112-L128)；
2. `inline_isolation` 把所有 `<script src>` 就地替换成文件内容并删掉 `src` 属性 [html2.rs:139-161](../../../tauri/crates/tauri-utils/src/html2.rs#L139-L161)；
3. `inject_nonce_token`，注意这里硬编码了 `Flag(false)`，即**无视**用户的 `dangerousDisableAssetCspModification` [context.rs:117-120](../../../tauri/crates/tauri-codegen/src/context.rs#L117-L120)；
4. `inject_script_hashes` + 把 `IFRAME_STYLE` 的 sha256 推进 `styles` [context.rs:122-125](../../../tauri/crates/tauri-codegen/src/context.rs#L122-L125)、[isolation.rs:16](../../../tauri/crates/tauri-utils/src/pattern/isolation.rs#L16)。

codegen 期还会校验 isolation 目录里至少有一个文件包含 `__TAURI_ISOLATION_HOOK__`，否则直接 panic [context.rs:347-364](../../../tauri/crates/tauri-codegen/src/context.rs#L347-L364)。

### 步骤 10：isolation handler

`protocol::isolation::get` 只服务两件事：`request_to_path` 得到 `"index.html"` 时返回重渲染后的 HTML，**其他路径一律 404** [isolation.rs:21-92](../../../tauri/crates/tauri/src/protocol/isolation.rs#L21-L92)。它的 CSP 是硬编码的 `default-src 'none'; frame-src {frame_src}` 再叠 `set_csp` 的返回 [isolation.rs:43-50](../../../tauri/crates/tauri/src/protocol/isolation.rs#L43-L50)，其中 `frame_src` 在 Windows/Android 是 `http(s)://{schema}.localhost`、其他平台是 `{schema}:` [isolation.rs:29-34](../../../tauri/crates/tauri/src/protocol/isolation.rs#L29-L34)。

最关键的一行是 `IsolationJavascriptRuntime` 的 `render`：拿 build 期嵌进去的 HTML 当模板，用运行期的 `aes_gcm_key`、`window_origin`、`PROCESS_IPC_MESSAGE_FN` 做一次整篇文本替换 [isolation.rs:52-62](../../../tauri/crates/tauri/src/protocol/isolation.rs#L52-L62)。**这是全仓库唯一一个在运行期重写 HTML 正文的地方**，也是 AES 密钥能「每次启动随机、却写进 JS」的原因。

主框架侧的注入是另一个同名文件 [isolation.js:5-17](../../../tauri/crates/tauri/scripts/isolation.js#L5-L17)：它在 `DOMContentLoaded` 后建一个 `sandbox="allow-scripts"`、`id="__tauri_isolation__"` 的隐藏 iframe，`src` 指向 isolation origin，并用 `location.href !== isolation_src` 防止在 iframe 内部再套一层。注入点在 `prepare_pending_webview` [webview.rs:210-220](../../../tauri/crates/tauri/src/manager/webview.rs#L210-L220)。

### 步骤 11：隔离模式的 IPC 路径差异

- **brownfield**：`__TAURI_INTERNALS__.ipc(message)` → 直接 `postMessage` 到 `ipc://` 或 `http://ipc.localhost` [ipc.js:146-150](../../../tauri/crates/tauri/scripts/ipc.js#L146-L150)，`parse_invoke_request` 直接 `serde_json::from_str::<Message>` [protocol.rs:434-500](../../../tauri/crates/tauri/src/ipc/protocol.rs#L434-L500)。
- **isolation**：主框架把 message `postMessage` 给 iframe（`isolation.ready` 之前先进队列）[ipc.js:159-164](../../../tauri/crates/tauri/scripts/ipc.js#L159-L164)；iframe 侧 `isolation.js` 校验 `event.origin === origin` 与 payload 形状 [isolation.js:109](../../../tauri/crates/tauri-utils/src/pattern/isolation.js#L109)，调用用户 hook `window.__TAURI_ISOLATION_HOOK__` [isolation.js:115-117](../../../tauri/crates/tauri-utils/src/pattern/isolation.js#L115-L117)，再用 `crypto.subtle.encrypt`（AES-GCM，12 字节随机 IV）加密 payload 并回传 [isolation.js:45-68](../../../tauri/crates/tauri-utils/src/pattern/isolation.js#L45-L68)；主框架收到后 `postMessage` 进 `ipc://`，Rust 侧在 `parse_invoke_request` 里命中 `Pattern::Isolation` 分支，先 `RawIsolationPayload::try_from(&body)` 再 `crypto_keys.decrypt(raw)` 才拿到真正 JSON [protocol.rs:460-478](../../../tauri/crates/tauri/src/ipc/protocol.rs#L460-L478)。

所以 isolation 相对 brownfield 多出来的不是「另一条网络路径」，而是**一条进程内的 JS 中继 + 一层 AES-GCM**：Rust 侧只多一个解密分支，URI 还是同一个 `ipc://`。

### 步骤 12：dev 与 release 的差异汇总

| 场景 | HTML/JS 来源 | 是否嵌入 | CSP 是否生效 |
| --- | --- | --- | --- |
| release | `EmbeddedAssets` 表（brotli 解压） | 是 | 是，响应头 |
| dev + `devUrl`（含 CLI 内置 dev server） | 主框架直接加载 `http://…`，`tauri://` 表为空 [context.rs:178-180](../../../tauri/crates/tauri-codegen/src/context.rs#L178-L180) | 否 | 否（Tauri 不参与这次响应） |
| dev + `devUrl` + `AssetResolver::get` | 直接 `std::fs::read(frontendDist/…)` [app.rs:366-397](../../../tauri/crates/tauri/src/app.rs#L366-L397) | 否 | 否（`csp_header: None`） |
| dev + mobile | `reqwest` 反向代理到 devUrl [tauri.rs:195-272](../../../tauri/crates/tauri/src/protocol/tauri.rs#L195-L272) | 否 | 代理响应的头原样透传 |

`AppManager::csp()` 在 dev 下优先 `devCsp` 再回落 `csp` [mod.rs:388-400](../../../tauri/crates/tauri/src/manager/mod.rs#L388-L400)，但如上表，dev 下这段逻辑只有在前端确实从 `tauri://` 取 HTML 时才会被调用。

## 5. handoff

- **H6-a → 04（webview 初始 URL）**：主框架初始 URL 由 `get_app_url` 决定——dev 用 `devUrl`、release 用 `FrontendDist::Url`，都没有才回落到 `tauri_protocol_url` [mod.rs:372-386](../../../tauri/crates/tauri/src/manager/mod.rs#L372-L386)、[mod.rs:358-365](../../../tauri/crates/tauri/src/manager/mod.rs#L358-L365)。`tauri_protocol_url` 在 Android 且配了 `app.androidTauriProtocolHostname` 时直接返回那个 `https://<hostname>/`，`prepare_webview` 还会用 `with_custom_app_origin` 把 `tauri://localhost/*` 改写成该 origin [mod.rs:43-53](../../../tauri/crates/tauri/src/protocol/mod.rs#L43-L53)、[webview.rs:509-521](../../../tauri/crates/tauri/src/manager/webview.rs#L509-L521)。04 需要接的是：**初始 URL 的 origin 决定 `window_origin`，而 `window_origin` 决定所有响应头的 `Access-Control-Allow-Origin`，也决定 isolation CSP 里的 `frame-src`**。
- **H6-b → 11（convertFileSrc）**：两个实现并存。Rust 侧 `Webview::convert_file_src` 用 `protocol::origin(protocol, use_https_scheme)` + `ENCODE_URI_COMPONENT` [mod.rs:2090-2104](../../../tauri/crates/tauri/src/webview/mod.rs#L2090-L2104)、[mod.rs:18-27](../../../tauri/crates/tauri/src/protocol/mod.rs#L18-L27)；JS 侧 `__TAURI_INTERNALS__.convertFileSrc` 用 `encodeURIComponent` 加 `osName` 判断，`windows`/`android` 走 `${protocolScheme}://${protocol}.localhost/` [core.js:15-20](../../../tauri/crates/tauri/scripts/core.js#L15-L20)。11 需要交代清楚：生成的 URL 只是 `asset://localhost/<percent-encoded 绝对路径>`，**它能否被读到完全取决于 `Scope`**，而 `Scope` 默认是空的（`FsScope::default()`）。另外 `asset.rs` 里已经在 `SafePathBuf` 之前做了 `percent_decode`，所以 `%2F` 编码的路径可以被还原成绝对路径——这正是它必须配 scope 的原因。

## 6. 读源码时的坑

**坑 1 · `set_csp` 的文档注释是 2024 年就过期的。**
注释写着「Sets the CSP value to the asset HTML if needed (on Linux). Returns the CSP string for access on the response header (on Windows and macOS).」[mod.rs:52-53](../../../tauri/crates/tauri/src/manager/mod.rs#L52-L53)，但 commit `bc5b5e671`（"chore(linux): remove CSP tag on custom protocol response"）已经把 Linux 上的 `<meta>` 注入路径整个删掉了：`CSP_TOKEN` 常量没了、`tauri.rs` 里的 `replacen` 也没了。现在的实际行为是**所有平台都只发响应头**，而 Linux 曾经依赖 `<meta>` 是因为 webkit2gtk 早期版本对自定义 scheme 的响应头支持不全。读注释会得出完全相反的结论。

**坑 2 · `protocol/isolation.rs` 的路径解析多剥了一个字符。**
`request_to_path` 先 `.trim_start_matches('/')` 再在非空分支 `.chars().skip(1)` [isolation.rs:94-112](../../../tauri/crates/tauri/src/protocol/isolation.rs#L94-L112)。以 `/index.html` 为例：trim 后是 `index.html`，再 `skip(1)` 变成 `ndex.html` → 404。只有路径为 `/`（trim 后为空）时才会走到 `"index.html"`。正常路径下这个 bug 不暴露，只因 iframe 的 `src` 是 `format_real_schema(schema, …)` 生成的、带尾斜杠的 origin [pattern.rs:85-87](../../../tauri/crates/tauri/src/pattern.rs#L85-L87)，请求路径恒为 `/`（trim 后为空 → 走 `"index.html"`）。而 `inline_isolation` **只**内联 `script[src]`，`<link rel="stylesheet">`、`<img>`、`<link rel="modulepreload">` 一概不碰 [html2.rs:139-161](../../../tauri/crates/tauri-utils/src/html2.rs#L139-L161)；`request_to_path` 又只认 `"index.html"`、其余一律 404 [isolation.rs:75-79](../../../tauri/crates/tauri/src/protocol/isolation.rs#L75-L79)。所以 isolation 目录里只要出现一个外部 CSS 或图片，就会 404——现在能跑通是因为示例工程把 JS 全内联、样式靠 codegen 塞进 `IFRAME_STYLE` 的那个 `<style>`。（此条为纯代码推理，本机未编译运行；该函数自 `0d63732b9` 起就没改过。）

**坑 3 · 缺失的 JS 会以 `text/javascript` 返回 HTML 正文。**
`get_asset` 的第四级回退把任何查不到的路径都换成 `index.html` [mod.rs:436-442](../../../tauri/crates/tauri/src/manager/mod.rs#L436-L442)，但 MIME 是用**请求路径**算的：`MimeType::parse(&final_data, &path)`，不是 `asset_path` [mod.rs:473](../../../tauri/crates/tauri/src/manager/mod.rs#L473)。于是 `GET tauri://localhost/typo.js` 返回 200 + `Content-Type: text/javascript` + index.html 的内容，浏览器的报错会是一句莫名其妙的 JS 语法错误，而不是 404。

**坑 4 · 内联脚本的哈希和「你看到的 HTML」不是同一份字节。**
哈希是在 codegen 期对 `document.select("script:not(:empty)")` 的 `element.text()` 算的，而且先过了 `normalize_script_for_csp`（CRLF/CR → LF）[context.rs:47-66](../../../tauri/crates/tauri-codegen/src/context.rs#L47-L66)、[html2.rs:163-194](../../../tauri/crates/tauri-utils/src/html2.rs#L163-L194)。这个函数头上挂着 `// TODO: Verify this, this is not found in the HTML spec` 并链到 PR #14265 的讨论。也就是说：如果你的仓库是 CRLF 检出，而浏览器实际按 CRLF 计算脚本哈希，这条哈希就可能对不上，而 Tauri 这边认为它是对的。

回答任务里那个问题：**改一次 HTML 里的内联脚本，CSP 会怎样失效？** 哈希是 build 期算进 `phf` 表的常量，运行时只做 nonce 令牌替换，**不会重算哈希**。所以：

- 改源文件后重新 `cargo build`（`include_bytes!(#input)` 那行 `const _` 就是给 cargo 用的依赖声明）→ codegen 重跑 → 新哈希正确，不失效；
- 改**运行期**流出的 HTML（dev server 改文件、`on_web_resource_request` 改 body、JS 里 `document.write` 注入内联脚本）→ 旧 sha256 留在响应头里，新脚本没有 nonce、也没有匹配哈希 → 浏览器直接 `Refused to execute inline script`。而 `'unsafe-inline'` 一旦加上，哈希/nonce 全部作废——这就是 `dangerousDisableAssetCspModification` 为什么叫 "dangerous"。

**坑 5 · Linux 上自定义 scheme 是「每个 WebContext 只能注册一次」。**
`tauri-runtime-wry` 在注册循环里对 Linux/BSD 做了特殊处理：`if web_context.registered_custom_protocols.contains(&scheme) { continue; }` [lib.rs:4934-4952](../../../tauri/crates/tauri-runtime-wry/src/lib.rs#L4934-L4952)。而 `prepare_pending_webview` 是**每个 webview** 都 captured 一份自己的 `window_origin` 去建 handler 的 [webview.rs:250-283](../../../tauri/crates/tauri/src/manager/webview.rs#L250-L283)。结论：第二个及之后的 webview 复用的是第一个 webview 注册的 handler，`Access-Control-Allow-Origin` 会一直是第一个窗口的 origin。macOS/Windows 没有这个限制（协议挂在 webview 上），所以这是个只在 Linux 上出现的差异，而且没有任何日志。

**坑 6 · 两个 `ScopeManager` / 两个 `isolation.js` / 两个 `html.rs`。**
- `scope::fs::Scope`（asset 协议用，glob 模式匹配）与 `ipc::authority::ScopeManager`（ACL 的 command/global scope，`BTreeMap`）完全是两套东西 [fs.rs:53](../../../tauri/crates/tauri/src/scope/fs.rs#L53)、[authority.rs:684](../../../tauri/crates/tauri/src/ipc/authority.rs#L684)。任务里写「scope/fs.rs 与 ScopeManager 如何限制 asset://」——严格说 `ScopeManager` 不参与限制 `asset://`。
- `crates/tauri/scripts/isolation.js`（17 行，往主框架注入隐藏 iframe）与 `crates/tauri-utils/src/pattern/isolation.js`（154 行，iframe 内部的 hook + AES 加密）同名不同物 [isolation.js:5-17](../../../tauri/crates/tauri/scripts/isolation.js#L5-L17)、[isolation.js:1-10](../../../tauri/crates/tauri-utils/src/pattern/isolation.js#L1-L10)。而 `ipc.js` 的注释还指着已经不存在的 `isolation_secure.js` [ipc.js:181-186](../../../tauri/crates/tauri/scripts/ipc.js#L181-L186)。
- `tauri-utils/src/html.rs`（kuchikiki/`NodeRef`）与 `html2.rs`（dom_query/`Document`）是同一批函数的两个实现，feature 分别是 `html-manipulation` 和 `html-manipulation-2`。codegen 与 build 都只用 `build-2` → `html-manipulation-2`，所以 `html.rs` 在整个 workspace 里**没有任何调用方**（我 grep 过 `tauri_utils::html::`，零命中）；它只在 `tauri-utils/build` feature 下才会被编译，而那是个连 `default` 都没列的 feature [Cargo.toml:66-92](../../../tauri/crates/tauri-utils/Cargo.toml#L66-L92)。读 `html.rs` 会以为那是现行实现。

**坑 7 · isolation 的 `__TAURI_ISOLATION_READY__` 握手不校验 origin。**
iframe 侧对 payload 有 `event.origin !== origin` 的检查 [isolation.js:109](../../../tauri/crates/tauri-utils/src/pattern/isolation.js#L109)，但主框架侧收到 `event.data === '__TAURI_ISOLATION_READY__'` 就直接置 `isolation.ready = true` 并 flush 队列 [ipc.js:188-203](../../../tauri/crates/tauri/scripts/ipc.js#L188-L203)。我 grep 过 `ipc.js` 全文，没有一处 `event.origin`。真正兜底的是 Rust：payload 是 AES-GCM 密文，伪造者没有 key 就加不出能被解开的信封。所以这是「靠密码学兜底、不靠 origin 检查」的设计，读 JS 时会觉得漏了一步。

**坑 8 · Linux 上 `<audio>` / `<video>` 读 `asset://` 会绕过 scope。**
这条写在配置文档里而不是代码里：`AssetProtocolConfig::scope` 的 doc comment 明说 Linux 上 `<audio>`/`<video>` 是通过 GStreamer 插件直接读文件的，「when the asset protocol is enabled, any file the user can read can be played」[config.rs:3121-3125](../../../tauri/crates/tauri-utils/src/config.rs#L3121-L3125)。也就是说 `asset.rs` 里那套 `SafePathBuf` + `scope.is_allowed` 只约束 WebKit 发起的资源请求，不约束 GStreamer 自己的文件读取。Linux 是主线平台，这条必须写进安全评审。

**坑 9 · `AssetKey` 的规范化是隐式的，而且在 Windows 上走了一条完全不同的分支。**
`AssetKey::from("index.html")` 会先补上 `Component::RootDir` 变成 `/index.html`，所以 `assets.get(&"index.html".into())` 能命中 phf 表里以 `/index.html` 为键的项 [assets.rs:44-82](../../../tauri/crates/tauri-utils/src/assets.rs#L44-L82)。Unix 分支直接 `path.to_string_lossy()`；Windows 分支手工遍历 components、把 `RootDir` 写成 `/`、`Normal` 后面补 `/` 再去掉尾斜杠。两个分支对 `CurDir`/`ParentDir` 的保留方式不一致（Windows 会留下 `../`），所以 `AssetKey` 同时被用作「查表键」和「路径」时，跨平台行为不可互推。

**坑 10 · brotli 是否启用，取决于两个 crate 的 feature 是否一起开。**
`tauri-utils::EmbeddedAssets::get` 有两份实现：`#[cfg(feature = "compression")]` 时 `BrotliDecompress`，否则直接返回原始字节 [assets.rs:171-186](../../../tauri/crates/tauri-utils/src/assets.rs#L171-L186)。而写文件时是否压缩由 **tauri-codegen** 的 `compression` feature 决定 [embedded_assets.rs:363-384](../../../tauri/crates/tauri-codegen/src/embedded_assets.rs#L363-L384)。正常情况下 `tauri` 的 `compression = ["tauri-macros/compression", "tauri-utils/compression"]` 会把两边一起打开；但如果有人手工只开 `tauri-codegen/compression`，产出的二进制里是 brotli 流、读取端却当成裸字节返回，表现为「所有前端资源都是乱码」，而编译期不会有任何警告。
