import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { SWRConfig } from 'swr';
import { ClientProviders } from '@/components/shell/ClientProviders';
import { Navigation } from '@/components/shell/Navigation';
import SettingsPage from '@/app/settings/page';
import RootPage from '@/app/page';
import { MockSource } from '@/data/mock/MockSource';
import { DataError } from '@/data/source';

function renderWithProviders(ui: React.ReactNode, source: MockSource) {
  return render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
      <ClientProviders source={source}>{ui}</ClientProviders>
    </SWRConfig>
  );
}

describe('Settings page (/settings/)', () => {
  let source: MockSource;

  beforeEach(() => {
    source = new MockSource();
    vi.restoreAllMocks();
  });

  it('renders page header and calm section headings', async () => {
    renderWithProviders(<SettingsPage />, source);

    expect(
      await screen.findByRole('heading', { level: 1, name: /^settings$/i })
    ).toBeInTheDocument();

    expect(
      screen.getByText('How Mendro decides when to act, and what it is allowed to do.')
    ).toBeInTheDocument();

    // Section headings
    expect(screen.getByRole('heading', { level: 2, name: /when mendro acts/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: /^alerts$/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: /demonstration mode/i })).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { level: 2, name: /what mendro is allowed to do/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { level: 2, name: /protected files and services/i })
    ).toBeInTheDocument();
  });

  describe('Section: When Mendro acts (Thresholds)', () => {
    it('renders fieldset, 4 threshold fields with labels, hints, unit suffixes, and caution line', async () => {
      renderWithProviders(<SettingsPage />, source);

      await screen.findByRole('heading', { level: 1, name: /^settings$/i });

      // Fieldset legend
      expect(screen.getByText('Threshold limits')).toBeInTheDocument();

      // Four fields
      expect(screen.getByLabelText(/disk use limit/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/memory use limit/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/processor use limit/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/disk growth limit/i)).toBeInTheDocument();

      // Hints
      const hints = screen.getAllByText('Mendro starts paying attention above this.');
      expect(hints.length).toBe(4);

      // Caution line
      expect(
        screen.getByText('Changing these changes when Mendro notices a problem and acts.')
      ).toBeInTheDocument();
    });

    it('enforces Save and Discard enabling rules, shows validation error, and saves successfully', async () => {
      renderWithProviders(<SettingsPage />, source);

      const diskInput = await screen.findByLabelText(/disk use limit/i);
      const saveBtn = screen.getAllByRole('button', { name: /save changes/i })[0];
      const discardBtn = screen.getAllByRole('button', { name: /discard/i })[0];

      // Initially disabled because clean
      expect(saveBtn).toBeDisabled();
      expect(discardBtn).toBeDisabled();

      // Type an invalid value (below 50)
      fireEvent.change(diskInput, { target: { value: '45' } });

      // Error appears and Save is disabled, but Discard is enabled because dirty
      expect(
        await screen.findByText('Choose a whole number between 50 and 99.')
      ).toBeInTheDocument();
      expect(diskInput).toHaveAttribute('aria-invalid', 'true');
      expect(screen.getByText('You have unsaved changes')).toBeInTheDocument();
      expect(saveBtn).toBeDisabled();
      expect(discardBtn).toBeEnabled();

      // Discard reverts back
      fireEvent.click(discardBtn);
      expect(diskInput).toHaveValue(90);
      expect(saveBtn).toBeDisabled();
      expect(discardBtn).toBeDisabled();

      // Type a valid value (80)
      fireEvent.change(diskInput, { target: { value: '80' } });
      expect(saveBtn).toBeEnabled();
      expect(discardBtn).toBeEnabled();

      // Save changes
      fireEvent.click(saveBtn);

      // Saved announcement appears in polite aria-live region
      expect(await screen.findByText('Saved')).toBeInTheDocument();
      const liveRegion = screen.getByText('Saved').closest('[aria-live="polite"]');
      expect(liveRegion).toBeInTheDocument();

      // Source updated
      const updatedSettings = await source.getSettings();
      expect(updatedSettings.thresholds.disk_pct).toBe(80);
    });

    it('displays calm error when saving thresholds fails', async () => {
      vi.spyOn(source, 'updateSettings').mockRejectedValueOnce(
        new DataError('network', 'Connection lost')
      );

      renderWithProviders(<SettingsPage />, source);

      const diskInput = await screen.findByLabelText(/disk use limit/i);
      const saveBtn = screen.getAllByRole('button', { name: /save changes/i })[0];

      fireEvent.change(diskInput, { target: { value: '75' } });
      fireEvent.click(saveBtn);

      expect(
        await screen.findByText('Could not save. Your changes are still here.')
      ).toBeInTheDocument();
    });
  });

  describe('Section: Alerts', () => {
    it('displays switches and masked recipients, and supports Change and Cancel', async () => {
      renderWithProviders(<SettingsPage />, source);

      await screen.findByRole('heading', { level: 1, name: /^settings$/i });

      // Email and WhatsApp switches
      expect(screen.getByRole('switch', { name: /email alerts/i })).toBeInTheDocument();
      expect(screen.getByRole('switch', { name: /whatsapp alerts/i })).toBeInTheDocument();

      // Masked recipients in monospace
      expect(screen.getByText(/o\*\*\*r@example\.com/)).toBeInTheDocument();
      expect(screen.getByText(/\+1555\*\*\*\*567/)).toBeInTheDocument();

      // Change button for Email (use exact match to avoid matching "Save changes")
      const changeButtons = screen.getAllByRole('button', { name: /^change$/i });
      fireEvent.click(changeButtons[0]);

      const emailInput = screen.getByPlaceholderText(/enter email address/i);
      expect(emailInput).toBeInTheDocument();

      // Cancel button hides input
      const cancelBtn = screen.getByRole('button', { name: /cancel/i });
      fireEvent.click(cancelBtn);
      expect(screen.queryByPlaceholderText(/enter email address/i)).not.toBeInTheDocument();
    });

    it('validates recipient, updates real recipient, and maintains masked display', async () => {
      renderWithProviders(<SettingsPage />, source);

      await screen.findByRole('heading', { level: 1, name: /^settings$/i });

      const changeButtons = screen.getAllByRole('button', { name: /^change$/i });
      fireEvent.click(changeButtons[0]);

      const emailInput = screen.getByPlaceholderText(/enter email address/i);
      fireEvent.change(emailInput, { target: { value: 'invalid-email' } });

      expect(await screen.findByText('Enter a valid email address.')).toBeInTheDocument();

      // Enter valid email
      fireEvent.change(emailInput, { target: { value: 'newadmin@domain.com' } });

      const alertsSaveBtn = screen.getAllByRole('button', { name: /save changes/i })[1];
      fireEvent.click(alertsSaveBtn);

      expect(await screen.findByText('Saved')).toBeInTheDocument();

      // Real stored recipient updated
      expect(source.getRealRecipient('email')).toBe('newadmin@domain.com');

      // Display remains masked
      expect(screen.getByText(/n\*\*\*n@domain\.com/)).toBeInTheDocument();
    });
  });

  describe('Section: Demonstration mode', () => {
    it('saves immediately when toggled and plays test sound', async () => {
      renderWithProviders(<SettingsPage />, source);

      const demoSwitch = await screen.findByRole('switch', {
        name: /demonstration mode/i,
      });
      expect(demoSwitch).toHaveAttribute('aria-checked', 'false');

      // Toggle switch
      fireEvent.click(demoSwitch);

      // Saves immediately and shows "Saved"
      expect(await screen.findByText('Saved')).toBeInTheDocument();
      const updated = await source.getSettings();
      expect(updated.demo_mode).toBe(true);

      // Test sound button
      const testSoundBtn = screen.getByRole('button', { name: /test sound/i });
      expect(testSoundBtn).toBeInTheDocument();
      fireEvent.click(testSoundBtn);
    });
  });

  describe('Sidebar Demo visibility', () => {
    it('hides Demo from nav when demo_mode is false and reveals when demo_mode is true', async () => {
      const { unmount } = renderWithProviders(<Navigation view="local" />, source);

      // Initially demo_mode is false
      await waitFor(() => {
        expect(screen.queryByRole('link', { name: /demo/i })).not.toBeInTheDocument();
      });

      unmount();

      // Update demo_mode to true
      await source.updateSettings({ demo_mode: true });
      renderWithProviders(<Navigation view="local" />, source);

      await waitFor(() => {
        expect(screen.getByRole('link', { name: /demo/i })).toBeInTheDocument();
      });
    });
  });

  describe('Section: What Mendro is allowed to do & Protected files', () => {
    it('renders lock notice, version, and 5 actions with risk pills and recovery steps', async () => {
      renderWithProviders(<SettingsPage />, source);

      await screen.findByRole('heading', { level: 1, name: /^settings$/i });

      // Lock notice and version
      expect(
        screen.getByText(
          "These rules are fixed. They can only be changed in Mendro's rule list file, not from this page."
        )
      ).toBeInTheDocument();
      expect(screen.getByText('Rule list version 1')).toBeInTheDocument();

      // 5 operations
      expect(screen.getByText('Clean temporary files')).toBeInTheDocument();
      expect(screen.getByText('Archive log files')).toBeInTheDocument();
      expect(screen.getByText('Restart application')).toBeInTheDocument();
      expect(screen.getByText('Restart background service')).toBeInTheDocument();
      expect(screen.getByText('Restore previous configuration')).toBeInTheDocument();

      // Risk pills
      expect(screen.getAllByText('Low risk').length).toBeGreaterThanOrEqual(3);
      expect(screen.getAllByText('Medium risk').length).toBeGreaterThanOrEqual(2);

      // Disclosures start collapsed
      expect(screen.queryByText(/Moves the files back from quarantine\./)).not.toBeInTheDocument();

      // Expand disclosure for clear_temp
      const disclosureButtons = screen.getAllByRole('button', { name: /details/i });
      fireEvent.click(disclosureButtons[0]);

      // Details appear
      expect(screen.getByText(/Mendro may only touch:/)).toBeInTheDocument();
      expect(screen.getByText('/sandbox/app/tmp')).toBeInTheDocument();
      expect(
        screen.getByText('Moves the files back from quarantine.')
      ).toBeInTheDocument();
    });

    it('renders protected targets with derived plain labels', async () => {
      renderWithProviders(<SettingsPage />, source);

      await screen.findByRole('heading', { level: 1, name: /^settings$/i });

      expect(screen.getByText('Mendro will never change these.')).toBeInTheDocument();

      // Protected paths in monospace
      expect(screen.getByText('/sandbox/db/**')).toBeInTheDocument();
      expect(screen.getByText('/sandbox/app/config/**/*.bak')).toBeInTheDocument();

      // Derived labels
      expect(screen.getAllByText('Database data').length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText('Configuration backups')).toBeInTheDocument();
      expect(screen.getAllByText('System folders').length).toBeGreaterThanOrEqual(1);
    });

    it('never includes the policy field when saving settings', async () => {
      const updateSpy = vi.spyOn(source, 'updateSettings');

      renderWithProviders(<SettingsPage />, source);

      const diskInput = await screen.findByLabelText(/disk use limit/i);
      const saveBtn = screen.getAllByRole('button', { name: /save changes/i })[0];

      fireEvent.change(diskInput, { target: { value: '88' } });
      fireEvent.click(saveBtn);

      await waitFor(() => {
        expect(updateSpy).toHaveBeenCalled();
      });

      const patchSent = updateSpy.mock.calls[0][0];
      expect(patchSent).not.toHaveProperty('policy');
    });
  });

  describe('Cross-page effect on Overview gauges', () => {
    it('immediately reflects new gauge limit markers on Overview after saving thresholds', async () => {
      // 1. Render Settings and change disk threshold to 75
      const { unmount } = renderWithProviders(<SettingsPage />, source);

      const diskInput = await screen.findByLabelText(/disk use limit/i);
      const saveBtn = screen.getAllByRole('button', { name: /save changes/i })[0];

      fireEvent.change(diskInput, { target: { value: '75' } });
      fireEvent.click(saveBtn);

      await screen.findByText('Saved');
      unmount();

      // 2. Render Overview page (shares SWR cache)
      renderWithProviders(<RootPage />, source);

      // Disk gauge should have limit 75%
      const diskGauge = await screen.findByRole('meter', { name: /disk use/i });
      expect(diskGauge).toHaveAttribute('aria-valuemax', '100');
      // Limit tick mark should be at 75%
      const limitTicks = screen.getAllByTestId('limit-tick');
      const diskTick = limitTicks[limitTicks.length - 1]; // Disk is last gauge
      expect(diskTick).toHaveStyle({ left: '75%' });
    });
  });
});
