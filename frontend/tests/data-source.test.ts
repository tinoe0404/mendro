import { describe, it, expect } from 'vitest';
import { DataError } from '@/data/source';
import { LocalAgentSource } from '@/data/live/LocalAgentSource';
import { RelaySource } from '@/data/live/RelaySource';
import { MockSource } from '@/data/mock/MockSource';
import { createDefaultSource, POLLING_INTERVALS } from '@/data/provider';

describe('DataError', () => {
  it('instantiates with kind and message', () => {
    const notImpl = new DataError('not_implemented', 'Not implemented yet');
    expect(notImpl.kind).toBe('not_implemented');
    expect(notImpl.message).toBe('Not implemented yet');
    expect(notImpl).toBeInstanceOf(Error);

    const netErr = new DataError('network', 'Failed to reach agent');
    expect(netErr.kind).toBe('network');

    const notFound = new DataError('not_found', 'Resource missing');
    expect(notFound.kind).toBe('not_found');
  });
});

describe('LocalAgentSource stub', () => {
  const source = new LocalAgentSource();

  it('throws not_implemented DataError for all methods', async () => {
    await expect(source.getOverview()).rejects.toThrow(DataError);
    await expect(source.listIncidents()).rejects.toThrow(DataError);
    await expect(source.getIncident('inc-1')).rejects.toThrow(DataError);
    await expect(source.listAlerts()).rejects.toThrow(DataError);
    await expect(source.getSettings()).rejects.toThrow(DataError);
    await expect(source.updateSettings({})).rejects.toThrow(DataError);
    await expect(source.injectScenario('S1')).rejects.toThrow(DataError);
    await expect(source.setOffline(true)).rejects.toThrow(DataError);
    await expect(source.resetDemo()).rejects.toThrow(DataError);
    await expect(source.listMachines()).rejects.toThrow(DataError);
    await expect(source.getMachine('m-1')).rejects.toThrow(DataError);
    await expect(source.getIncidentCounts()).rejects.toThrow(DataError);
  });
});

describe('RelaySource stub', () => {
  const source = new RelaySource();

  it('throws not_implemented DataError for all methods', async () => {
    await expect(source.getOverview()).rejects.toThrow(DataError);
    await expect(source.resetDemo()).rejects.toThrow(DataError);
    await expect(source.listMachines()).rejects.toThrow(DataError);
    await expect(source.getMachine('m-1')).rejects.toThrow(DataError);
    await expect(source.getIncidentCounts()).rejects.toThrow(DataError);
  });
});

describe('DataProvider and defaults', () => {
  it('exposes defined polling intervals', () => {
    expect(POLLING_INTERVALS.overview).toBe(2000);
    expect(POLLING_INTERVALS.incidents).toBe(3000);
    expect(POLLING_INTERVALS.alerts).toBe(3000);
    expect(POLLING_INTERVALS.others).toBe(5000);
  });

  it('instantiates MockSource for mock source factory in Task 4', () => {
    const mockLocal = createDefaultSource('mock', 'local');
    expect(mockLocal).toBeInstanceOf(MockSource);
    const mockRemote = createDefaultSource('mock', 'remote');
    expect(mockRemote).toBeInstanceOf(MockSource);
  });

  it('instantiates live sources according to view', () => {
    const localLive = createDefaultSource('live', 'local');
    expect(localLive).toBeInstanceOf(LocalAgentSource);

    const remoteLive = createDefaultSource('live', 'remote');
    expect(remoteLive).toBeInstanceOf(RelaySource);
  });
});

