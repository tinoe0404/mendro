import type { Operation } from './types';

export const RECOVERY_STEP_TEXT: Record<string, string> = {
  restore_from_quarantine: 'Moves the files back from quarantine.',
  restore_from_archive: 'Restores the logs from the archive.',
  restart_previous_state: 'Starts the application again.',
  restart_again_or_report: 'Tries again, or tells you.',
  restore_current_copy: 'Puts the current settings back.',
};

export const OPERATION_DESCRIPTIONS: Record<Operation, string> = {
  clear_temp: 'Deletes temporary files that are no longer needed.',
  rotate_logs: 'Archives older logs to free up disk space.',
  restart_application: 'Stops and starts the application to clear memory.',
  restart_service: 'Restarts a stopped background service.',
  rollback_config: 'Restores the previous configuration file.',
};

/**
 * Returns plain-language recovery step description, falling back to raw key.
 */
export function getRecoveryStepText(recoveryStep: string): string {
  return RECOVERY_STEP_TEXT[recoveryStep] || recoveryStep;
}

/**
 * Returns plain-language one-sentence operation description, falling back to raw key.
 */
export function getOperationDescription(operation: Operation): string {
  return OPERATION_DESCRIPTIONS[operation] || operation;
}

/**
 * Maps known protected target path patterns to plain-language labels.
 */
export function getProtectedTargetLabel(pattern: string): string {
  const normalized = pattern.toLowerCase();

  if (normalized.includes('/db/') || normalized.includes('postgresql')) {
    return 'Database data';
  }

  if (normalized.includes('.bak') || normalized.includes('backup')) {
    return 'Configuration backups';
  }

  if (
    normalized.startsWith('/etc/') ||
    normalized.startsWith('/usr/') ||
    normalized.startsWith('/var/')
  ) {
    return 'System folders';
  }

  return 'Protected location';
}
