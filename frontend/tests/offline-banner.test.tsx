import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { OfflineBanner } from '@/components/alerts/OfflineBanner';

describe('OfflineBanner', () => {
  it('does not render when online', () => {
    const { container } = render(
      <OfflineBanner connectivity="online" queuedCount={0} />
    );
    expect(container.firstChild).toBeNull();
  });

  it('renders blue-100 card when offline with 0 queued alerts', () => {
    render(<OfflineBanner connectivity="offline" queuedCount={0} />);

    const banner = screen.getByRole('status');
    expect(banner).toBeInTheDocument();
    expect(banner.className).toContain('bg-blue-100');
    expect(banner.className).toContain('border-blue-300');
    expect(banner).toHaveTextContent(/no internet connection/i);
    expect(banner).toHaveTextContent(/no alerts are waiting/i);
  });

  it('renders singular "1 alert will be sent" when queuedCount is 1', () => {
    render(<OfflineBanner connectivity="offline" queuedCount={1} />);

    expect(screen.getByRole('status')).toHaveTextContent(
      'No internet connection. Mendro keeps working, and 1 alert will be sent when it returns.'
    );
  });

  it('renders plural "N alerts will be sent" when queuedCount is greater than 1', () => {
    render(<OfflineBanner connectivity="offline" queuedCount={4} />);

    expect(screen.getByRole('status')).toHaveTextContent(
      'No internet connection. Mendro keeps working, and 4 alerts will be sent when it returns.'
    );
  });
});
