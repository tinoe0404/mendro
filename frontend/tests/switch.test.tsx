import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { Switch } from '@/components/ui/Switch';

describe('Switch component', () => {
  it('renders with role="switch" and aria-checked', () => {
    render(
      <Switch
        checked={true}
        onCheckedChange={() => {}}
        label="Test switch"
      />
    );

    const switchBtn = screen.getByRole('switch', { name: /test switch/i });
    expect(switchBtn).toBeInTheDocument();
    expect(switchBtn).toHaveAttribute('aria-checked', 'true');
  });

  it('renders visible label and optional description with aria-describedby', () => {
    render(
      <Switch
        checked={false}
        onCheckedChange={() => {}}
        label="Notifications"
        description="Receive alerts for safety checks"
      />
    );

    expect(screen.getByText('Notifications')).toBeInTheDocument();
    const desc = screen.getByText('Receive alerts for safety checks');
    expect(desc).toBeInTheDocument();

    const switchBtn = screen.getByRole('switch');
    expect(switchBtn).toHaveAttribute('aria-checked', 'false');
    expect(switchBtn).toHaveAttribute('aria-describedby', desc.id);
  });

  it('provides a 44px minimum touch target container', () => {
    const { container } = render(
      <Switch
        checked={false}
        onCheckedChange={() => {}}
        label="Touch target test"
      />
    );

    const switchBtn = screen.getByRole('switch');
    // Ensure button has touch target sizing
    expect(switchBtn.className).toMatch(/min-h-\[44px\]/);
  });

  it('invokes onCheckedChange when clicked', () => {
    const handleChange = vi.fn();
    render(
      <Switch
        checked={false}
        onCheckedChange={handleChange}
        label="Toggle"
      />
    );

    const switchBtn = screen.getByRole('switch');
    fireEvent.click(switchBtn);

    expect(handleChange).toHaveBeenCalledWith(true);
  });

  it('is keyboard operable with Space and Enter', () => {
    const handleChange = vi.fn();
    render(
      <Switch
        checked={false}
        onCheckedChange={handleChange}
        label="Keyboard toggle"
      />
    );

    const switchBtn = screen.getByRole('switch');

    // Space key
    fireEvent.keyDown(switchBtn, { key: ' ' });
    expect(handleChange).toHaveBeenCalledWith(true);

    // Enter key
    fireEvent.keyDown(switchBtn, { key: 'Enter' });
    expect(handleChange).toHaveBeenCalledWith(true);
  });

  it('does not toggle when disabled', () => {
    const handleChange = vi.fn();
    render(
      <Switch
        checked={false}
        onCheckedChange={handleChange}
        label="Disabled switch"
        disabled={true}
      />
    );

    const switchBtn = screen.getByRole('switch');
    expect(switchBtn).toBeDisabled();

    fireEvent.click(switchBtn);
    expect(handleChange).not.toHaveBeenCalled();

    fireEvent.keyDown(switchBtn, { key: ' ' });
    expect(handleChange).not.toHaveBeenCalled();
  });
});
