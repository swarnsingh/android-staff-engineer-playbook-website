// Serves a built site the way GitHub Pages does, under its real base path, on a free local port.
import fs from 'fs';
import http from 'http';
import path from 'path';

const types = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2' };
const isDir = f => fs.existsSync(f) && fs.statSync(f).isDirectory();

// `change(html, pathname)` may return different HTML for a page; checks use it to prove that they can fail.
export async function serve(distDir, change = null) {
  const dist = path.resolve(distDir);
  const files = fs.readdirSync(dist, { recursive: true }).filter(f => f.endsWith('index.html')).sort();
  const base = /data-base="([^"]*)"/.exec(fs.readFileSync(path.join(dist, 'kotlin/index.html'), 'utf8'))[1];
  const routes = files.map(f => base + f.replace(/index\.html$/, '').split(path.sep).join('/'));
  const fileFor = pathname => {
    if (!pathname.startsWith(base)) return null;
    let file = path.resolve(dist, decodeURIComponent(pathname.slice(base.length)));
    if (file !== dist && !file.startsWith(dist + path.sep)) return null;
    if (isDir(file)) file = path.join(file, 'index.html');
    return fs.existsSync(file) ? file : null;
  };
  const server = http.createServer((request, response) => {
    const { pathname } = new URL(request.url, 'http://site'), file = fileFor(pathname);
    if (!file) { response.writeHead(404); response.end(); return; }
    response.writeHead(200, { 'content-type': types[path.extname(file)] || 'application/octet-stream' });
    if (change && file.endsWith('.html')) response.end(change(fs.readFileSync(file, 'utf8'), pathname));
    else fs.createReadStream(file).pipe(response);
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  return { dist, files, base, routes, fileFor, origin: `http://127.0.0.1:${server.address().port}`, close: () => server.close() };
}
