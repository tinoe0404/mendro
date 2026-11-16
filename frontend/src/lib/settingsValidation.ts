export interface ThresholdsDraft {
  disk_pct: string | number;
  ram_pct: string | number;
  cpu_pct: string | number;
  disk_growth_pct_per_min: string | number;
}

export type ThresholdErrors = Record<keyof ThresholdsDraft, string | null>;

/**
 * Validates threshold limits:
 * - disk_pct, ram_pct, cpu_pct must be whole numbers from 50 to 99.
 * - disk_growth_pct_per_min must be a number from 0.5 to 20 with at most one decimal.
 */
export function validateThresholds(draft: ThresholdsDraft): ThresholdErrors {
  const errors: ThresholdErrors = {
    disk_pct: null,
    ram_pct: null,
    cpu_pct: null,
    disk_growth_pct_per_min: null,
  };

  const percentKeys: (keyof Pick<ThresholdsDraft, 'disk_pct' | 'ram_pct' | 'cpu_pct'>)[] = [
    'disk_pct',
    'ram_pct',
    'cpu_pct',
  ];

  for (const key of percentKeys) {
    const raw = String(draft[key]).trim();
    if (!raw || !/^\d+$/.test(raw)) {
      errors[key] = 'Choose a whole number between 50 and 99.';
      continue;
    }
    const val = Number(raw);
    if (val < 50 || val > 99) {
      errors[key] = 'Choose a whole number between 50 and 99.';
    }
  }

  // Growth validation: 0.5 to 20 with at most 1 decimal
  const growthRaw = String(draft.disk_growth_pct_per_min).trim();
  const growthPattern = /^\d+(\.\d)?$/;
  if (!growthRaw || !growthPattern.test(growthRaw)) {
    errors.disk_growth_pct_per_min =
      'Choose a number between 0.5 and 20 with at most one decimal.';
  } else {
    const growthVal = parseFloat(growthRaw);
    if (growthVal < 0.5 || growthVal > 20) {
      errors.disk_growth_pct_per_min =
        'Choose a number between 0.5 and 20 with at most one decimal.';
    }
  }

  return errors;
}

/**
 * Validates alert channel recipients:
 * - email: simple pattern check.
 * - whatsapp: plus sign followed by 8 to 15 digits.
 */
export function validateRecipient(
  recipient: string,
  channel: 'email' | 'whatsapp'
): string | null {
  const trimmed = recipient.trim();

  if (channel === 'email') {
    // Simple email pattern
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!trimmed || !emailRegex.test(trimmed)) {
      return 'Enter a valid email address.';
    }
    return null;
  }

  if (channel === 'whatsapp') {
    // Plus sign followed by 8 to 15 digits
    const whatsappRegex = /^\+[0-9]{8,15}$/;
    if (!trimmed || !whatsappRegex.test(trimmed)) {
      return 'Enter a plus sign followed by 8 to 15 digits.';
    }
    return null;
  }

  return null;
}

/**
 * Masks recipient for secure on-screen display in monospace.
 * e.g. owner@example.com -> o***r@example.com
 * e.g. +15551234567 -> +1555****567
 */
export function maskRecipient(
  recipient: string,
  channel: 'email' | 'whatsapp'
): string {
  if (!recipient) return '';

  if (channel === 'email') {
    const atIndex = recipient.indexOf('@');
    if (atIndex <= 0) return recipient;
    const local = recipient.slice(0, atIndex);
    const domain = recipient.slice(atIndex);
    if (local.length <= 2) {
      return `${local[0]}*${domain}`;
    }
    return `${local[0]}***${local[local.length - 1]}${domain}`;
  }

  if (channel === 'whatsapp') {
    if (recipient.length <= 6) return recipient;
    const prefix = recipient.slice(0, Math.min(5, recipient.length - 3));
    const suffix = recipient.slice(-3);
    return `${prefix}****${suffix}`;
  }

  return recipient;
}
