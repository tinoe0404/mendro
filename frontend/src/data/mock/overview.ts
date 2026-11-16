import type { Overview, ScoredSample } from '@/lib/types';
import { Mulberry32 } from './prng';

export function generateMockOverview(now: number, seed: number = 42): Overview {
  const prng = new Mulberry32(seed);
  const sampleCount = 240; // 2 hours at 30s interval
  const intervalSeconds = 30;
  const startTime = now - sampleCount * intervalSeconds;

  const series: ScoredSample[] = [];

  let baseCpu = 15;
  let baseRam = 42;
  let baseDisk = 64;

  for (let i = 0; i < sampleCount; i++) {
    const timestamp = startTime + (i + 1) * intervalSeconds;

    // Small random walk staying well under thresholds
    baseCpu = Math.max(8, Math.min(38, baseCpu + (prng.next() - 0.5) * 4));
    baseRam = Math.max(35, Math.min(55, baseRam + (prng.next() - 0.5) * 1.5));
    baseDisk = Math.max(62, Math.min(68, baseDisk + (prng.next() - 0.5) * 0.2));

    const anomaly = 0.05 + prng.next() * 0.12; // Normal range ~0.05 - 0.17 (< 0.3 lower threshold)

    series.push({
      timestamp,
      cpu_pct: Math.round(baseCpu * 10) / 10,
      ram_pct: Math.round(baseRam * 10) / 10,
      disk_pct: Math.round(baseDisk * 10) / 10,
      disk_growth_pct_per_min: Math.round((prng.next() * 0.2) * 100) / 100,
      net_kbps: Math.round(120 + prng.next() * 350),
      during_incident: false,
      llm_running: false,
      anomaly_score: Math.round(anomaly * 1000) / 1000,
    });
  }

  const latest = series[series.length - 1];

  return {
    machine_name: 'Front counter PC',
    health: 'healthy',
    connectivity: 'online',
    queued_alerts: 0,
    latest,
    series,
    thresholds: {
      lower: 0.3,
      upper: 0.7,
    },
    open_incident_id: null,
    policy_version: '1',
  };
}

export const MOCK_OVERVIEW: Overview = generateMockOverview(1700000000, 42);
