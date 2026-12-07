#!/usr/bin/env node
/**
 * mermaid 语法校验脚本 (docs/flow/verify_mermaid.mjs)
 *
 * 用途：用真实的 mermaid 解析器校验所有文档里的 ```mermaid 代码块语法，
 *       避免出现「看着像图但渲染不出来」的情况。
 * 不调用任何 LLM，零 token 成本。
 *
 * ---------------------------------------------------------------------------
 * 为什么需要这个脚本：
 *   mermaid 的语法陷阱靠肉眼看代码块配对是发现不了的。已知的真实案例：
 *
 *   1) stateDiagram 的迁移标签里不能有半角冒号
 *        X --> Y: 标签:2105        ← 解析中断，冒号是标签分隔符
 *        X --> Y: 标签：2105       ← 正确（全角冒号）
 *
 *   2) participant 别名里的特殊字符、Note 里的未转义括号等
 *
 * ---------------------------------------------------------------------------
 * 安装依赖（只需一次）：
 *     cd docs/flow && npm install
 *
 * 用法：
 *     node docs/flow/verify_mermaid.mjs                # 检查全部文档
 *     node docs/flow/verify_mermaid.mjs 05 10          # 只检查文件名含 05/10 的
 *     node docs/flow/verify_mermaid.mjs --json         # 输出 JSON（给 CI 用）
 *
 * 退出码：0 = 全部通过；1 = 有失败；2 = 环境问题（依赖缺失等）
 * ---------------------------------------------------------------------------
 */

import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DOCS_DIR = __dirname;

// ---------------------------------------------------------------------------
// 参数解析
// ---------------------------------------------------------------------------
const argv = process.argv.slice(2);
const jsonMode = argv.includes('--json');
const filters = argv.filter((a) => !a.startsWith('--'));

// ---------------------------------------------------------------------------
// DOM 环境准备
//
// mermaid 的 parse() 需要 DOM。在 Node 里必须用 jsdom 提供，
// 否则会报 "DOMPurify.addHook is not a function" 这类误导性错误
// （那是环境问题，不是语法问题 —— 曾在排查中造成误判）。
// ---------------------------------------------------------------------------
async function setupDom() {
  let JSDOM;
  try {
    ({ JSDOM } = await import('jsdom'));
  } catch {
    console.error(
      [
        '缺少依赖 jsdom。请在 docs/flow 目录下执行：',
        '',
        '    npm install',
        '',
        '（或手动：npm install mermaid@10 jsdom）',
      ].join('\n')
    );
    process.exit(2);
  }

  const dom = new JSDOM('<!DOCTYPE html><body></body>', { pretendToBeVisual: true });
  globalThis.window = dom.window;
  globalThis.document = dom.window.document;
  // navigator 在 Node 18+ 是只读 getter，必须用 defineProperty
  Object.defineProperty(globalThis, 'navigator', {
    value: dom.window.navigator,
    configurable: true,
  });
  globalThis.SVGElement = dom.window.SVGElement;
  globalThis.Element = dom.window.Element;
  globalThis.HTMLElement = dom.window.HTMLElement;
}

// ---------------------------------------------------------------------------
// 主流程
// ---------------------------------------------------------------------------
async function main() {
  await setupDom();

  let mermaid;
  try {
    ({ default: mermaid } = await import('mermaid'));
  } catch {
    console.error('缺少依赖 mermaid。请在 docs/flow 目录下执行：npm install');
    process.exit(2);
  }
  mermaid.initialize({ startOnLoad: false });

  // 收集文档
  let files = fs
    .readdirSync(DOCS_DIR)
    .filter((f) => f.endsWith('.md') && !f.startsWith('_'))
    .sort();

  if (filters.length) {
    files = files.filter((f) => filters.some((k) => f.includes(k)));
  }

  const results = [];
  let total = 0;
  let passed = 0;
  const failures = [];

  for (const file of files) {
    const src = fs.readFileSync(path.join(DOCS_DIR, file), 'utf8');
    const blocks = [...src.matchAll(/```mermaid\n([\s\S]*?)```/g)].map((m) => m[1]);
    if (!blocks.length) continue;

    let fileOk = 0;
    let fileBad = 0;

    for (let i = 0; i < blocks.length; i++) {
      total++;
      try {
        await mermaid.parse(blocks[i]);
        passed++;
        fileOk++;
      } catch (e) {
        fileBad++;
        // 从 mermaid 的错误里提取有用信息
        const msg = String(e.message || e);
        const firstLine = blocks[i].trim().split('\n')[0];
        // mermaid 的错误常带 "Parse error on line N"，提取出来
        const lineMatch = msg.match(/line (\d+)/);
        failures.push({
          file,
          index: i + 1,
          line: lineMatch ? Number(lineMatch[1]) : null,
          message: msg.split('\n').slice(0, 3).join(' ').slice(0, 200),
          diagramType: firstLine,
        });
      }
    }

    results.push({ file, blocks: blocks.length, ok: fileOk, bad: fileBad });
  }

  // ---------------------------------------------------------------------------
  // 输出
  // ---------------------------------------------------------------------------
  if (jsonMode) {
    console.log(
      JSON.stringify(
        {
          total,
          passed,
          failed: total - passed,
          files: results,
          failures,
        },
        null,
        2
      )
    );
  } else {
    console.log('='.repeat(72));
    console.log('mermaid 语法校验报告');
    console.log('='.repeat(72));
    console.log(
      `${'文档'.padEnd(34)}${'图数'.padStart(6)}${'通过'.padStart(8)}${'失败'.padStart(8)}`
    );
    console.log('-'.repeat(72));
    for (const r of results) {
      const mark = r.bad ? ' ✗' : '';
      console.log(
        `${r.file.padEnd(34)}${String(r.blocks).padStart(6)}${String(r.ok).padStart(8)}${String(
          r.bad
        ).padStart(8)}${mark}`
      );
    }
    console.log('-'.repeat(72));
    console.log(
      `${'合计'.padEnd(34)}${String(total).padStart(6)}${String(passed).padStart(8)}${String(
        total - passed
      ).padStart(8)}`
    );

    if (failures.length) {
      console.log('\n失败明细：');
      for (const f of failures) {
        console.log(`  [${f.file}] 第 ${f.index} 张图（${f.diagramType}）`);
        if (f.line) console.log(`      错误在图的第 ${f.line} 行附近`);
        console.log(`      ${f.message}`);
      }
      console.log('\n常见原因：');
      console.log('  - stateDiagram 的迁移标签含半角冒号 → 改用全角冒号「：」');
      console.log('  - Note/participant 别名含未转义的特殊字符');
      console.log('  - 缺少 end 或 alt/opt/loop 不配对');
    }
  }

  const failed = total - passed;
  if (!jsonMode) {
    console.log(
      `\n${failed === 0 ? '✓ 全部通过' : `✗ 有 ${failed} 张图存在语法问题`}`
    );
  }
  process.exit(failed === 0 ? 0 : 1);
}

main().catch((e) => {
  console.error('脚本异常：', e);
  process.exit(2);
});
