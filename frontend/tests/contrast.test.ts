import { describe, it, expect } from 'vitest';

/**
 * WCAG 2.1 relative luminance and contrast ratio calculations.
 * Used to verify design token contrast meets accessibility requirements.
 */

function sRGBtoLinear(c: number): number {
  const s = c / 255;
  return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
}

function relativeLuminance(r: number, g: number, b: number): number {
  return 0.2126 * sRGBtoLinear(r) + 0.7152 * sRGBtoLinear(g) + 0.0722 * sRGBtoLinear(b);
}

function contrastRatio(l1: number, l2: number): number {
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

function hexToRgb(hex: string): [number, number, number] {
  const h = hex.replace('#', '');
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

function rgbaOnWhite(r: number, g: number, b: number, a: number): [number, number, number] {
  // Composite rgba colour on white (#FFF) background
  return [
    Math.round(r * a + 255 * (1 - a)),
    Math.round(g * a + 255 * (1 - a)),
    Math.round(b * a + 255 * (1 - a)),
  ];
}

function rgbaOnBlack(r: number, g: number, b: number, a: number): [number, number, number] {
  // Composite rgba colour on black (#000) background
  return [Math.round(r * a), Math.round(g * a), Math.round(b * a)];
}

// ===== Light theme token values =====
const LIGHT = {
  bg: hexToRgb('#FFFFFF'),
  surface: hexToRgb('#FFFFFF'),
  fg: hexToRgb('#000000'),
  fgMuted: rgbaOnWhite(0, 0, 0, 0.62), // rgba(0,0,0,0.62) on white
  blue100: hexToRgb('#EAF4FF'),
  blue300: hexToRgb('#BFDFFF'),
  blue500: hexToRgb('#7CC0FF'),
};

// ===== Dark theme token values =====
const DARK = {
  bg: hexToRgb('#000000'),
  surface: hexToRgb('#0A0A0A'),
  fg: hexToRgb('#FFFFFF'),
  fgMuted: rgbaOnBlack(255, 255, 255, 0.65), // rgba(255,255,255,0.65) on black
  blue100: hexToRgb('#0B1B2B'),
  blue300: hexToRgb('#7CC0FF'),
  blue500: hexToRgb('#BFDFFF'),
};

function lum(rgb: [number, number, number]): number {
  return relativeLuminance(...rgb);
}

function cr(a: [number, number, number], b: [number, number, number]): number {
  return contrastRatio(lum(a), lum(b));
}

describe('WCAG contrast ratios for design tokens', () => {
  describe('Light theme', () => {
    it('fg on bg >= 4.5:1', () => {
      const ratio = cr(LIGHT.fg, LIGHT.bg);
      console.log(`  Light fg on bg: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('fg-muted on bg >= 4.5:1', () => {
      const ratio = cr(LIGHT.fgMuted, LIGHT.bg);
      console.log(`  Light fg-muted on bg: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('fg-muted on surface >= 4.5:1', () => {
      const ratio = cr(LIGHT.fgMuted, LIGHT.surface);
      console.log(`  Light fg-muted on surface: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('fg on blue-300 fill >= 4.5:1', () => {
      const ratio = cr(LIGHT.fg, LIGHT.blue300);
      console.log(`  Light fg on blue-300: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('fg on blue-500 fill >= 4.5:1', () => {
      const ratio = cr(LIGHT.fg, LIGHT.blue500);
      console.log(`  Light fg on blue-500: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('white on black pill (BLOCK state) >= 4.5:1', () => {
      const ratio = cr(hexToRgb('#FFFFFF'), hexToRgb('#000000'));
      console.log(`  Light white on black pill: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });
  });

  describe('Dark theme', () => {
    it('fg on bg >= 4.5:1', () => {
      const ratio = cr(DARK.fg, DARK.bg);
      console.log(`  Dark fg on bg: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('fg-muted on bg >= 4.5:1', () => {
      const ratio = cr(DARK.fgMuted, DARK.bg);
      console.log(`  Dark fg-muted on bg: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('fg-muted on surface >= 4.5:1', () => {
      const ratio = cr(DARK.fgMuted, DARK.surface);
      console.log(`  Dark fg-muted on surface: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('text (black) on blue-300 fill >= 4.5:1', () => {
      // Per FRONTEND_DESIGN.md section 1: text on light-blue fills is always black
      const ratio = cr(hexToRgb('#000000'), DARK.blue300);
      console.log(`  Dark text (black) on blue-300: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('text (black) on blue-500 fill >= 4.5:1', () => {
      // Per FRONTEND_DESIGN.md section 1: text on light-blue fills is always black
      const ratio = cr(hexToRgb('#000000'), DARK.blue500);
      console.log(`  Dark text (black) on blue-500: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('fg (white) on blue-100 fill (dark accent) >= 4.5:1', () => {
      const ratio = cr(DARK.fg, DARK.blue100);
      console.log(`  Dark fg on blue-100: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });

    it('white on black pill (BLOCK state) >= 4.5:1', () => {
      // In dark mode, BLOCK pill is still black bg with white text
      const ratio = cr(hexToRgb('#FFFFFF'), hexToRgb('#000000'));
      console.log(`  Dark white on black pill: ${ratio.toFixed(2)}:1`);
      expect(ratio).toBeGreaterThanOrEqual(4.5);
    });
  });
});

