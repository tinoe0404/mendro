import { describe, it, expect } from 'vitest';
import { incidentIdFor } from '@/lib/alerts';
import {
  getAlertStatusText,
  getAlertStatusPill,
  getChannelInfo,
  ALERT_STATUS_PILLS,
} from '@/lib/alertText';
import type { Incident, Notification } from '@/lib/types';

describe('alerts-lib', () => {
  describe('incidentIdFor', () => {
    const notif1: Notification = {
      id: 'notif-1',
      channel: 'email',
      status: 'sent',
      attempts: 1,
      next_retry_at: null,
      message: 'Test message',
      created_at: 1000,
      sent_at: 1000,
    };

    const notif2: Notification = {
      id: 'notif-2',
      channel: 'whatsapp',
      status: 'queued',
      attempts: 1,
      next_retry_at: 1030,
      message: 'Test message 2',
      created_at: 1000,
      sent_at: null,
    };

    const incidentA: Incident = {
      id: 'INC-0010',
      status: 'resolved',
      fault_type: 'disk_temp_files',
      opened_at: 900,
      closed_at: 1000,
      plans: [],
      decisions: [],
      execution: null,
      explanation: 'Resolved',
      notifications: [notif1],
      audit: [],
    };

    const incidentB: Incident = {
      id: 'INC-0020',
      status: 'open',
      fault_type: 'service_down',
      opened_at: 1000,
      closed_at: null,
      plans: [],
      decisions: [],
      execution: null,
      explanation: null,
      notifications: [notif2],
      audit: [],
    };

    it('finds incident ID when notification belongs to an incident', () => {
      expect(incidentIdFor('notif-1', [incidentA, incidentB])).toBe('INC-0010');
      expect(incidentIdFor('notif-2', [incidentA, incidentB])).toBe('INC-0020');
    });

    it('returns null when notification ID is not found', () => {
      expect(incidentIdFor('notif-missing', [incidentA, incidentB])).toBeNull();
      expect(incidentIdFor('notif-1', [])).toBeNull();
    });
  });

  describe('alertText', () => {
    it('formats sent status text with relative time', () => {
      const notif: Notification = {
        id: 'notif-1',
        channel: 'email',
        status: 'sent',
        attempts: 1,
        next_retry_at: null,
        message: 'Hello',
        created_at: 1000,
        sent_at: 900,
      };
      // At now = 1020, sent_at = 900 is 120s ago = 2 minutes ago
      expect(getAlertStatusText(notif, { isOffline: false, nowSec: 1020 })).toBe('Sent 2 minutes ago');
    });

    it('formats queued status text when online (with attempt number and countdown)', () => {
      const notifAttempt2: Notification = {
        id: 'notif-2',
        channel: 'email',
        status: 'queued',
        attempts: 2,
        next_retry_at: 1180,
        message: 'Hello',
        created_at: 1000,
        sent_at: null,
      };
      // now = 1000, next_retry = 1180 -> 180s = 3 minutes
      expect(getAlertStatusText(notifAttempt2, { isOffline: false, nowSec: 1000 })).toBe(
        'Waiting to send. Attempt 2. Next try in 3 minutes.'
      );

      const notifAttempt1: Notification = {
        id: 'notif-3',
        channel: 'whatsapp',
        status: 'queued',
        attempts: 1,
        next_retry_at: 1020,
        message: 'Hello',
        created_at: 1000,
        sent_at: null,
      };
      // now = 1000, next_retry = 1020 -> 20s
      expect(getAlertStatusText(notifAttempt1, { isOffline: false, nowSec: 1000 })).toBe(
        'Waiting to send. Next try in 20 seconds.'
      );
    });

    it('formats queued status text when offline', () => {
      const notif: Notification = {
        id: 'notif-2',
        channel: 'email',
        status: 'queued',
        attempts: 1,
        next_retry_at: 1030,
        message: 'Hello',
        created_at: 1000,
        sent_at: null,
      };
      expect(getAlertStatusText(notif, { isOffline: true, nowSec: 1000 })).toBe(
        'Waiting for the internet connection.'
      );
    });

    it('formats failed status text with attempts count', () => {
      const notif: Notification = {
        id: 'notif-fail',
        channel: 'email',
        status: 'failed',
        attempts: 5,
        next_retry_at: null,
        message: 'Hello',
        created_at: 1000,
        sent_at: null,
      };
      expect(getAlertStatusText(notif, { isOffline: false, nowSec: 1000 })).toBe(
        'Could not send after 5 attempts.'
      );
    });

    it('provides pill mapping adhering to specs', () => {
      expect(getAlertStatusPill('sent')).toEqual({ state: 'approve', label: 'Sent' });
      expect(getAlertStatusPill('queued')).toEqual({ state: 'defer', label: 'Waiting' });
      expect(getAlertStatusPill('failed')).toEqual({ state: 'block', label: 'Failed' });
    });

    it('provides channel info with labels "Email" and "WhatsApp"', () => {
      expect(getChannelInfo('email').name).toBe('Email');
      expect(getChannelInfo('whatsapp').name).toBe('WhatsApp');
    });

    it('passes plain-language rules (zero snake_case, zero UPPER_CASE, zero forbidden jargon)', () => {
      const forbiddenJargon = [/\bresolve\b/i, /\bsymlink\b/i, /\bevidence\b/i, /\bhash\b/i];
      const samples = [
        getAlertStatusText(
          { id: '1', channel: 'email', status: 'sent', attempts: 1, next_retry_at: null, message: '', created_at: 100, sent_at: 90 },
          { isOffline: false, nowSec: 100 }
        ),
        getAlertStatusText(
          { id: '2', channel: 'email', status: 'queued', attempts: 2, next_retry_at: 200, message: '', created_at: 100, sent_at: null },
          { isOffline: false, nowSec: 100 }
        ),
        getAlertStatusText(
          { id: '3', channel: 'email', status: 'queued', attempts: 1, next_retry_at: 200, message: '', created_at: 100, sent_at: null },
          { isOffline: true, nowSec: 100 }
        ),
        getAlertStatusText(
          { id: '4', channel: 'email', status: 'failed', attempts: 5, next_retry_at: null, message: '', created_at: 100, sent_at: null },
          { isOffline: false, nowSec: 100 }
        ),
        getChannelInfo('email').name,
        getChannelInfo('whatsapp').name,
      ];

      for (const s of samples) {
        expect(s).not.toMatch(/[a-z]+_[a-z]+/); // no snake_case
        expect(s).not.toMatch(/\b[A-Z]{2,}\b/); // no UPPER_CASE acronyms
        for (const pattern of forbiddenJargon) {
          expect(s).not.toMatch(pattern);
        }
      }
    });
  });
});
