// Packs the built site into one HTML file that opens without a server: dist/offline.html.
// Same page and same code. The only difference is that the models and lessons are inside the file.
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const site = join(import.meta.dirname, '..', 'dist', 'site');
const read = (path) => readFileSync(join(site, path), 'utf8');
const local = (url) => url.slice(url.indexOf('assets/')); // drop the hosting path

const index = JSON.parse(read('models/index.json'));
const names = index.models.flatMap(({ file, lessons }) => [file, lessons].filter(Boolean));
const files = Object.fromEntries(names.map((name) => [name, readFileSync(join(site, 'models', name)).toString('base64')]));
const models = JSON.stringify({ index, files }).replaceAll('<', '\\u003c');

let html = read('index.html');
function swap(pattern, make) {
  let count = 0;
  html = html.replace(pattern, (...found) => (count++, make(...found)));
  if (count !== 1) throw new Error(`expected one ${pattern} in index.html, found ${count}`);
}
swap(/<link rel="stylesheet"[^>]*href="([^"]+)"[^>]*>/g, (_, url) => `<style>${read(local(url))}</style>`);
swap(/<script type="module"[^>]*src="([^"]+)"[^>]*><\/script>/g, (_, url) => {
  const code = read(local(url));
  if (code.includes('<!--')) throw new Error('the script holds an HTML comment opener, which cannot be inlined safely');
  return `<script type="module">${code.replace(/<\/(script)/gi, '<\\/$1')}</script>`;
});
swap(/<\/body>/g, () => `<script type="application/json" id="embedded-models">${models}</script>\n  </body>`);
if (/(?:src|href)="(?!data:)[^"]*"/.test(html.replace(/<(script|style)[\s\S]*?<\/\1>/g, ''))) throw new Error('something still points outside the file');

const out = join(site, '..', 'offline.html');
writeFileSync(out, html);
console.log(`dist/offline.html  ${Buffer.byteLength(html).toLocaleString('en-US')} bytes`);
