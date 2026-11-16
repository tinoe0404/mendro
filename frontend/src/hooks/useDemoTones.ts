'use client';

import { useEffect, useRef } from 'react';
import { useSettings } from './useSettings';
import { useOverview } from './useOverview';
import { useIncident } from './useIncident';
import { defaultAudioPlayer, type AudioPlayer } from '@/lib/audio';

export function useDemoTones(injectedPlayer?: AudioPlayer) {
  const player = injectedPlayer || defaultAudioPlayer;

  const { data: settings } = useSettings();
  const { data: overview } = useOverview();

  const openIncidentId = overview?.open_incident_id ?? null;
  const { data: incident } = useIncident(openIncidentId || '');

  // Track incidents where tones were already played so we never repeat
  const playedOpenTonesRef = useRef<Set<string>>(new Set());
  const playedPlanningTonesRef = useRef<Set<string>>(new Set());
  const prevIncidentIdRef = useRef<string | null>(null);

  useEffect(() => {
    if (!settings?.demo_mode) {
      prevIncidentIdRef.current = openIncidentId;
      return;
    }

    // 1. Play single tone when overview.open_incident_id changes from null to an id
    if (openIncidentId && prevIncidentIdRef.current === null) {
      if (!playedOpenTonesRef.current.has(openIncidentId)) {
        playedOpenTonesRef.current.add(openIncidentId);
        player.playSingleTone();
      }
    }
    prevIncidentIdRef.current = openIncidentId;

    // 2. Play double tone the first time that incident's status becomes 'planning'
    if (openIncidentId && incident && incident.id === openIncidentId) {
      if (incident.status === 'planning') {
        if (!playedPlanningTonesRef.current.has(openIncidentId)) {
          playedPlanningTonesRef.current.add(openIncidentId);
          player.playDoubleTone();
        }
      }
    }
  }, [settings?.demo_mode, openIncidentId, incident, player]);
}
