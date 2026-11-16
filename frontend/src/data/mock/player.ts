import type { Clock } from '@/lib/clock';
import type { Incident, Overview } from '@/lib/types';
import type { Driver } from './driver';
import type {
  ScenarioContext,
  ScenarioDefinition,
  ScenarioStep,
} from './scenarios';
import { DEFAULT_STOP_AT_FIRST_FAIL } from './scenarios';

export interface ScenarioPlayerOptions {
  speedMultiplier?: number;
  stopAtFirstFail?: boolean;
}

export class ScenarioPlayer {
  private readonly driver: Driver;
  private readonly clock: Clock;
  private readonly speedMultiplier: number;
  private readonly stopAtFirstFail: boolean;

  private activeContext: ScenarioContext | null = null;
  private remainingSteps: ScenarioStep[] = [];
  private cancels: Array<() => void> = [];
  private running: boolean = false;

  constructor(
    driver: Driver,
    clock: Clock,
    options: ScenarioPlayerOptions = {}
  ) {
    this.driver = driver;
    this.clock = clock;
    this.speedMultiplier = options.speedMultiplier ?? 1;
    this.stopAtFirstFail =
      options.stopAtFirstFail ?? DEFAULT_STOP_AT_FIRST_FAIL;
  }

  play(
    scenarioDef: ScenarioDefinition,
    incident: Incident,
    overview: Overview,
    isOffline: boolean
  ): void {
    if (this.running) {
      this.fastForward();
    }

    this.running = true;
    this.cancels = [];
    this.remainingSteps = [...scenarioDef.steps];

    this.activeContext = {
      incident,
      overview,
      isOffline,
      stopAtFirstFail: this.stopAtFirstFail,
      nowSec: this.clock.now(),
    };

    for (let i = 0; i < scenarioDef.steps.length; i++) {
      const step = scenarioDef.steps[i];
      const delayMs = step.offsetMs / this.speedMultiplier;

      const cancel = this.driver.schedule(delayMs, () => {
        if (!this.running || !this.activeContext) return;
        this.activeContext.nowSec = this.clock.now();
        step.execute(this.activeContext);
        this.remainingSteps = this.remainingSteps.filter((s) => s !== step);
        if (this.remainingSteps.length === 0) {
          this.running = false;
        }
      });

      this.cancels.push(cancel);
    }
  }

  fastForward(): void {
    if (!this.running || !this.activeContext) return;

    // Cancel scheduled driver steps for this scenario
    for (const cancel of this.cancels) {
      cancel();
    }
    this.cancels = [];

    // Execute remaining steps immediately in order
    while (this.remainingSteps.length > 0) {
      const nextStep = this.remainingSteps.shift();
      if (nextStep && this.activeContext) {
        this.activeContext.nowSec = this.clock.now();
        nextStep.execute(this.activeContext);
      }
    }

    this.running = false;
  }

  stop(): void {
    for (const cancel of this.cancels) {
      cancel();
    }
    this.cancels = [];
    this.remainingSteps = [];
    this.running = false;
    this.activeContext = null;
  }

  isRunning(): boolean {
    return this.running;
  }

  updateOffline(isOffline: boolean): void {
    if (this.activeContext) {
      this.activeContext.isOffline = isOffline;
    }
  }
}
