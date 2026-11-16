import { describe, it, expect } from 'vitest';
import {
  machineStatePill,
  silenceText,
  lastKnownText,
  openProblemsText,
  outcomePill,
  safetyCheckWord,
  PRIVACY_LINE,
} from '@/lib/remoteText';
import type { Verdict, RemoteIncidentSummary } from '@/lib/types';
import type { ComputedMachineState } from '@/lib/fleet';

describe('remoteText plain-language rules and mappings', () => {
  const plainLanguageCheck = (str: string) => {
    // No snake_case
    expect(str).not.toMatch(/[a-z]+_[a-z]+/);
    // No UPPER_CASE tokens (2 or more uppercase letters)
    expect(str).not.toMatch(/\b[A-Z]{2,}\b/);
  };

  describe('PRIVACY_LINE', () => {
    it('matches the exact specification', () => {
      expect(PRIVACY_LINE).toBe(
        'This view shows summaries only. Detailed readings and safety checks stay on each machine.'
      );
      plainLanguageCheck(PRIVACY_LINE);
    });
  });

  describe('machineStatePill', () => {
    it('maps healthy to approve variant and "Healthy"', () => {
      const pill = machineStatePill('healthy');
      expect(pill).toEqual({ state: 'approve', label: 'Healthy' });
      plainLanguageCheck(pill.label);
    });

    it('maps incident to in-progress variant and "Fixing a problem"', () => {
      const pill = machineStatePill('incident');
      expect(pill).toEqual({ state: 'in-progress', label: 'Fixing a problem' });
      plainLanguageCheck(pill.label);
    });

    it('maps attention to block variant and "Needs attention"', () => {
      const pill = machineStatePill('attention');
      expect(pill).toEqual({ state: 'block', label: 'Needs attention' });
      plainLanguageCheck(pill.label);
    });

    it('maps unreachable to not-run variant and "Not heard from"', () => {
      const pill = machineStatePill('unreachable');
      expect(pill).toEqual({ state: 'not-run', label: 'Not heard from' });
      plainLanguageCheck(pill.label);
    });
  });

  describe('silenceText', () => {
    it('formats silence text for 3 hours', () => {
      const text = silenceText(3 * 3600);
      expect(text).toBe(
        'Not heard from for 3 hours. The machine may be offline or switched off.'
      );
      plainLanguageCheck(text);
    });

    it('formats silence text for 1 hour', () => {
      const text = silenceText(3600);
      expect(text).toBe(
        'Not heard from for 1 hour. The machine may be offline or switched off.'
      );
      plainLanguageCheck(text);
    });

    it('formats silence text for minutes', () => {
      const text = silenceText(20 * 60);
      expect(text).toBe(
        'Not heard from for 20 minutes. The machine may be offline or switched off.'
      );
      plainLanguageCheck(text);
    });

    it('accepts string duration directly', () => {
      const text = silenceText('3 hours');
      expect(text).toBe(
        'Not heard from for 3 hours. The machine may be offline or switched off.'
      );
    });
  });

  describe('lastKnownText', () => {
    it('handles 0 open problems', () => {
      const text = lastKnownText(0);
      expect(text).toBe('Last known: no open problems.');
      plainLanguageCheck(text);
    });

    it('handles 1 open problem', () => {
      const text = lastKnownText(1);
      expect(text).toBe('Last known: 1 problem being fixed.');
      plainLanguageCheck(text);
    });

    it('handles multiple open problems', () => {
      const text = lastKnownText(2);
      expect(text).toBe('Last known: 2 problems being fixed.');
      plainLanguageCheck(text);
    });
  });

  describe('openProblemsText', () => {
    it('handles 0 open problems', () => {
      const text = openProblemsText(0);
      expect(text).toBe('No open problems');
      plainLanguageCheck(text);
    });

    it('handles 1 open problem', () => {
      const text = openProblemsText(1);
      expect(text).toBe('1 problem being fixed');
      plainLanguageCheck(text);
    });

    it('handles multiple open problems', () => {
      const text = openProblemsText(2);
      expect(text).toBe('2 problems being fixed');
      plainLanguageCheck(text);
    });
  });

  describe('outcomePill', () => {
    it('maps fixed to approve and "Fixed"', () => {
      const pill = outcomePill('fixed');
      expect(pill).toEqual({ state: 'approve', label: 'Fixed' });
      plainLanguageCheck(pill.label);
    });

    it('maps rolled_back to rolled-back and "Undone"', () => {
      const pill = outcomePill('rolled_back');
      expect(pill).toEqual({ state: 'rolled-back', label: 'Undone' });
      plainLanguageCheck(pill.label);
    });

    it('maps blocked to block and "Stopped"', () => {
      const pill = outcomePill('blocked');
      expect(pill).toEqual({ state: 'block', label: 'Stopped' });
      plainLanguageCheck(pill.label);
    });

    it('maps deferred to defer and "Held"', () => {
      const pill = outcomePill('deferred');
      expect(pill).toEqual({ state: 'defer', label: 'Held' });
      plainLanguageCheck(pill.label);
    });

    it('maps cleared to not-run and "Cleared"', () => {
      const pill = outcomePill('cleared');
      expect(pill).toEqual({ state: 'not-run', label: 'Cleared' });
      plainLanguageCheck(pill.label);
    });
  });

  describe('safetyCheckWord', () => {
    it('maps APPROVE to "Approved"', () => {
      expect(safetyCheckWord('APPROVE')).toBe('Approved');
      plainLanguageCheck(safetyCheckWord('APPROVE'));
    });

    it('maps BLOCK to "Stopped"', () => {
      expect(safetyCheckWord('BLOCK')).toBe('Stopped');
      plainLanguageCheck(safetyCheckWord('BLOCK'));
    });

    it('maps DEFER to "Held"', () => {
      expect(safetyCheckWord('DEFER')).toBe('Held');
      plainLanguageCheck(safetyCheckWord('DEFER'));
    });

    it('maps null or undefined to "None"', () => {
      expect(safetyCheckWord(null)).toBe('None');
      expect(safetyCheckWord(undefined)).toBe('None');
      plainLanguageCheck(safetyCheckWord(null));
    });
  });
});
