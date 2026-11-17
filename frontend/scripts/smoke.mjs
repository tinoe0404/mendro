#!/usr/bin/env node
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const FRONTEND_ROOT = path.resolve(__dirname, '..');

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.ttf': 'font/ttf',
};

const VIEW_ROUTES = {
  local: [
    '/',
    '/incidents',
    '/incident',
    '/alerts',
    '/settings',
    '/demo',
    '/login',
    '/404.html',
  ],
  remote: [
    '/',
    '/machine',
    '/counts',
    '/admin',
    '/admin/customer',
    '/admin/counts',
    '/login',
    '/404.html',
  ],
};

/**
 * Validate rendered HTML for:
 * 1. Exactly one <h1>
 * 2. Non-empty <title>
 * 3. lang="en" on <html>
 * 4. No disallowed external URLs (only mailto: and tel: permitted)
 * 5. Extract referenced static assets (JS, CSS, fonts, images)
 */
export function validateHtml(html, routeUrl = '/') {
  const errors = [];

  // 1. Exactly one h1
  const h1Matches = html.match(/<h1\b[^>]*>/gi) || [];
  if (h1Matches.length !== 1) {
    errors.push(`Expected exactly 1 <h1>, found ${h1Matches.length} on route "${routeUrl}"`);
  }

  // 2. <title> tag present and non-empty
  const titleMatch = html.match(/<title\b[^>]*>([\s\S]*?)<\/title>/i);
  if (!titleMatch || !titleMatch[1].trim()) {
    errors.push(`Missing or empty <title> tag on route "${routeUrl}"`);
  }

  // 3. lang="en" on <html>
  const hasLangEn = /<html\b[^>]*\blang=["']en["'][^>]*>/i.test(html);
  if (!hasLangEn) {
    errors.push(`Missing lang="en" on <html> on route "${routeUrl}"`);
  }

  // 4. No disallowed external URLs in any href or src
  const hrefMatches = Array.from(html.matchAll(/\bhref=["']([^"']*)["']/gi)).map((m) => m[1]);
  const srcMatches = Array.from(html.matchAll(/\bsrc=["']([^"']*)["']/gi)).map((m) => m[1]);
  const allUrls = [...hrefMatches, ...srcMatches];

  const disallowed = [];
  for (const url of allUrls) {
    const trimmed = url.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    if (trimmed.startsWith('mailto:') || trimmed.startsWith('tel:') || trimmed.startsWith('data:')) {
      continue;
    }
    // Check if external scheme (http:, https:, //, etc.)
    if (/^(?:[a-z]+:)?\/\//i.test(trimmed) || /^[a-z]+:/i.test(trimmed)) {
      disallowed.push(trimmed);
    }
  }

  if (disallowed.length > 0) {
    errors.push(
      `Disallowed external URLs found on route "${routeUrl}": ${Array.from(new Set(disallowed)).join(', ')}`
    );
  }

  // 5. Referenced asset paths
  const localAssets = allUrls
    .map((u) => u.trim().split('?')[0].split('#')[0])
    .filter(
      (u) =>
        u.startsWith('/') &&
        (u.includes('/_next/') ||
          u.endsWith('.js') ||
          u.endsWith('.css') ||
          u.endsWith('.svg') ||
          u.endsWith('.png') ||
          u.endsWith('.woff2') ||
          u.endsWith('.woff'))
    );

  return {
    valid: errors.length === 0,
    errors,
    title: titleMatch ? titleMatch[1].trim() : null,
    referencedAssets: Array.from(new Set(localAssets)),
  };
}

/**
 * Check that no file in outDir exceeds the max size limit (default 1MB).
 */
export function checkFileSizeLimit(outDir, maxBytes = 1024 * 1024) {
  const oversized = [];

  function walk(dir) {
    if (!fs.existsSync(dir)) return;
    const entries = fs.readdirSync(dir, { withFileTypes: true });
    for (const entry of entries) {
      const fullPath = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        walk(fullPath);
      } else if (entry.isFile()) {
        const stats = fs.statSync(fullPath);
        if (stats.size > maxBytes) {
          oversized.push({
            path: path.relative(outDir, fullPath),
            size: stats.size,
          });
        }
      }
    }
  }

  walk(outDir);
  return oversized;
}

/**
 * Creates a static HTTP server on port 0 serving files from outDir.
 */
export function createStaticServer(outDir) {
  const server = http.createServer((req, res) => {
    try {
      const rawPath = (req.url || '/').split('?')[0];
      const decodedPath = decodeURIComponent(rawPath);
      let targetPath = path.join(outDir, decodedPath);

      // Directory resolution
      if (fs.existsSync(targetPath) && fs.statSync(targetPath).isDirectory()) {
        targetPath = path.join(targetPath, 'index.html');
      }

      // Route resolution without extension (.html)
      if (!fs.existsSync(targetPath)) {
        if (fs.existsSync(targetPath + '.html')) {
          targetPath = targetPath + '.html';
        } else if (fs.existsSync(path.join(targetPath, 'index.html'))) {
          targetPath = path.join(targetPath, 'index.html');
        }
      }

      if (fs.existsSync(targetPath) && fs.statSync(targetPath).isFile()) {
        const ext = path.extname(targetPath).toLowerCase();
        const contentType = MIME_TYPES[ext] || 'application/octet-stream';
        const content = fs.readFileSync(targetPath);
        res.writeHead(200, { 'Content-Type': contentType });
        res.end(content);
      } else {
        // Fallback to 404.html
        const notFoundPath = path.join(outDir, '404.html');
        if (fs.existsSync(notFoundPath)) {
          const content = fs.readFileSync(notFoundPath);
          res.writeHead(404, { 'Content-Type': 'text/html; charset=utf-8' });
          res.end(content);
        } else {
          res.writeHead(404, { 'Content-Type': 'text/plain' });
          res.end('Not found');
        }
      }
    } catch (err) {
      res.writeHead(500, { 'Content-Type': 'text/plain' });
      res.end(`Internal Server Error: ${err.message}`);
    }
  });

  return new Promise((resolve, reject) => {
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      const port = typeof addr === 'object' && addr ? addr.port : 0;
      resolve({
        server,
        port,
        close: () => new Promise((res) => server.close(res)),
      });
    });
    server.on('error', reject);
  });
}

/**
 * Fetch a URL via node:http.
 */
function fetchUrl(url) {
  return new Promise((resolve, reject) => {
    http.get(url, (res) => {
      let data = '';
      res.on('data', (chunk) => {
        data += chunk;
      });
      res.on('end', () => {
        resolve({
          statusCode: res.statusCode || 0,
          headers: res.headers,
          body: data,
        });
      });
      res.on('error', reject);
    }).on('error', reject);
  });
}

/**
 * Run smoke test for a single view build (local or remote).
 */
export async function smokeTestView(view, outDir) {
  console.log(`\n[smoke:${view}] Verifying export in ${outDir}...`);

  if (!fs.existsSync(outDir)) {
    throw new Error(`Directory ${outDir} does not exist. Run "make frontend-build" first.`);
  }

  // 1. Check file size limits
  const oversized = checkFileSizeLimit(outDir, 1024 * 1024);
  if (oversized.length > 0) {
    const list = oversized.map((o) => `${o.path} (${(o.size / 1024).toFixed(1)} KB)`).join(', ');
    throw new Error(`File(s) exceeding 1MB limit in ${view}: ${list}`);
  }
  console.log(`[smoke:${view}] File size limit check passed (all files <= 1MB).`);

  // 2. Start server
  const serverInstance = await createStaticServer(outDir);
  const baseUrl = `http://127.0.0.1:${serverInstance.port}`;

  const routes = VIEW_ROUTES[view] || [];
  const referencedAssetsSet = new Set();
  const allErrors = [];

  try {
    for (const route of routes) {
      const routeUrl = `${baseUrl}${route}`;
      const res = await fetchUrl(routeUrl);

      const expectedStatus = 200;
      if (res.statusCode !== expectedStatus) {
        allErrors.push(`Route "${route}" returned HTTP ${res.statusCode}, expected ${expectedStatus}`);
        continue;
      }

      const validation = validateHtml(res.body, route);
      if (!validation.valid) {
        allErrors.push(...validation.errors);
      }

      for (const asset of validation.referencedAssets) {
        referencedAssetsSet.add(asset);
      }

      console.log(`  ✓ [200] ${route} ("${validation.title}")`);
    }

    // 3. Verify all referenced assets exist on disk
    console.log(`[smoke:${view}] Checking ${referencedAssetsSet.size} referenced static assets...`);
    for (const assetPath of referencedAssetsSet) {
      const filePath = path.join(outDir, assetPath);
      if (!fs.existsSync(filePath)) {
        allErrors.push(`Referenced asset does not exist on disk: ${assetPath}`);
      }
    }
  } finally {
    await serverInstance.close();
  }

  if (allErrors.length > 0) {
    console.error(`\n[smoke:${view}] FAILED with ${allErrors.length} errors:`);
    for (const err of allErrors) {
      console.error(`  - ${err}`);
    }
    throw new Error(`Smoke test failed for view "${view}"`);
  }

  console.log(`[smoke:${view}] All checks passed successfully!`);
}

/**
 * Main execution if called directly.
 */
async function main() {
  const localOut = path.resolve(FRONTEND_ROOT, 'out', 'local');
  const remoteOut = path.resolve(FRONTEND_ROOT, 'out', 'remote');

  try {
    await smokeTestView('local', localOut);
    await smokeTestView('remote', remoteOut);
    console.log('\n✅ All frontend smoke tests passed!\n');
  } catch (err) {
    console.error(`\n❌ Smoke test error: ${err.message}\n`);
    process.exit(1);
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === __filename) {
  main();
}
