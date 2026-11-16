export interface EvidenceLabelResult {
  label: string;
  isFallback: boolean;
}

export const EVIDENCE_NAMES: Record<string, string> = {
  // Telemetry keys
  'telemetry.disk_pct': 'Disk use',
  'telemetry.ram_pct': 'Memory use',
  'telemetry.cpu_pct': 'Processor use',
  'telemetry.service_state': 'Whether the service is running',
  'telemetry.sample': 'Recent computer readings',
  disk_pct: 'Disk use',
  ram_pct: 'Memory use',
  cpu_pct: 'Processor use',
  service_state: 'Whether the service is running',

  // Plan keys
  'plan.operation': 'What action to run',
  'plan.target': 'Where the file or folder really is',
  operation: 'What action to run',
  target: 'Where the file or folder really is',
  target_path: 'Where the file or folder really is',

  // Policy & recovery keys
  'policy.actions': 'Allowed actions for this problem',
  'policy.scope_roots': 'Allowed folders for this action',
  'policy.base_risk': 'Base risk rating',
  'policy.recovery_step': 'Reversal procedure',
  'policy.protected_targets': 'The list of protected files',
  'policy.safety_rule': "Mendro's rule list",
  protected_targets: 'The list of protected files',
  backup_info: 'Whether a backup exists',
  policy: "Mendro's rule list",
};

export function getEvidenceLabel(key: string): EvidenceLabelResult {
  const label = EVIDENCE_NAMES[key];
  if (label) {
    return { label, isFallback: false };
  }
  return { label: key, isFallback: true };
}
