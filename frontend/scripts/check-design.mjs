import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const defaultRootDir = path.resolve(__dirname, '..');

/**
 * Strips comments from code so commented explanations don't trigger false positives.
 */
function stripComments(content) {
  // Replace multi-line comments and single-line comments (ignoring :// in URLs)
  return content
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/(^|[^:])\/\/.*$/gm, '$1');
}

/**
 * 1. Checks for hardcoded colour literals outside the tokens file.
 * tokens.css is the ONLY file permitted to contain colour literals.
 */
export function findForbiddenColourLiterals(filePath, content) {
  const errors = [];
  const normalizedPath = filePath.replace(/\\/g, '/');

  // Allow the tokens CSS file
  if (normalizedPath.endsWith('styles/tokens.css')) {
    return errors;
  }

  // Allow tests directory if needed for test cases, but scan all src/
  if (normalizedPath.includes('/tests/') || normalizedPath.startsWith('tests/')) {
    return errors;
  }

  const clean = stripComments(content);

  // Hex color regex: #RGB, #RGBA, #RRGGBB, #RRGGBBAA
  const hexRegex = /#([0-9a-fA-F]{3,8})\b/g;
  let match;
  while ((match = hexRegex.exec(clean)) !== null) {
    errors.push(
      `Forbidden colour literal "${match[0]}" found in ${filePath} (only allowed in tokens.css)`
    );
  }

  // rgb(), rgba(), hsl(), hsla()
  const funcColorRegex = /\b(rgba?|hsla?)\s*\([^)]*\)/gi;
  while ((match = funcColorRegex.exec(clean)) !== null) {
    errors.push(
      `Forbidden functional colour "${match[0]}" found in ${filePath} (only allowed in tokens.css)`
    );
  }

  return errors;
}

/**
 * 2. Checks for forbidden Tailwind color classes not in the token palette.
 */
const FORBIDDEN_TAILWIND_COLOR_NAMES = [
  'slate',
  'gray',
  'zinc',
  'neutral',
  'stone',
  'red',
  'orange',
  'amber',
  'yellow',
  'lime',
  'green',
  'emerald',
  'teal',
  'cyan',
  'sky',
  'indigo',
  'violet',
  'purple',
  'fuchsia',
  'pink',
  'rose',
];

export function findForbiddenTailwindClasses(filePath, content) {
  const errors = [];
  const clean = stripComments(content);

  // Check forbidden hues (e.g. text-red-500, bg-green-100, border-slate-200)
  for (const hue of FORBIDDEN_TAILWIND_COLOR_NAMES) {
    const regex = new RegExp(`\\b(?:bg|text|border|ring|fill|stroke)-${hue}-[0-9]{2,3}\\b`, 'g');
    let match;
    while ((match = regex.exec(clean)) !== null) {
      errors.push(
        `Forbidden Tailwind colour class "${match[0]}" in ${filePath} (palette outside tokens)`
      );
    }
  }

  // For blue, only 100, 300, 500 are allowed tokens
  const forbiddenBlueRegex = /\b(?:bg|text|border|ring|fill|stroke)-blue-(?!(?:100|300|500)\b)[0-9]{2,3}\b/g;
  let blueMatch;
  while ((blueMatch = forbiddenBlueRegex.exec(clean)) !== null) {
    errors.push(
      `Forbidden non-token blue class "${blueMatch[0]}" in ${filePath} (only blue-100, blue-300, blue-500 are allowed)`
    );
  }

  return errors;
}

/**
 * 3. Checks for external font requests (Google Fonts, external CDN, etc.).
 */
export function findExternalFontRequests(filePath, content) {
  const errors = [];
  const clean = stripComments(content);

  const patterns = [
    /https?:\/\/[^\s"'`)]*fonts\.(?:googleapis|gstatic)\.com[^\s"'`)]*/gi,
    /https?:\/\/[^\s"'`)]*typekit\.net[^\s"'`)]*/gi,
    /https?:\/\/[^\s"'`)]+\.(?:woff2?|ttf|otf|eot)(?:\?[^\s"'`)]*)?/gi,
  ];

  for (const regex of patterns) {
    let match;
    while ((match = regex.exec(clean)) !== null) {
      errors.push(
        `Forbidden external font request "${match[0]}" in ${filePath} (fonts must be self-hosted)`
      );
    }
  }

  return errors;
}

/**
 * 4. Checks for box-shadow heavier than the allowed token (0 1px 2px rgba(0,0,0,0.04)).
 */
export function findForbiddenShadows(filePath, content) {
  const errors = [];
  const clean = stripComments(content);

  // Forbidden Tailwind shadow classes: shadow-md, shadow-lg, shadow-xl, shadow-2xl, shadow-inner
  const heavyShadowClasses = /\bshadow-(?:md|lg|xl|2xl|inner)\b/g;
  let match;
  while ((match = heavyShadowClasses.exec(clean)) !== null) {
    errors.push(
      `Forbidden heavy shadow class "${match[0]}" in ${filePath} (only shadow-sm and shadow-none are allowed)`
    );
  }

  // Inline CSS box-shadow
  const inlineShadowRegex = /box-?shadow\s*:\s*([^;}\n]+)/gi;
  while ((match = inlineShadowRegex.exec(clean)) !== null) {
    const val = match[1].trim();
    if (
      val !== 'none' &&
      val !== 'var(--shadow-sm)' &&
      val !== '0 1px 2px rgba(0,0,0,0.04)' &&
      val !== '0 1px 2px rgba(0, 0, 0, 0.04)'
    ) {
      errors.push(
        `Forbidden inline box-shadow "${val}" in ${filePath} (only 0 1px 2px rgba(0,0,0,0.04) or none is allowed)`
      );
    }
  }

  return errors;
}

function getAllSourceFiles(dirPath, arrayOfFiles = []) {
  if (!fs.existsSync(dirPath)) return arrayOfFiles;
  const files = fs.readdirSync(dirPath);

  for (const file of files) {
    const fullPath = path.join(dirPath, file);
    if (fs.statSync(fullPath).isDirectory()) {
      getAllSourceFiles(fullPath, arrayOfFiles);
    } else {
      const ext = path.extname(file).toLowerCase();
      if (['.ts', '.tsx', '.js', '.jsx', '.css', '.mjs'].includes(ext)) {
        arrayOfFiles.push(fullPath);
      }
    }
  }

  return arrayOfFiles;
}

export function runDesignChecks(rootDir = defaultRootDir) {
  const errors = [];
  const srcDir = path.join(rootDir, 'src');

  if (!fs.existsSync(srcDir)) {
    return [`Source directory not found: ${srcDir}`];
  }

  const files = getAllSourceFiles(srcDir);

  for (const file of files) {
    const relPath = path.relative(rootDir, file);
    const content = fs.readFileSync(file, 'utf8');

    errors.push(...findForbiddenColourLiterals(relPath, content));
    errors.push(...findForbiddenTailwindClasses(relPath, content));
    errors.push(...findExternalFontRequests(relPath, content));
    errors.push(...findForbiddenShadows(relPath, content));
  }

  return errors;
}

// CLI execution
if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  console.log('Running design checks (tokens, typography, palette, shadows)...');
  const errors = runDesignChecks();

  if (errors.length > 0) {
    console.error(`Design check FAILED with ${errors.length} issue(s):`);
    for (const err of errors) {
      console.error(`  - ${err}`);
    }
    process.exit(1);
  }

  console.log('Design checks PASSED: all tokens, palette constraints, and self-hosted fonts verified.');
  process.exit(0);
}
