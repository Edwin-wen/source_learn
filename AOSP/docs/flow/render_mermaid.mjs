#!/usr/bin/env node
/**
 * mermaid → PNG 渲染脚本（用于 GitHub 手机端无法渲染 mermaid 的情况）
 *
 * 原理：用 puppeteer 驱动本地 Chrome，在页面里加载 mermaid.js，
 *       把图渲染成 SVG 后截图成 PNG。
 *
 * 用法（在脚本所在目录）：
 *     node render_mermaid.mjs <markdown文件> [更多文件...]
 *     node render_mermaid.mjs --all
 *
 * 输出：
 *     docs/flow/images/<文档名>-fig<N>.png
 */

import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import puppeteer from 'puppeteer-core';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DOCS_DIR = __dirname;
const IMG_DIR = path.join(DOCS_DIR, 'images');

const CHROME_CANDIDATES = [
  '/usr/bin/google-chrome',
  '/usr/bin/google-chrome-stable',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
  '/snap/bin/chromium',
];

function findChrome() {
  for (const p of CHROME_CANDIDATES) {
    if (fs.existsSync(p)) return p;
  }
  throw new Error(
    '找不到 Chrome。请安装 google-chrome 或用 CHROME_PATH 环境变量指定。'
  );
}

const MERMAID_JS = path.join(__dirname, 'node_modules/mermaid/dist/mermaid.min.js');

async function main() {
  let args = process.argv.slice(2);

  if (args[0] === '--all') {
    args = fs
      .readdirSync(DOCS_DIR)
      .filter((f) => f.endsWith('.md') && !f.startsWith('_'))
      .sort();
  }
  if (!args.length) {
    console.error('用法: node render_mermaid.mjs <md文件...> | --all');
    process.exit(1);
  }

  if (!fs.existsSync(MERMAID_JS)) {
    console.error('缺少 mermaid。请先执行: npm install');
    process.exit(2);
  }

  fs.mkdirSync(IMG_DIR, { recursive: true });

  const chromePath = process.env.CHROME_PATH || findChrome();
  console.log(`Chrome: ${chromePath}`);

  const browser = await puppeteer.launch({
    executablePath: chromePath,
    headless: 'new',
    args: [
      '--no-sandbox',
      '--disable-setuid-sandbox',
      '--disable-dev-shm-usage',
      '--font-render-hinting=none',
    ],
  });

  const mermaidSrc = fs.readFileSync(MERMAID_JS, 'utf8');
  let total = 0;
  let ok = 0;
  const failed = [];

  for (const file of args) {
    const mdPath = path.join(DOCS_DIR, file);
    if (!fs.existsSync(mdPath)) {
      console.warn(`跳过（不存在）: ${file}`);
      continue;
    }

    const src = fs.readFileSync(mdPath, 'utf8');
    const blocks = [...src.matchAll(/```mermaid\n([\s\S]*?)```/g)].map((m) => m[1]);
    if (!blocks.length) continue;

    const baseName = path.basename(file, '.md');
    console.log(`\n${file}: ${blocks.length} 张图`);

    for (let i = 0; i < blocks.length; i++) {
      total++;
      const code = blocks[i];
      const outName = `${baseName}-fig${i + 1}.png`;
      const outPath = path.join(IMG_DIR, outName);

      const page = await browser.newPage();
      try {
        // viewport 给足宽度，避免 SVG 被强制缩到窗口内
        await page.setViewport({ width: 2400, height: 1600, deviceScaleFactor: 1 });
        await page.setContent(
          `<!DOCTYPE html><html><head><meta charset="utf-8">
           <style>
             body { margin: 0; padding: 16px; background: #ffffff; }
             #out svg { max-width: none !important; height: auto !important; }
           </style></head>
           <body><div id="out"></div></body></html>`,
          { waitUntil: 'domcontentloaded' }
        );

        await page.addScriptTag({ content: mermaidSrc });

        const result = await page.evaluate(async (code) => {
          // eslint-disable-next-line no-undef
          mermaid.initialize({
            startOnLoad: false,
            theme: 'default',
            securityLevel: 'loose',
            // 关键：所有图都用固定字号，不随容器缩放
            flowchart: { htmlLabels: true, useMaxWidth: false, nodeSpacing: 40, rankSpacing: 50 },
            sequence: { useMaxWidth: false, actorMargin: 50, messageMargin: 40 },
            state: { useMaxWidth: false },
            gantt: { useMaxWidth: false },
            fontSize: 16,
            fontFamily:
              '"Noto Sans CJK SC","Noto Sans CJK JP","Source Han Sans","WenQuanYi Zen Hei",sans-serif',
          });
          const { svg } = await mermaid.render('g' + Date.now(), code);
          document.getElementById('out').innerHTML = svg;
          const el = document.querySelector('#out svg');
          const bbox = el.getBoundingClientRect();
          return { w: Math.ceil(bbox.width), h: Math.ceil(bbox.height) };
        }, code);

        const box = await page.$('#out svg');
        await box.screenshot({
          path: outPath,
          omitBackground: false,
        });

        const sz = fs.statSync(outPath).size;
        console.log(`  ✓ ${outName}  ${result.w}x${result.h}  ${(sz / 1024).toFixed(1)} KB`);
        ok++;
      } catch (e) {
        const msg = String(e.message || e).split('\n')[0].slice(0, 120);
        console.log(`  ✗ ${outName}  渲染失败: ${msg}`);
        failed.push({ file, fig: i + 1, error: msg });
      } finally {
        await page.close();
      }
    }
  }

  await browser.close();

  console.log(`\n${'='.repeat(60)}`);
  console.log(`合计 ${total} 张图，成功 ${ok}，失败 ${total - ok}`);
  if (failed.length) {
    for (const f of failed) console.log(`  ✗ ${f.file} #${f.fig}: ${f.error}`);
  }
  process.exit(failed.length ? 1 : 0);
}

main().catch((e) => {
  console.error('脚本异常:', e);
  process.exit(2);
});
