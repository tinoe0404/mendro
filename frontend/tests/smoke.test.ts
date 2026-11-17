import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { validateHtml, checkFileSizeLimit } from '../scripts/smoke.mjs';

describe('Smoke test script validation rules', () => {
  const validHtml = `
    <!DOCTYPE html>
    <html lang="en">
      <head>
        <meta charset="utf-8" />
        <title>Overview · Mendro</title>
        <link rel="stylesheet" href="/_next/static/css/styles.css" />
      </head>
      <body>
        <main id="main-content">
          <h1>Overview</h1>
          <p>Contact <a href="mailto:support@mendro.co.zw">Support</a> or <a href="tel:+263771234567">Call</a></p>
          <a href="/incidents">Incidents</a>
        </main>
      </body>
    </html>
  `;

  it('passes on valid HTML shell with exactly 1 h1, title, lang="en", and only allowed URLs', () => {
    const result = validateHtml(validHtml, '/');
    expect(result.valid).toBe(true);
    expect(result.errors).toHaveLength(0);
    expect(result.title).toBe('Overview · Mendro');
    expect(result.referencedAssets).toContain('/_next/static/css/styles.css');
  });

  it('fails if h1 is missing', () => {
    const htmlNoH1 = validHtml.replace(/<h1>Overview<\/h1>/, '<p>Overview</p>');
    const result = validateHtml(htmlNoH1, '/');
    expect(result.valid).toBe(false);
    expect(result.errors.some((e) => e.includes('Expected exactly 1 <h1>, found 0'))).toBe(true);
  });

  it('fails if multiple h1s are present', () => {
    const htmlTwoH1s = validHtml.replace('<h1>Overview</h1>', '<h1>First</h1><h1>Second</h1>');
    const result = validateHtml(htmlTwoH1s, '/');
    expect(result.valid).toBe(false);
    expect(result.errors.some((e) => e.includes('Expected exactly 1 <h1>, found 2'))).toBe(true);
  });

  it('fails if title tag is missing or whitespace only', () => {
    const htmlNoTitle = validHtml.replace(/<title>Overview · Mendro<\/title>/, '<title>   </title>');
    const result = validateHtml(htmlNoTitle, '/');
    expect(result.valid).toBe(false);
    expect(result.errors.some((e) => e.includes('Missing or empty <title>'))).toBe(true);
  });

  it('fails if lang="en" is missing from html tag', () => {
    const htmlNoLang = validHtml.replace('lang="en"', '');
    const result = validateHtml(htmlNoLang, '/');
    expect(result.valid).toBe(false);
    expect(result.errors.some((e) => e.includes('Missing lang="en"'))).toBe(true);
  });

  it('fails if disallowed external URLs are present in href or src', () => {
    const htmlWithExternal = validHtml.replace(
      '</body>',
      '<a href="https://tracker.google.com/pixel">Tracking</a></body>'
    );
    const result = validateHtml(htmlWithExternal, '/');
    expect(result.valid).toBe(false);
    expect(result.errors.some((e) => e.includes('Disallowed external URLs found'))).toBe(true);
  });

  it('allows mailto: and tel: and relative URLs', () => {
    const htmlWithContacts = `
      <!DOCTYPE html>
      <html lang="en">
        <head><title>Test · Mendro</title></head>
        <body>
          <h1>Test</h1>
          <a href="mailto:admin@example.com">Email</a>
          <a href="tel:+123456789">Call</a>
          <a href="/local/path">Local link</a>
        </body>
      </html>
    `;
    const result = validateHtml(htmlWithContacts, '/');
    expect(result.valid).toBe(true);
  });

  it('checkFileSizeLimit detects files larger than maxBytes', () => {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'mendro-smoke-test-'));
    try {
      const smallFile = path.join(tmpDir, 'small.txt');
      fs.writeFileSync(smallFile, Buffer.alloc(100));

      const largeFile = path.join(tmpDir, 'large.bin');
      fs.writeFileSync(largeFile, Buffer.alloc(1024 * 1024 + 10)); // > 1MB

      const oversized = checkFileSizeLimit(tmpDir, 1024 * 1024);
      expect(oversized).toHaveLength(1);
      expect(oversized[0].path).toBe('large.bin');
    } finally {
      fs.rmSync(tmpDir, { recursive: true, force: true });
    }
  });
});
