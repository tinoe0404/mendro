import { getViewMode } from '@/lib/viewMode';

export default function RootPage() {
  const view = getViewMode();

  if (view === 'remote') {
    return (
      <main className="py-8">
        <h1 className="text-2xl font-bold mb-2">Fleet Overview</h1>
        <p className="text-sm">This page is built in Task 6.</p>
      </main>
    );
  }

  return (
    <main className="py-8">
      <h1 className="text-2xl font-bold mb-2">System Overview</h1>
      <p className="text-sm">This page is built in Task 3.</p>
    </main>
  );
}

