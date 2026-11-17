import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const defaultRootDir = path.resolve(__dirname, '..');

/**
 * Harmless external strings that are NOT runtime network requests:
 * - XML/SVG namespaces
 * - Framework error documentation links
 */
export const ALLOWED_PATTERNS = [
  /https?:\/\/www\.w3\.org\/(?:2000\/svg|1999\/xlink)/,
  /https?:\/\/react\.dev\/errors\//,
  /https?:\/\/nextjs\.org\/docs\/messages\//,
  /https?:\/\/schema\.org/,
];

/**
 * Checks for forbidden source structures:
 * - app/api route handlers
 * - [param] dynamic route folders
 * - middleware.ts / middleware.js
 */
export function checkForbiddenSourceFiles(fileList) {
  const errors = [];
  for (const file of fileList) {
    const normalized = file.replace(/\\/g, '/');
    if (normalized.includes('app/api') || normalized.startsWith('src/app/api')) {
      errors.push(`Forbidden app/api route found: ${file}`);
    }
    if (/\/?\[[^\]]+\]\/?/.test(normalized)) {
      errors.push(`Forbidden dynamic route [param] found: ${file}`);
    }
    if (/(?:^|\/)middleware\.(?:ts|js|mjs)$/.test(normalized)) {
      errors.push(`Forbidden middleware found: ${file}`);
    }
  }
  return errors;
}

/**
 * Checks built content (.html, .js, .css) for external resource references:
 * - HTML: <script src>, <link href>, <img src>, <iframe>
 * - CSS: url(...) and @import ...
 * - JS: fetch(...) and XMLHttpRequest with absolute URLs
 */
export function checkExternalReferencesInContent(content, filename) {
  const errors = [];
  const ext = path.extname(filename).toLowerCase();

  const htmlRules = [
    {
      name: 'external script',
      regex: /<script[^>]+src=["'](https?:\/\/[^"']+)["']/gi,
    },
    {
      name: 'external stylesheet / link',
      regex: /<link[^>]+href=["'](https?:\/\/[^"']+)["']/gi,
    },
    {
      name: 'external image',
      regex: /<img[^>]+src=["'](https?:\/\/[^"']+)["']/gi,
    },
    {
      name: 'external iframe',
      regex: /<iframe[^>]+src=["'](https?:\/\/[^"']+)["']/gi,
    },
  ];

  const cssRules = [
    {
      name: 'external CSS url()',
      regex: /url\(["']?(https?:\/\/[^"')]+)["']?\)/g,
    },
    {
      name: 'external CSS @import',
      regex: /@import\s+["']?(https?:\/\/[^"';]+)["']?/gi,
    },
  ];

  const jsRules = [
    {
      name: 'external fetch()',
      regex: /fetch\(["'](https?:\/\/[^"']+)["']/gi,
    },
    {
      name: 'external XMLHttpRequest',
      regex: /\.open\(["'][A-Z]+["'],\s*["'](https?:\/\/[^"']+)["']/gi,
    },
  ];

  const applicableRules = [];
  if (ext === '.html' || ext === '.htm' || ext === '') {
    applicableRules.push(...htmlRules, ...cssRules);
  }
  if (ext === '.css') {
    applicableRules.push(...cssRules);
  }
  if (ext === '.js' || ext === '.mjs') {
    applicableRules.push(...jsRules);
  }
  if (ext === '.svg') {
    applicableRules.push(...htmlRules);
  }

  for (const rule of applicableRules) {
    let match;
    while ((match = rule.regex.exec(content)) !== null) {
      const url = match[1];
      const isAllowed = ALLOWED_PATTERNS.some((allowed) => allowed.test(url));
      if (!isAllowed) {
        errors.push(`${filename}: forbidden ${rule.name} reference: ${url}`);
      }
    }
  }

  return errors;
}

/**
 * Checks for view leakage between out/local and out/remote, and ensures dev-only routes are excluded.
 */
export function checkViewLeakage(localFiles, remoteFiles) {
  const errors = [];
  const remoteExclusive = ['machine', 'counts', 'admin'];
  const localExclusive = ['incidents', 'incident', 'alerts', 'settings', 'demo'];
  const devOnly = ['styleguide'];

  for (const file of localFiles) {
    const normalized = file.replace(/\\/g, '/');
    for (const route of remoteExclusive) {
      if (normalized === `${route}/index.html` || normalized === `${route}.html` || normalized.startsWith(`${route}/`)) {
        errors.push(`View leakage: out/local contains remote-only route "${route}"`);
      }
    }
    for (const route of devOnly) {
      if (normalized === `${route}/index.html` || normalized === `${route}.html` || normalized.startsWith(`${route}/`)) {
        errors.push(`Production build error: out/local contains dev-only route "${route}"`);
      }
    }
  }

  for (const file of remoteFiles) {
    const normalized = file.replace(/\\/g, '/');
    for (const route of localExclusive) {
      if (normalized === `${route}/index.html` || normalized === `${route}.html` || normalized.startsWith(`${route}/`)) {
        errors.push(`View leakage: out/remote contains local-only route "${route}"`);
      }
    }
    for (const route of devOnly) {
      if (normalized === `${route}/index.html` || normalized === `${route}.html` || normalized.startsWith(`${route}/`)) {
        errors.push(`Production build error: out/remote contains dev-only route "${route}"`);
      }
    }
  }

  return errors;
}

function getAllFiles(dirPath, arrayOfFiles = []) {
  if (!fs.existsSync(dirPath)) return arrayOfFiles;
  const files = fs.readdirSync(dirPath);

  for (const file of files) {
    const fullPath = path.join(dirPath, file);
    if (fs.statSync(fullPath).isDirectory()) {
      getAllFiles(fullPath, arrayOfFiles);
    } else {
      arrayOfFiles.push(fullPath);
    }
  }

  return arrayOfFiles;
}

export function runStaticChecks(rootDir = defaultRootDir) {
  const allErrors = [];

  // 1. Source analysis
  const srcDir = path.join(rootDir, 'src');
  if (fs.existsSync(srcDir)) {
    const srcFiles = getAllFiles(srcDir).map((f) => path.relative(rootDir, f));
    allErrors.push(...checkForbiddenSourceFiles(srcFiles));
  }

  // 2. Built output analysis
  const outDir = path.join(rootDir, 'out');
  const localOutDir = path.join(outDir, 'local');
  const remoteOutDir = path.join(outDir, 'remote');

  if (fs.existsSync(localOutDir) && fs.existsSync(remoteOutDir)) {
    const localFiles = getAllFiles(localOutDir).map((f) => path.relative(localOutDir, f));
    const remoteFiles = getAllFiles(remoteOutDir).map((f) => path.relative(remoteOutDir, f));

    allErrors.push(...checkViewLeakage(localFiles, remoteFiles));

    const allOutFiles = getAllFiles(outDir);
    for (const filePath of allOutFiles) {
      const ext = path.extname(filePath).toLowerCase();
      if (['.html', '.js', '.css', '.svg'].includes(ext)) {
        const content = fs.readFileSync(filePath, 'utf-8');
        const relPath = path.relative(rootDir, filePath);
        allErrors.push(...checkExternalReferencesInContent(content, relPath));
      }
    }
  }

  return allErrors;
}

// Direct execution CLI entrypoint
if (process.argv[1] && path.resolve(process.argv[1]) === path.resolve(__filename)) {
  const errors = runStaticChecks();
  if (errors.length > 0) {
    console.error(`\x1b[31mcheck-static failed with ${errors.length} error(s):\x1b[0m`);
    for (const err of errors) {
      console.error(`  - ${err}`);
    }
    process.exit(1);
  } else {
    console.log('\x1b[32mcheck-static passed: no forbidden source patterns, external requests, or view leakage.\x1b[0m');
    process.exit(0);
  }
}
