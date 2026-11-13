import Link from 'next/link';

export default function NotFound() {
  return (
    <div className="py-12">
      <h1 className="text-2xl font-bold mb-2">Page Not Found</h1>
      <p className="mb-4">The requested page does not exist in this view.</p>
      <Link href="/" className="underline text-sm">
        Return to Overview
      </Link>
    </div>
  );
}

