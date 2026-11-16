import type { Incident } from './types';

/**
 * Finds the incident ID whose notifications contain the given notification ID.
 * The Notification model does not currently store an incident_id, so this is
 * resolved client-side across the incident collection.
 * (Note for backend API: add incident_id to Notification later).
 */
export function incidentIdFor(
  notificationId: string,
  incidents: Incident[]
): string | null {
  if (!incidents || incidents.length === 0) {
    return null;
  }

  for (const incident of incidents) {
    if (incident.notifications && incident.notifications.some((n) => n.id === notificationId)) {
      return incident.id;
    }
  }

  return null;
}
