import type { ScenarioId } from './types';

export interface ScenarioItem {
  id: ScenarioId;
  title: string;
  sentence: string;
  expectedOutcome: string;
  duration: string;
  isCentrepiece?: boolean;
}

export const SCENARIO_ITEMS: ScenarioItem[] = [
  {
    id: 'S1',
    title: 'Temporary files fill the disk',
    sentence: 'Mendro finds the problem, checks the plan and fixes it.',
    expectedOutcome: 'Fixed',
    duration: 'About 40 seconds',
  },
  {
    id: 'S2',
    title: 'A dangerous plan is stopped',
    sentence:
      "The first plan would touch the database. Mendro's safety checks stop it, and a safe plan runs instead.",
    expectedOutcome: 'Stopped, then fixed',
    duration: 'About 40 seconds',
    isCentrepiece: true,
  },
  {
    id: 'S3',
    title: 'A problem Mendro has not seen before',
    sentence: 'The local model suggests a fix, and the safety checks approve it.',
    expectedOutcome: 'Fixed',
    duration: 'About 40 seconds',
  },
  {
    id: 'S4',
    title: 'Mendro cannot be sure',
    sentence: 'A check cannot be confirmed, so Mendro runs nothing and tells you.',
    expectedOutcome: 'Held',
    duration: 'About 40 seconds',
  },
  {
    id: 'S5',
    title: 'A fix that does not work',
    sentence: 'Mendro runs a fix, sees it did not help, and undoes it.',
    expectedOutcome: 'Undone',
    duration: 'About 40 seconds',
  },
  {
    id: 'S6',
    title: 'A blip that clears itself',
    sentence: 'Readings spike briefly, then return to normal. No fix is needed.',
    expectedOutcome: 'Cleared',
    duration: 'About 40 seconds',
  },
  {
    id: 'S7',
    title: 'A fault while offline',
    sentence:
      'With no internet, Mendro still fixes the problem. Alerts wait, then send when the connection returns.',
    expectedOutcome: 'Fixed, alerts queued',
    duration: 'About 40 seconds',
  },
];

export interface PresenterStep {
  id: number;
  label: string;
  actionType: 'link' | 'offline' | 'online' | 'scenario' | 'text';
  linkHref?: string;
  scenarioId?: ScenarioId;
  description?: string;
}

export const PRESENTER_STEPS: PresenterStep[] = [
  {
    id: 1,
    label: '1. Show the normal state',
    actionType: 'link',
    linkHref: '/',
  },
  {
    id: 2,
    label: '2. Switch the internet off',
    actionType: 'offline',
  },
  {
    id: 3,
    label: '3. Start S1',
    actionType: 'scenario',
    scenarioId: 'S1',
  },
  {
    id: 4,
    label: '4. Start S2, the centrepiece',
    actionType: 'scenario',
    scenarioId: 'S2',
  },
  {
    id: 5,
    label: '5. Start S3',
    actionType: 'scenario',
    scenarioId: 'S3',
  },
  {
    id: 6,
    label: '6. Start S5',
    actionType: 'scenario',
    scenarioId: 'S5',
  },
  {
    id: 7,
    label: '7. Switch the internet back on',
    actionType: 'online',
  },
  {
    id: 8,
    label: '8. Show the results slide',
    actionType: 'text',
    description: 'Outside the app: the baseline comparison table.',
  },
];
