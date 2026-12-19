import {copyFileSync, mkdirSync, rmSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const raw = (process.env.CAW_API_BASE || '').trim();
let api;
try { api = new URL(raw); } catch { throw new Error('Set CAW_API_BASE to the deployed AdviceUrl.'); }
if (api.protocol !== 'https:' || !api.pathname.endsWith('/advice') || api.search || api.hash || api.username || api.password) {
  throw new Error('CAW_API_BASE must be an HTTPS URL ending in /advice.');
}
const output = join(root, 'amplify-dist');
rmSync(output, {recursive: true, force: true});
mkdirSync(output, {recursive: true});
for (const asset of ['index.html', 'sky-background.mp4', 'sky-poster.jpg', 'logo-mark.png', 'favicon.ico', 'apple-touch-icon.png', 'icon-192.png', 'icon-512.png']) {
  copyFileSync(join(root, 'web', asset), join(output, asset));
}
writeFileSync(join(output, 'config.js'), `window.CAW_CONFIG = Object.freeze(${JSON.stringify({apiBase: api.href})});\n`);
console.log('Amplify frontend built in amplify-dist');
