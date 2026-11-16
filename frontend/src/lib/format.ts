/**
 * Formatting utilities for Mendro Dashboard.
 * All timestamp inputs are in POSIX seconds.
 */

export function formatRelative(timestamp: number, now?: number): string {
  if (timestamp === 0) {
    return 'never';
  }

  const currentSeconds = now !== undefined ? now : Math.floor(Date.now() / 1000);
  const diff = currentSeconds - timestamp;

  if (diff < -5) {
    return 'in the future';
  }
  if (diff < 30) {
    return 'just now';
  }
  if (diff < 3600) {
    const mins = Math.floor(diff / 60);
    return mins <= 1 ? '1 minute ago' : `${mins} minutes ago`;
  }
  if (diff < 86400) {
    const hours = Math.floor(diff / 3600);
    return hours <= 1 ? '1 hour ago' : `${hours} hours ago`;
  }
  if (diff < 86400 * 2) {
    return 'yesterday';
  }

  const days = Math.floor(diff / 86400);
  return `${days} days ago`;
}

export function formatExact(timestamp: number, timeZone?: string): string {
  const date = new Date(timestamp * 1000);
  const options: Intl.DateTimeFormatOptions = {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  };
  if (timeZone) {
    options.timeZone = timeZone;
  }

  // Format parts to ensure consistent YYYY-MM-DD HH:mm:ss representation
  const formatter = new Intl.DateTimeFormat('en-CA', options); // en-CA uses ISO YYYY-MM-DD
  const formatted = formatter.format(date);
  return formatted.replace(',', '');
}

export function formatPercent(val: number): string {
  const rounded = Math.round(val);
  return `${rounded}%`;
}

export function formatDuration(seconds: number): string {
  if (seconds <= 0) {
    return '0s';
  }

  const totalSecs = Math.floor(seconds);
  const hours = Math.floor(totalSecs / 3600);
  const minutes = Math.floor((totalSecs % 3600) / 60);
  const secs = totalSecs % 60;

  if (hours > 0) {
    return `${hours}h ${minutes}m ${secs}s`;
  }
  if (minutes > 0) {
    return `${minutes}m ${secs}s`;
  }
  return `${secs}s`;
}

export function formatScore(score: number): string {
  return (score || 0).toFixed(2);
}

export function formatCountdown(
  nextRetryAt: number | null | undefined,
  now?: number
): string {
  if (nextRetryAt === null || nextRetryAt === undefined) {
    return 'any moment now';
  }

  const currentSeconds = now !== undefined ? now : Math.floor(Date.now() / 1000);
  const diff = Math.floor(nextRetryAt - currentSeconds);

  if (diff <= 0) {
    return 'any moment now';
  }

  if (diff < 60) {
    return diff === 1 ? 'in 1 second' : `in ${diff} seconds`;
  }

  if (diff < 3600) {
    const mins = Math.round(diff / 60);
    return mins <= 1 ? 'in 1 minute' : `in ${mins} minutes`;
  }

  const hours = Math.round(diff / 3600);
  return hours <= 1 ? 'in 1 hour' : `in ${hours} hours`;
}

