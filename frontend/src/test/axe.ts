import axe, { type RunOptions, type AxeResults, type Result } from 'axe-core';

/**
 * Accessibility checking helper using axe-core in jsdom.
 *
 * NOTE: The 'color-contrast' rule is disabled here because jsdom cannot compute
 * rendered layout, pixel rendering, or computed styles accurately.
 * We rely on our dedicated design token contrast suite in `tests/contrast.test.ts`
 * (which verifies that every text and background token pair exceeds WCAG AA 4.5:1 ratio)
 * and manual verification in real browsers as specified in docs/frontend-qa.md.
 */
export async function checkA11y(
  container: Element | Document = document.body,
  options?: RunOptions
): Promise<{
  results: AxeResults;
  violations: Result[];
  seriousOrCritical: Result[];
  moderate: Result[];
  passes: Result[];
}> {
  const mergedOptions: RunOptions = {
    rules: {
      'color-contrast': { enabled: false },
      ...(options?.rules || {}),
    },
    ...options,
  };

  const results = await axe.run(container as any, mergedOptions);

  const seriousOrCritical = results.violations.filter(
    (v) => v.impact === 'serious' || v.impact === 'critical'
  );

  const moderate = results.violations.filter(
    (v) => v.impact === 'moderate'
  );

  return {
    results,
    violations: results.violations,
    seriousOrCritical,
    moderate,
    passes: results.passes,
  };
}
