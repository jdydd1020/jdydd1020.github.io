// Rebuild the offline edition using the same chapter content as the website.
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

async function main() {
  const assets = path.join(__dirname, 'assets');
  const [title, body] = JSON.parse(execFileSync(process.env.PYTHON || 'python3',
    ['-c', 'import json, textbook; print(json.dumps([textbook.TITLE, textbook.render()[0]]))'],
    { cwd: __dirname, encoding: 'utf8' }));
  const css = ['style.css', 'study.css'].map(name => fs.readFileSync(path.join(assets, name), 'utf8')).join('\n');
  const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  try {
    const page = await browser.newPage();
    const site = 'https://aluminium-engineering-library.ouyangzihang124.chatgpt.site';
    const route = '/learn/callister/';
    const html = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>'+title+
      '</title><style>'+css+'</style><main class="wrap reading"><article><h1>'+title+
      '</h1>'+body+'</article></main></html>';
    await page.route(site+'/**', request => {
      const pathname = new URL(request.request().url()).pathname;
      if (pathname === route) return request.fulfill({ contentType: 'text/html; charset=utf-8', body: html });
      return request.fulfill({ path: path.join(assets, path.basename(pathname)) });
    });
    await page.goto(site+route);
    await page.evaluate(async () => {
      document.querySelectorAll('details').forEach(item => { item.open = true; });
      await Promise.all(Array.from(document.images, image => image.decode()));
      await document.fonts.ready;
    });
    await page.pdf({ path: path.join(assets, 'callister-aluminium.pdf'), printBackground: true,
      preferCSSPageSize: true, outline: true, tagged: true, displayHeaderFooter: true, headerTemplate: '<span></span>',
      footerTemplate: '<div style="font:9px sans-serif;color:#546978;width:100%;text-align:center">铝研文库　·　铝板带材料科学六讲　　 <span class="pageNumber"></span> / <span class="totalPages"></span></div>' });
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
