import React from 'react';
import { Mail, MessageCircle } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { formatRelative } from '@/lib/format';
import type { Notification } from '@/lib/types';

export interface NotificationsCardProps {
  notifications: Notification[];
  nowSec?: number;
  className?: string;
}

function formatNotificationStatus(notif: Notification, nowSec?: number): string {
  switch (notif.status) {
    case 'sent': {
      const time = notif.sent_at ?? notif.created_at;
      return `Sent ${formatRelative(time, nowSec)}`;
    }
    case 'queued': {
      if (notif.attempts > 0 && notif.next_retry_at) {
        const diffMins = Math.max(1, Math.round((notif.next_retry_at - (nowSec ?? Date.now() / 1000)) / 60));
        return `Waiting to send. Attempt ${notif.attempts}, next try in ${diffMins} minutes`;
      }
      return 'Waiting to send';
    }
    case 'failed':
      return 'Failed to send';
    default:
      return notif.status;
  }
}

export const NotificationsCard: React.FC<NotificationsCardProps> = ({
  notifications,
  nowSec,
  className = '',
}) => {
  const hasNotifications = notifications && notifications.length > 0;

  return (
    <Card className={className}>
      <h3 className="text-section font-semibold text-fg tracking-[-0.01em] mb-4">
        Notifications
      </h3>

      {!hasNotifications ? (
        <p className="text-body text-muted">No alerts were sent for this incident.</p>
      ) : (
        <ul className="divide-y divide-border">
          {notifications.map((notif) => {
            const isWhatsApp = notif.channel === 'whatsapp';
            const Icon = isWhatsApp ? MessageCircle : Mail;
            const channelName = isWhatsApp ? 'WhatsApp' : 'Email';
            const statusText = formatNotificationStatus(notif, nowSec);

            return (
              <li key={notif.id} className="py-3 first:pt-0 last:pb-0">
                <div className="flex items-center gap-2 mb-1">
                  <Icon className="w-4 h-4 text-fg shrink-0" strokeWidth={1.5} />
                  <span className="text-body font-medium text-fg">{channelName}</span>
                  <span className="text-border" aria-hidden="true">·</span>
                  <span className="text-caption text-muted">{statusText}</span>
                </div>
                <p className="text-body text-muted break-words text-sm pl-6">
                  {notif.message}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
};
