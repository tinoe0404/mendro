/**
 * Small client-side file download helper using Blob and temporary anchor.
 */
export function downloadText(name: string, text: string): void {
  if (typeof document === 'undefined') return;

  const blob = new Blob([text], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');

  a.href = url;
  a.download = name;
  a.style.display = 'none';

  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);

  URL.revokeObjectURL(url);
}
