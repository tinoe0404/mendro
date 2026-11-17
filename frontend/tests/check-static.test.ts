import { describe, it, expect } from 'vitest';
import {
  checkForbiddenSourceFiles,
  checkExternalReferencesInContent,
  checkViewLeakage,
} from '../scripts/check-static.mjs';

describe('check-static static analysis', () => {
  describe('checkForbiddenSourceFiles', () => {
    it('detects app/api folder', () => {
      const paths = ['src/app/api/route.ts', 'src/app/page.tsx'];
      const errors = checkForbiddenSourceFiles(paths);
      expect(errors).toContain('Forbidden app/api route found: src/app/api/route.ts');
    });

    it('detects dynamic [param] folders', () => {
      const paths = ['src/app/incident/[id]/page.tsx'];
      const errors = checkForbiddenSourceFiles(paths);
      expect(errors).toContain('Forbidden dynamic route [param] found: src/app/incident/[id]/page.tsx');
    });

    it('detects middleware.ts or middleware.js', () => {
      const paths = ['src/middleware.ts'];
      const errors = checkForbiddenSourceFiles(paths);
      expect(errors).toContain('Forbidden middleware found: src/middleware.ts');
    });

    it('passes on valid static App Router structure', () => {
      const paths = [
        'src/app/layout.tsx',
        'src/app/page.tsx',
        'src/app/incidents/page.tsx',
        'src/app/machine/page.tsx',
      ];
      const errors = checkForbiddenSourceFiles(paths);
      expect(errors).toHaveLength(0);
    });
  });

  describe('checkExternalReferencesInContent', () => {
    it('detects external script src', () => {
      const html = '<script src="https://cdn.example.com/analytics.js"></script>';
      const errors = checkExternalReferencesInContent(html, 'test.html');
      expect(errors.length).toBeGreaterThan(0);
      expect(errors[0]).toMatch(/external script/i);
    });

    it('detects external link href (fonts/stylesheets)', () => {
      const html = '<link rel="stylesheet" href="https://fonts.googleapis.com/css?family=Inter">';
      const errors = checkExternalReferencesInContent(html, 'test.html');
      expect(errors.length).toBeGreaterThan(0);
      expect(errors[0]).toMatch(/external stylesheet/i);
    });

    it('detects external image src', () => {
      const html = '<img src="https://images.example.com/logo.png" alt="logo" />';
      const errors = checkExternalReferencesInContent(html, 'test.html');
      expect(errors.length).toBeGreaterThan(0);
      expect(errors[0]).toMatch(/external image/i);
    });

    it('detects external iframe src', () => {
      const html = '<iframe src="https://evil.com/frame"></iframe>';
      const errors = checkExternalReferencesInContent(html, 'test.html');
      expect(errors.length).toBeGreaterThan(0);
      expect(errors[0]).toMatch(/external iframe/i);
    });

    it('detects external CSS url() and @import', () => {
      const css1 = "body { background: url('https://cdn.example.com/bg.png'); }";
      expect(checkExternalReferencesInContent(css1, 'style.css').length).toBeGreaterThan(0);

      const css2 = "@import url('https://fonts.googleapis.com/css');";
      expect(checkExternalReferencesInContent(css2, 'style.css').length).toBeGreaterThan(0);
    });

    it('detects external fetch and XHR calls in JS', () => {
      const js1 = "fetch('https://api.external.com/telemetry');";
      expect(checkExternalReferencesInContent(js1, 'app.js').length).toBeGreaterThan(0);

      const js2 = 'const xhr = new XMLHttpRequest(); xhr.open("GET", "https://api.external.com");';
      expect(checkExternalReferencesInContent(js2, 'app.js').length).toBeGreaterThan(0);
    });

    it('allows harmless strings via allow-list', () => {
      const svg = '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"></svg>';
      expect(checkExternalReferencesInContent(svg, 'icon.svg')).toHaveLength(0);

      const reactErr = 'See https://react.dev/errors/123 for full details.';
      expect(checkExternalReferencesInContent(reactErr, 'bundle.js')).toHaveLength(0);

      const nextErr = 'Read more: https://nextjs.org/docs/messages/export-image-api';
      expect(checkExternalReferencesInContent(nextErr, 'bundle.js')).toHaveLength(0);
    });
  });

  describe('checkViewLeakage', () => {
    it('fails when out/local contains remote-only pages including admin routes', () => {
      const localFiles = ['index.html', 'incidents/index.html', 'machine/index.html', 'admin/index.html'];
      const remoteFiles = ['index.html', 'machine/index.html', 'counts/index.html'];
      const errors = checkViewLeakage(localFiles, remoteFiles);
      expect(errors).toContain('View leakage: out/local contains remote-only route "machine"');
      expect(errors).toContain('View leakage: out/local contains remote-only route "admin"');
    });

    it('fails when out/remote contains local-only pages', () => {
      const localFiles = ['index.html', 'incidents/index.html'];
      const remoteFiles = ['index.html', 'machine/index.html', 'alerts/index.html'];
      const errors = checkViewLeakage(localFiles, remoteFiles);
      expect(errors).toContain('View leakage: out/remote contains local-only route "alerts"');
    });

    it('fails when out/local or out/remote contains dev-only styleguide', () => {
      const localWithStyleguide = ['index.html', 'styleguide/index.html'];
      const remoteClean = ['index.html', 'machine/index.html'];
      const errorsLocal = checkViewLeakage(localWithStyleguide, remoteClean);
      expect(errorsLocal).toContain('Production build error: out/local contains dev-only route "styleguide"');

      const localClean = ['index.html'];
      const remoteWithStyleguide = ['index.html', 'styleguide/index.html'];
      const errorsRemote = checkViewLeakage(localClean, remoteWithStyleguide);
      expect(errorsRemote).toContain('Production build error: out/remote contains dev-only route "styleguide"');
    });

    it('passes when local and remote outputs strictly match their view routes with shared login and admin routes in remote', () => {
      const localFiles = [
        'index.html',
        'incidents/index.html',
        'incident/index.html',
        'alerts/index.html',
        'settings/index.html',
        'demo/index.html',
        'login/index.html',
      ];
      const remoteFiles = [
        'index.html',
        'machine/index.html',
        'counts/index.html',
        'admin/index.html',
        'admin/customer/index.html',
        'admin/counts/index.html',
        'login/index.html',
      ];
      const errors = checkViewLeakage(localFiles, remoteFiles);
      expect(errors).toHaveLength(0);
    });
  });
});

