import fs from 'fs';
import path from 'path';
import { describe, it, expect } from 'vitest';
import { MOCK_SETTINGS } from '@/data/mock';

describe('Policy Contract Test', () => {
  // Read backend policy.yaml (read-only, never modify backend files)
  const policyPaths = [
    path.resolve(__dirname, '../../backend/src/mendro/config/policy.yaml'),
    path.resolve(__dirname, '../../backend/config/policy.yaml'),
  ];
  const policyPath = policyPaths.find((p) => fs.existsSync(p));

  if (!policyPath) {
    throw new Error('Could not find policy.yaml in backend');
  }

  const rawYaml = fs.readFileSync(policyPath, 'utf8');

  // Parse YAML elements for contract assertion
  function parsePolicyYaml(content: string) {
    const versionMatch = /version:\s*([0-9a-zA-Z._-]+)/.exec(content);
    const version = versionMatch ? versionMatch[1] : '';

    // Parse protected_targets
    const protectedTargets: string[] = [];
    const protectedBlockMatch = /protected_targets:([\s\S]*?)(?:actions:|$)/.exec(content);
    if (protectedBlockMatch) {
      const targetRegex = /^\s*-\s*([^\s#]+)/gm;
      let tm;
      while ((tm = targetRegex.exec(protectedBlockMatch[1])) !== null) {
        protectedTargets.push(tm[1]);
      }
    }

    // Parse actions line by line
    const actions: Record<
      string,
      {
        allowed_faults: string[];
        base_risk: string;
        scope_roots: string[];
        recovery_step: string;
      }
    > = {};

    let currentAction = '';
    const lines = content.split('\n');
    let inActions = false;

    for (const line of lines) {
      if (/^actions:/.test(line)) {
        inActions = true;
        continue;
      }
      if (inActions && /^[a-z_]+:/.test(line) && !line.startsWith('  ')) {
        inActions = false;
        continue;
      }
      if (!inActions) continue;

      const actionMatch = /^\s{2}([a-z_]+):/.exec(line);
      if (actionMatch) {
        currentAction = actionMatch[1];
        actions[currentAction] = {
          allowed_faults: [],
          base_risk: '',
          scope_roots: [],
          recovery_step: '',
        };
        continue;
      }

      if (currentAction && actions[currentAction]) {
        const faultsMatch = /allowed_faults:\s*\[(.*?)\]/.exec(line);
        if (faultsMatch) {
          actions[currentAction].allowed_faults = faultsMatch[1]
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean);
        }
        const riskMatch = /base_risk:\s*([a-z]+)/.exec(line);
        if (riskMatch) {
          actions[currentAction].base_risk = riskMatch[1].trim();
        }
        const scopeMatch = /scope_roots:\s*\[(.*?)\]/.exec(line);
        if (scopeMatch) {
          actions[currentAction].scope_roots = scopeMatch[1]
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean);
        }
        const recoveryMatch = /recovery_step:\s*([a-z_]+)/.exec(line);
        if (recoveryMatch) {
          actions[currentAction].recovery_step = recoveryMatch[1].trim();
        }
      }
    }

    return { version, protectedTargets, actions };
  }

  const backendPolicy = parsePolicyYaml(rawYaml);
  const mockPolicy = MOCK_SETTINGS.policy;

  it('matches policy version with backend policy.yaml', () => {
    expect(String(mockPolicy.version)).toBe(String(backendPolicy.version));
  });

  it('matches protected_targets with backend policy.yaml', () => {
    expect([...mockPolicy.protected_targets].sort()).toEqual(
      [...backendPolicy.protectedTargets].sort()
    );
  });

  it('matches all 5 actions specification with backend policy.yaml', () => {
    expect(mockPolicy.actions.length).toBe(5);

    for (const actionView of mockPolicy.actions) {
      const backendAction = backendPolicy.actions[actionView.operation];
      expect(backendAction, `Missing action ${actionView.operation} in backend`).toBeDefined();

      expect([...actionView.allowed_faults].sort()).toEqual(
        [...backendAction.allowed_faults].sort()
      );
      expect(actionView.base_risk).toBe(backendAction.base_risk);
      expect([...actionView.scope_roots].sort()).toEqual(
        [...backendAction.scope_roots].sort()
      );
      expect(actionView.recovery_step).toBe(backendAction.recovery_step);
    }
  });
});
