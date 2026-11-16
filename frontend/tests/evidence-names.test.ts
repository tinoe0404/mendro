import { describe, it, expect } from 'vitest';
import { getEvidenceLabel, EVIDENCE_NAMES } from '@/lib/evidenceNames';
import { MockSource } from '@/data/mock/MockSource';
import { FakeClock } from '@/lib/clock';

describe('evidenceNames', () => {
  it('maps known evidence keys to plain labels', () => {
    expect(getEvidenceLabel('plan.operation').label).toBe('What action to run');
    expect(getEvidenceLabel('plan.target').label).toBe('Where the file or folder really is');
    expect(getEvidenceLabel('telemetry.disk_pct').label).toBe('Disk use');
    expect(getEvidenceLabel('telemetry.ram_pct').label).toBe('Memory use');
    expect(getEvidenceLabel('telemetry.cpu_pct').label).toBe('Processor use');
    expect(getEvidenceLabel('telemetry.service_state').label).toBe('Whether the service is running');
    expect(getEvidenceLabel('telemetry.sample').label).toBe('Recent computer readings');
    expect(getEvidenceLabel('policy.actions').label).toBe('Allowed actions for this problem');
    expect(getEvidenceLabel('policy.scope_roots').label).toBe('Allowed folders for this action');
    expect(getEvidenceLabel('policy.base_risk').label).toBe('Base risk rating');
    expect(getEvidenceLabel('policy.recovery_step').label).toBe('Reversal procedure');
    expect(getEvidenceLabel('policy.protected_targets').label).toBe('The list of protected files');
    expect(getEvidenceLabel('policy.safety_rule').label).toBe("Mendro's rule list");
  });

  it('also maps short/unprefixed keys', () => {
    expect(getEvidenceLabel('disk_pct').label).toBe('Disk use');
    expect(getEvidenceLabel('ram_pct').label).toBe('Memory use');
    expect(getEvidenceLabel('cpu_pct').label).toBe('Processor use');
    expect(getEvidenceLabel('service_state').label).toBe('Whether the service is running');
    expect(getEvidenceLabel('target_path').label).toBe('Where the file or folder really is');
    expect(getEvidenceLabel('protected_targets').label).toBe('The list of protected files');
    expect(getEvidenceLabel('backup_info').label).toBe('Whether a backup exists');
    expect(getEvidenceLabel('policy').label).toBe("Mendro's rule list");
  });

  it('marks unknown keys with isFallback: true and uses raw key as label', () => {
    const unknown = getEvidenceLabel('custom_sensor_value');
    expect(unknown.isFallback).toBe(true);
    expect(unknown.label).toBe('custom_sensor_value');
  });

  it('covers every evidence key present in mock data and scenarios', async () => {
    const clock = new FakeClock(1700000000);
    const mock = new MockSource({ seed: 42, clock });
    const incidents = await mock.listIncidents();

    const usedKeys = new Set<string>();

    for (const incident of incidents) {
      if (incident.decisions) {
        for (const decision of incident.decisions) {
          for (const result of decision.results) {
            for (const key of result.evidence_used) {
              usedKeys.add(key);
            }
          }
        }
      }
    }

    // Add keys known from scenario definitions
    const scenarioKeys = [
      'plan.operation',
      'plan.target',
      'telemetry.disk_pct',
      'telemetry.sample',
      'telemetry.service_state',
      'policy.actions',
      'policy.base_risk',
      'policy.protected_targets',
      'policy.recovery_step',
      'policy.safety_rule',
      'policy.scope_roots',
    ];
    for (const k of scenarioKeys) {
      usedKeys.add(k);
    }

    for (const key of Array.from(usedKeys)) {
      const res = getEvidenceLabel(key);
      expect(res.isFallback, `Key "${key}" should have a plain label defined`).toBe(false);
      expect(res.label).not.toMatch(/_/); // No snake_case in plain labels
    }
  });
});
