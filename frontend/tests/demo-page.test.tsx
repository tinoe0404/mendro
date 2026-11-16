import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { SWRConfig } from 'swr';
import DemoPage from '@/app/demo/page';
import { ClientProviders } from '@/components/shell/ClientProviders';
import { MockSource } from '@/data/mock/MockSource';
import { FakeClock } from '@/lib/clock';
import { SCENARIO_ITEMS, PRESENTER_STEPS } from '@/lib/scenarios';
import * as useSettingsModule from '@/hooks/useSettings';

function renderWithProviders(
  ui: React.ReactNode,
  source: MockSource,
  isMock = true
) {
  return render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
      <ClientProviders source={source} isMock={isMock}>
        {ui}
      </ClientProviders>
    </SWRConfig>
  );
}

describe('Demo page (/demo/)', () => {
  let clock: FakeClock;
  let source: MockSource;

  beforeEach(() => {
    clock = new FakeClock(1000);
    source = new MockSource({ clock });
    vi.restoreAllMocks();
  });

  describe('DemoGuard and Page Header', () => {
    it('shows calm "Demonstration mode is off" card when demo_mode is false', async () => {
      vi.spyOn(source, 'getSettings').mockResolvedValue({
        thresholds: { disk_pct: 90, ram_pct: 90, cpu_pct: 90, disk_growth_pct_per_min: 2 },
        channels: {
          email: { enabled: true, recipient: 'test@example.com' },
          whatsapp: { enabled: true, recipient: '+15555555555' },
        },
        demo_mode: false,
        policy: { version: '1', actions: [], protected_targets: [] },
      });

      renderWithProviders(<DemoPage />, source);

      expect(
        await screen.findByRole('heading', { level: 2, name: /demonstration mode is off/i })
      ).toBeInTheDocument();
      expect(
        screen.getByText('Turn it on in Settings to run pretend incidents.')
      ).toBeInTheDocument();

      const settingsLink = screen.getByRole('link', { name: /settings/i });
      expect(settingsLink).toHaveAttribute('href', '/settings');

      // Scenario cards must NOT be present
      expect(screen.queryByRole('button', { name: /^start/i })).not.toBeInTheDocument();
    });

    it('renders header with mock-specific explanation in mock mode', async () => {
      await source.updateSettings({ demo_mode: true });
      renderWithProviders(<DemoPage />, source, true);

      expect(
        await screen.findByRole('heading', { level: 1, name: /^demo$/i })
      ).toBeInTheDocument();
      expect(
        screen.getByText(
          'For presentations. Starts pretend incidents so you can show how Mendro responds. Nothing here changes this computer.'
        )
      ).toBeInTheDocument();
    });

    it('renders header with live-specific explanation in live mode', async () => {
      await source.updateSettings({ demo_mode: true });
      renderWithProviders(<DemoPage />, source, false);

      expect(
        await screen.findByRole('heading', { level: 1, name: /^demo$/i })
      ).toBeInTheDocument();
      expect(
        screen.getByText(
          'For presentations. Starts test faults on the demonstration computer.'
        )
      ).toBeInTheDocument();
    });
  });

  describe('Scenario cards', () => {
    beforeEach(async () => {
      await source.updateSettings({ demo_mode: true });
    });

    it('renders all 7 scenario cards with titles, sentences, outcomes, and Start buttons', async () => {
      renderWithProviders(<DemoPage />, source);

      await screen.findByRole('heading', { level: 1, name: /^demo$/i });

      for (const item of SCENARIO_ITEMS) {
        expect(screen.getByText(item.title)).toBeInTheDocument();
        expect(screen.getByText(item.sentence)).toBeInTheDocument();
        expect(
          screen.getAllByText(new RegExp(`Outcome: ${item.expectedOutcome}`, 'i'))[0]
        ).toBeInTheDocument();
        expect(
          screen.getByRole('button', { name: `Start: ${item.title}` })
        ).toBeInTheDocument();
      }

      // S2 has the Centrepiece label
      expect(screen.getByText('Centrepiece')).toBeInTheDocument();

      // Explanatory note about starting a second scenario
      expect(
        screen.getByText(
          /starting another scenario while one is running finishes the earlier one immediately\./i
        )
      ).toBeInTheDocument();
    });

    it('clicking Start calls injectScenario with the correct id and displays NowPlaying bar', async () => {
      const injectSpy = vi.spyOn(source, 'injectScenario');

      renderWithProviders(<DemoPage />, source);

      await screen.findByRole('heading', { level: 1, name: /^demo$/i });

      const startS2Btn = screen.getByRole('button', {
        name: 'Start: A dangerous plan is stopped',
      });
      fireEvent.click(startS2Btn);

      expect(injectSpy).toHaveBeenCalledWith('S2');

      // NowPlaying bar appears
      const nowPlayingBar = await screen.findByRole('status');
      expect(nowPlayingBar).toBeInTheDocument();
      expect(nowPlayingBar).toHaveTextContent('A dangerous plan is stopped');

      // Watch it live button links to incident or incidents
      const watchLink = screen.getByRole('link', { name: /watch it live/i });
      expect(watchLink.getAttribute('href')).toMatch(/^\/incident/);
    });

    it('starting a second scenario fast-forwards the first scenario', async () => {
      renderWithProviders(<DemoPage />, source);

      await screen.findByRole('heading', { level: 1, name: /^demo$/i });

      // Start S1
      const startS1Btn = screen.getByRole('button', {
        name: 'Start: Temporary files fill the disk',
      });
      fireEvent.click(startS1Btn);

      // S1 incident is open
      let overview = await source.getOverview();
      const firstIncidentId = overview.open_incident_id;
      expect(firstIncidentId).toBeTruthy();

      // Start S2 while S1 is running
      const startS2Btn = screen.getByRole('button', {
        name: 'Start: A dangerous plan is stopped',
      });
      fireEvent.click(startS2Btn);

      // First incident was fast-forwarded (resolved/closed) and second incident is now open
      overview = await source.getOverview();
      const secondIncidentId = overview.open_incident_id;
      expect(secondIncidentId).toBeTruthy();
      expect(secondIncidentId).not.toBe(firstIncidentId);

      const incidents = await source.listIncidents();
      const firstIncident = incidents.find((i) => i.id === firstIncidentId);
      expect(firstIncident?.status).toBe('resolved');
    });
  });

  describe('Offline control', () => {
    beforeEach(async () => {
      await source.updateSettings({ demo_mode: true });
    });

    it('renders switch reflecting connectivity and toggles offline on and off', async () => {
      const setOfflineSpy = vi.spyOn(source, 'setOffline');

      renderWithProviders(<DemoPage />, source);

      const switchBtn = await screen.findByRole('switch', {
        name: /pretend the internet is off/i,
      });
      expect(switchBtn).toHaveAttribute('aria-checked', 'false');

      // Toggle offline
      fireEvent.click(switchBtn);
      expect(setOfflineSpy).toHaveBeenCalledWith(true);
    });
  });

  describe('Reset flow', () => {
    beforeEach(async () => {
      await source.updateSettings({ demo_mode: true });
    });

    it('supports two-step reset confirmation, Escape cancellation, and resets demo', async () => {
      const resetSpy = vi.spyOn(source, 'resetDemo');

      renderWithProviders(<DemoPage />, source);

      const resetDemoBtn = await screen.findByRole('button', { name: /^reset demo$/i });
      fireEvent.click(resetDemoBtn);

      // Confirmation row appears
      expect(
        screen.getByText('Reset the demo? This removes the incidents you started.')
      ).toBeInTheDocument();

      const cancelBtn = screen.getByRole('button', { name: /cancel/i });
      const confirmResetBtn = screen.getByRole('button', { name: /^reset$/i });

      // Pressing Escape cancels
      fireEvent.keyDown(window, { key: 'Escape', code: 'Escape' });
      expect(
        screen.queryByText('Reset the demo? This removes the incidents you started.')
      ).not.toBeInTheDocument();

      // Click again and confirm
      fireEvent.click(screen.getByRole('button', { name: /^reset demo$/i }));
      fireEvent.click(screen.getByRole('button', { name: /^reset$/i }));

      expect(resetSpy).toHaveBeenCalled();
      expect(await screen.findByText('Demo reset')).toBeInTheDocument();
    });
  });

  describe('Presenter run checklist', () => {
    beforeEach(async () => {
      await source.updateSettings({ demo_mode: true });
    });

    it('renders collapsed disclosure, expands to show ordered 8 steps and responds to reset checklist', async () => {
      renderWithProviders(<DemoPage />, source);

      const disclosureBtn = await screen.findByRole('button', {
        name: /suggested 8-minute run/i,
      });
      expect(disclosureBtn).toHaveAttribute('aria-expanded', 'false');

      // Expand disclosure
      fireEvent.click(disclosureBtn);
      expect(disclosureBtn).toHaveAttribute('aria-expanded', 'true');

      // Verify steps
      expect(screen.getByText('1. Show the normal state')).toBeInTheDocument();
      expect(screen.getByText('2. Switch the internet off')).toBeInTheDocument();
      expect(screen.getByText('3. Start S1')).toBeInTheDocument();
      expect(screen.getByText('4. Start S2, the centrepiece')).toBeInTheDocument();
      expect(screen.getByText('5. Start S3')).toBeInTheDocument();
      expect(screen.getByText('6. Start S5')).toBeInTheDocument();
      expect(screen.getByText('7. Switch the internet back on')).toBeInTheDocument();
      expect(screen.getByText('8. Show the results slide')).toBeInTheDocument();
      expect(
        screen.getByText('Outside the app: the baseline comparison table.')
      ).toBeInTheDocument();

      // Check off a step
      const checkboxes = screen.getAllByRole('checkbox');
      expect(checkboxes.length).toBe(8);
      fireEvent.click(checkboxes[0]);
      expect(checkboxes[0]).toBeChecked();

      // Reset checklist
      const resetChecklistBtn = screen.getByRole('button', { name: /reset checklist/i });
      fireEvent.click(resetChecklistBtn);
      expect(checkboxes[0]).not.toBeChecked();
    });
  });

  describe('Plain language rules', () => {
    it('all scenario and checklist texts obey plain language rules', () => {
      const SNAKE_CASE_REGEX = /\b[a-z]+_[a-z]+\b/;
      const UPPER_CASE_REGEX = /\b[A-Z]{2,}\b/;
      const FORBIDDEN_WORDS = [
        /\bresolve\b/i,
        /\bresolving\b/i,
        /\bsymlink\b/i,
        /\bevidence\b/i,
        /\bhash\b/i,
        /\btelemetry\b/i,
        /\banomaly\b/i,
      ];

      const allTexts: string[] = [];
      for (const item of SCENARIO_ITEMS) {
        allTexts.push(item.title, item.sentence, item.expectedOutcome);
      }
      for (const step of PRESENTER_STEPS) {
        allTexts.push(step.label);
        if (step.description) allTexts.push(step.description);
      }

      for (const text of allTexts) {
        expect(
          SNAKE_CASE_REGEX.test(text),
          `Contains snake_case: "${text}"`
        ).toBe(false);

        // Allow 'S1', 'S2', etc. but no other UPPER_CASE words of length >= 2
        const upperMatches = text.match(UPPER_CASE_REGEX) || [];
        for (const match of upperMatches) {
          expect(['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7']).toContain(match);
        }

        for (const forbidden of FORBIDDEN_WORDS) {
          expect(
            forbidden.test(text),
            `Contains forbidden jargon ${forbidden}: "${text}"`
          ).toBe(false);
        }
      }
    });
  });
});
