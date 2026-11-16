import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useDemoTones } from '@/hooks/useDemoTones';
import { WebAudioPlayer, type AudioPlayer } from '@/lib/audio';
import * as useSettingsModule from '@/hooks/useSettings';
import * as useOverviewModule from '@/hooks/useOverview';
import * as useIncidentModule from '@/hooks/useIncident';

class FakeAudioPlayer implements AudioPlayer {
  singleTones = 0;
  doubleTones = 0;
  resumed = false;

  playSingleTone(): void {
    this.singleTones += 1;
  }

  playDoubleTone(): void {
    this.doubleTones += 1;
  }

  resume(): void {
    this.resumed = true;
  }
}

describe('Demo tones and useDemoTones', () => {
  let player: FakeAudioPlayer;

  beforeEach(() => {
    player = new FakeAudioPlayer();
    vi.restoreAllMocks();
  });

  it('plays no tones when demo_mode is false', () => {
    vi.spyOn(useSettingsModule, 'useSettings').mockReturnValue({
      data: { demo_mode: false } as any,
      error: undefined,
      isLoading: false,
      mutate: vi.fn(),
    });

    vi.spyOn(useOverviewModule, 'useOverview').mockReturnValue({
      data: { open_incident_id: 'INC-0001' } as any,
      error: undefined,
      isLoading: false,
      mutate: vi.fn(),
    });

    vi.spyOn(useIncidentModule, 'useIncident').mockReturnValue({
      data: { id: 'INC-0001', status: 'planning' } as any,
      error: undefined,
      isLoading: false,
      mutate: vi.fn(),
    });

    renderHook(() => useDemoTones(player));

    expect(player.singleTones).toBe(0);
    expect(player.doubleTones).toBe(0);
  });

  it('plays single tone when an incident opens and double tone when status becomes planning', () => {
    let mockOverview: any = { open_incident_id: null };
    let mockIncident: any = null;

    vi.spyOn(useSettingsModule, 'useSettings').mockReturnValue({
      data: { demo_mode: true } as any,
      error: undefined,
      isLoading: false,
      mutate: vi.fn(),
    });

    vi.spyOn(useOverviewModule, 'useOverview').mockImplementation(() => ({
      data: mockOverview,
      error: undefined,
      isLoading: false,
      mutate: vi.fn(),
    }));

    vi.spyOn(useIncidentModule, 'useIncident').mockImplementation(() => ({
      data: mockIncident,
      error: undefined,
      isLoading: false,
      mutate: vi.fn(),
    }));

    const { rerender } = renderHook(() => useDemoTones(player));

    expect(player.singleTones).toBe(0);
    expect(player.doubleTones).toBe(0);

    // 1. Incident opens with status 'open'
    act(() => {
      mockOverview = { open_incident_id: 'INC-0001' };
      mockIncident = { id: 'INC-0001', status: 'open' };
      rerender();
    });

    expect(player.singleTones).toBe(1);
    expect(player.doubleTones).toBe(0);

    // 2. Subsequent poll: same incident still 'open' (must not repeat tone)
    act(() => {
      rerender();
    });
    expect(player.singleTones).toBe(1);
    expect(player.doubleTones).toBe(0);

    // 3. Incident advances to 'planning' (plays double tone once)
    act(() => {
      mockIncident = { id: 'INC-0001', status: 'planning' };
      rerender();
    });

    expect(player.singleTones).toBe(1);
    expect(player.doubleTones).toBe(1);

    // 4. Subsequent poll: same incident still 'planning' (must not repeat)
    act(() => {
      rerender();
    });
    expect(player.singleTones).toBe(1);
    expect(player.doubleTones).toBe(1);

    // 5. Subsequent phases (verifying, executing, resolved): must not repeat
    act(() => {
      mockIncident = { id: 'INC-0001', status: 'verifying' };
      rerender();
      mockIncident = { id: 'INC-0001', status: 'executing' };
      rerender();
      mockIncident = { id: 'INC-0001', status: 'resolved' };
      mockOverview = { open_incident_id: null };
      rerender();
    });

    expect(player.singleTones).toBe(1);
    expect(player.doubleTones).toBe(1);
  });

  it('WebAudioPlayer does not crash when AudioContext is unavailable', () => {
    const originalAudioContext = window.AudioContext;
    try {
      // @ts-expect-error test unavailable AudioContext
      delete window.AudioContext;
      const webPlayer = new WebAudioPlayer();
      expect(() => webPlayer.playSingleTone()).not.toThrow();
      expect(() => webPlayer.playDoubleTone()).not.toThrow();
      expect(() => webPlayer.resume()).not.toThrow();
    } finally {
      window.AudioContext = originalAudioContext;
    }
  });
});
