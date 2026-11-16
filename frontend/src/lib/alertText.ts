import React from 'react';
import { Mail, MessageCircle, type LucideIcon } from 'lucide-react';
import type { Notification } from './types';
import type { StatusPillState } from '@/components/ui/StatusPill';
import { formatRelative, formatCountdown } from './format';

export type NotificationChannel = Notification['channel'];
export type NotificationStatus = Notification['status'];

export interface AlertStatusPillConfig {
  state: StatusPillState;
  label: string;
}

export const ALERT_STATUS_PILLS: Record<NotificationStatus, AlertStatusPillConfig> = {
  sent: { state: 'approve', label: 'Sent' },
  queued: { state: 'defer', label: 'Waiting' },
  failed: { state: 'block', label: 'Failed' },
};

export function getAlertStatusPill(status: NotificationStatus): AlertStatusPillConfig {
  return ALERT_STATUS_PILLS[status] ?? { state: 'defer', label: 'Waiting' };
}

export interface AlertTextOptions {
  isOffline: boolean;
  nowSec?: number;
}

export function getAlertStatusText(
  notification: Notification,
  options: AlertTextOptions
): string {
  const { isOffline, nowSec } = options;

  if (notification.status === 'sent') {
    const timestamp = notification.sent_at ?? notification.created_at;
    const rel = formatRelative(timestamp, nowSec);
    return `Sent ${rel}`;
  }

  if (notification.status === 'queued') {
    if (isOffline) {
      return 'Waiting for the internet connection.';
    }

    const countdown = formatCountdown(notification.next_retry_at, nowSec);
    if (notification.attempts && notification.attempts > 1) {
      return `Waiting to send. Attempt ${notification.attempts}. Next try ${countdown}.`;
    }
    return `Waiting to send. Next try ${countdown}.`;
  }

  if (notification.status === 'failed') {
    const count = notification.attempts || 1;
    return count === 1
      ? 'Could not send after 1 attempt.'
      : `Could not send after ${count} attempts.`;
  }

  return '';
}

export interface ChannelInfo {
  name: string;
  icon: LucideIcon;
}

export const CHANNEL_INFO: Record<NotificationChannel, ChannelInfo> = {
  email: {
    name: 'Email',
    icon: Mail,
  },
  whatsapp: {
    name: 'WhatsApp',
    icon: MessageCircle,
  },
};

export function getChannelInfo(channel: NotificationChannel): ChannelInfo {
  return CHANNEL_INFO[channel] ?? { name: channel, icon: Mail };
}
