import { describe, it, expect, beforeEach } from 'vitest';
import { MockSource } from '@/data/mock/MockSource';
import { DataError } from '@/data/source';
import { maskRecipient } from '@/lib/settingsValidation';

describe('MockSource settings management', () => {
  let source: MockSource;

  beforeEach(() => {
    source = new MockSource();
  });

  it('ignores any policy field in updateSettings patch (read-only policy guarantee)', async () => {
    const initialSettings = await source.getSettings();
    const initialPolicyVersion = initialSettings.policy.version;
    const initialActionCount = initialSettings.policy.actions.length;

    // Attempt to tamper with the policy via updateSettings patch
    const patch = {
      policy: {
        version: '999',
        actions: [],
        protected_targets: ['/pwned/**'],
      },
      thresholds: {
        disk_pct: 75,
      },
    } as any;

    const updated = await source.updateSettings(patch);

    // Stored policy must remain unchanged
    expect(updated.policy.version).toBe(initialPolicyVersion);
    expect(updated.policy.actions.length).toBe(initialActionCount);
    expect(updated.policy.protected_targets).toEqual(initialSettings.policy.protected_targets);

    const reFetched = await source.getSettings();
    expect(reFetched.policy.version).toBe(initialPolicyVersion);
    expect(reFetched.policy.actions.length).toBe(initialActionCount);
  });

  it('deep-merges thresholds and preserves untouched threshold fields', async () => {
    const original = await source.getSettings();
    expect(original.thresholds.ram_pct).toBe(90);

    const updated = await source.updateSettings({
      thresholds: {
        disk_pct: 65,
      } as any,
    });

    expect(updated.thresholds.disk_pct).toBe(65);
    expect(updated.thresholds.ram_pct).toBe(90);
    expect(updated.thresholds.cpu_pct).toBe(original.thresholds.cpu_pct);
    expect(updated.thresholds.disk_growth_pct_per_min).toBe(
      original.thresholds.disk_growth_pct_per_min
    );
  });

  it('throws DataError(invalid) when invalid threshold values are provided', async () => {
    await expect(
      source.updateSettings({
        thresholds: {
          disk_pct: 40, // Below 50
        } as any,
      })
    ).rejects.toThrow(DataError);

    await expect(
      source.updateSettings({
        thresholds: {
          ram_pct: 105, // Above 99
        } as any,
      })
    ).rejects.toThrow(DataError);

    await expect(
      source.updateSettings({
        thresholds: {
          cpu_pct: 80.5, // Not whole number
        } as any,
      })
    ).rejects.toThrow(DataError);

    await expect(
      source.updateSettings({
        thresholds: {
          disk_growth_pct_per_min: 0.1, // Below 0.5
        } as any,
      })
    ).rejects.toThrow(DataError);

    await expect(
      source.updateSettings({
        thresholds: {
          disk_growth_pct_per_min: 25, // Above 20
        } as any,
      })
    ).rejects.toThrow(DataError);
  });

  it('deep-merges channels and preserves untouched channel properties', async () => {
    const original = await source.getSettings();

    const updated = await source.updateSettings({
      channels: {
        whatsapp: {
          enabled: false,
          recipient: original.channels.whatsapp.recipient,
        },
      } as any,
    });

    expect(updated.channels.whatsapp.enabled).toBe(false);
    expect(updated.channels.email.enabled).toBe(original.channels.email.enabled);
  });

  it('treats echoed masked recipient as unchanged and preserves the real stored recipient', async () => {
    const initial = await source.getSettings();
    const maskedEmail = initial.channels.email.recipient;

    // Send the masked email back unchanged, but toggle enabled
    await source.updateSettings({
      channels: {
        email: {
          enabled: false,
          recipient: maskedEmail,
        },
      } as any,
    });

    // Real recipient is still preserved
    expect(source.getRealRecipient('email')).toBe('owner@example.com');

    // Now update with a genuinely new recipient
    await source.updateSettings({
      channels: {
        email: {
          enabled: true,
          recipient: 'newengineer@shop.com',
        },
      } as any,
    });

    expect(source.getRealRecipient('email')).toBe('newengineer@shop.com');
    const freshSettings = await source.getSettings();
    expect(freshSettings.channels.email.recipient).toBe(
      maskRecipient('newengineer@shop.com', 'email')
    );
  });
});
