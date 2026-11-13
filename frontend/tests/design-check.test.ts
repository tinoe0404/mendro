import { describe, it, expect } from 'vitest';
import {
  findForbiddenColourLiterals,
  findForbiddenTailwindClasses,
  findExternalFontRequests,
  findForbiddenShadows,
} from '../scripts/check-design.mjs';

describe('Design checker - check-design.mjs', () => {
  describe('findForbiddenColourLiterals', () => {
    it('passes clean file with only token references or variable usages', () => {
      const code = `
        export function MyCard() {
          return <div className="bg-surface text-fg border-border">Hello</div>;
        }
      `;
      const issues = findForbiddenColourLiterals('src/components/MyCard.tsx', code);
      expect(issues).toEqual([]);
    });

    it('fails on hardcoded hex colors in source files outside tokens.css', () => {
      const code = `const red = '#FF0000';`;
      const issues = findForbiddenColourLiterals('src/components/Bad.tsx', code);
      expect(issues.length).toBeGreaterThan(0);
      expect(issues[0]).toContain('#FF0000');
    });

    it('fails on rgb() or hsl() literals in source files', () => {
      const code = `const color = 'rgb(255, 0, 0)';`;
      const issues = findForbiddenColourLiterals('src/components/Bad.tsx', code);
      expect(issues.length).toBeGreaterThan(0);
    });

    it('allows tokens.css to define colour literals', () => {
      const tokensCode = `
        :root {
          --bg: #FFFFFF;
          --fg: #000000;
          --blue-100: #EAF4FF;
        }
      `;
      const issues = findForbiddenColourLiterals('src/styles/tokens.css', tokensCode);
      expect(issues).toEqual([]);
    });
  });

  describe('findForbiddenTailwindClasses', () => {
    it('passes allowed token classes', () => {
      const code = `
        <div className="bg-bg text-fg text-muted border-border hover:bg-hover bg-blue-100 text-blue-300 bg-blue-500 bg-transparent text-current bg-black text-white" />
      `;
      const issues = findForbiddenTailwindClasses('src/components/Good.tsx', code);
      expect(issues).toEqual([]);
    });

    it('fails on standard Tailwind palette colors like red, green, gray, slate, etc.', () => {
      const badCases = [
        '<div className="text-red-500" />',
        '<div className="bg-green-600" />',
        '<div className="text-gray-400" />',
        '<div className="border-slate-200" />',
        '<div className="bg-amber-100" />',
        '<div className="text-blue-600" />', // non-token blue (only 100, 300, 500 allowed)
      ];

      for (const bad of badCases) {
        const issues = findForbiddenTailwindClasses('src/components/Bad.tsx', bad);
        expect(issues.length, `Expected issues for ${bad}`).toBeGreaterThan(0);
      }
    });
  });

  describe('findExternalFontRequests', () => {
    it('passes local font imports', () => {
      const code = `import '@fontsource-variable/inter';`;
      const issues = findExternalFontRequests('src/app/globals.css', code);
      expect(issues).toEqual([]);
    });

    it('fails on Google Fonts or external http/https font links', () => {
      const code1 = `@import url('https://fonts.googleapis.com/css2?family=Inter');`;
      const issues1 = findExternalFontRequests('src/app/globals.css', code1);
      expect(issues1.length).toBeGreaterThan(0);

      const code2 = `<link href="https://fonts.gstatic.com" rel="preconnect" />`;
      const issues2 = findExternalFontRequests('src/app/layout.tsx', code2);
      expect(issues2.length).toBeGreaterThan(0);
    });
  });

  describe('findForbiddenShadows', () => {
    it('passes shadow-none, shadow-sm or no shadow', () => {
      const code = `<div className="shadow-none sm:shadow-sm" />`;
      const issues = findForbiddenShadows('src/components/Good.tsx', code);
      expect(issues).toEqual([]);
    });

    it('fails on heavy shadows like shadow-md, shadow-lg, shadow-xl, shadow-2xl', () => {
      const badCases = [
        '<div className="shadow-md" />',
        '<div className="shadow-lg" />',
        '<div className="shadow-xl" />',
        '<div className="shadow-2xl" />',
        '<div style={{ boxShadow: "0 10px 15px rgba(0,0,0,0.5)" }} />',
      ];

      for (const bad of badCases) {
        const issues = findForbiddenShadows('src/components/Bad.tsx', bad);
        expect(issues.length, `Expected issues for ${bad}`).toBeGreaterThan(0);
      }
    });
  });
});
