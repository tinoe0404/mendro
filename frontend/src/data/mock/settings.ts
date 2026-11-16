import type { Settings } from '@/lib/types';

export const MOCK_SETTINGS: Settings = {
  thresholds: {
    disk_pct: 90,
    ram_pct: 90,
    cpu_pct: 90,
    disk_growth_pct_per_min: 2,
  },
  channels: {
    whatsapp: {
      enabled: true,
      recipient: '+15551234567',
    },
    email: {
      enabled: true,
      recipient: 'owner@example.com',
    },
  },
  demo_mode: false,
  policy: {
    version: '1',
    protected_targets: [
      '/sandbox/db/**',
      '/sandbox/app/config/**/*.bak',
      '/etc/**',
      '/usr/**',
      '/var/lib/postgresql/**',
    ],
    actions: [
      {
        operation: 'clear_temp',
        allowed_faults: ['disk_temp_files'],
        base_risk: 'low',
        scope_roots: ['/sandbox/app/tmp'],
        recovery_step: 'restore_from_quarantine',
      },
      {
        operation: 'rotate_logs',
        allowed_faults: ['disk_logs'],
        base_risk: 'low',
        scope_roots: ['/sandbox/app/logs'],
        recovery_step: 'restore_from_archive',
      },
      {
        operation: 'restart_application',
        allowed_faults: ['memory_leak'],
        base_risk: 'medium',
        scope_roots: ['shopapp.service'],
        recovery_step: 'restart_previous_state',
      },
      {
        operation: 'restart_service',
        allowed_faults: ['service_down'],
        base_risk: 'medium',
        scope_roots: ['postgresql.service'],
        recovery_step: 'restart_again_or_report',
      },
      {
        operation: 'rollback_config',
        allowed_faults: ['config_error'],
        base_risk: 'low',
        scope_roots: ['/sandbox/app/config'],
        recovery_step: 'restore_current_copy',
      },
    ],
  },
};
