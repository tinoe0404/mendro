'use client';

import React, { useState, useEffect, useRef } from 'react';
import { Lock, AlertCircle } from 'lucide-react';
import { getViewMode } from '@/lib/viewMode';
import { useSettings } from '@/hooks/useSettings';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useDataSource } from '@/data/provider';
import { PageHeader } from '@/components/ui/PageHeader';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Switch } from '@/components/ui/Switch';
import { Disclosure } from '@/components/ui/Disclosure';
import { Skeleton } from '@/components/ui/Skeleton';
import {
  validateThresholds,
  validateRecipient,
  type ThresholdsDraft,
  type ThresholdErrors,
} from '@/lib/settingsValidation';
import {
  getRecoveryStepText,
  getOperationDescription,
  getProtectedTargetLabel,
} from '@/lib/policyText';
import { OPERATION_NAMES, FAULT_TYPE_NAMES } from '@/lib/names';
import { defaultAudioPlayer } from '@/lib/audio';
import type { Settings } from '@/lib/types';

function SettingsSkeleton() {
  return (
    <div className="space-y-8 max-w-[1040px] mx-auto py-8">
      <h1 className="sr-only">Loading settings</h1>
      <div className="pb-6 border-b border-border">
        <Skeleton className="h-9 w-40 mb-2" />
        <Skeleton className="h-5 w-96" />
      </div>

      <Card className="p-6 space-y-6">
        <Skeleton className="h-6 w-48 mb-1" />
        <Skeleton className="h-4 w-72" />
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      </Card>

      <Card className="p-6 space-y-6">
        <Skeleton className="h-6 w-32 mb-1" />
        <Skeleton className="h-4 w-64" />
        <Skeleton className="h-14 w-full" />
        <Skeleton className="h-14 w-full" />
      </Card>

      <Card className="p-6 space-y-4">
        <Skeleton className="h-6 w-52 mb-1" />
        <Skeleton className="h-12 w-full" />
      </Card>

      <Card className="p-6 space-y-4">
        <Skeleton className="h-6 w-64 mb-1" />
        <Skeleton className="h-20 w-full" />
      </Card>
    </div>
  );
}

export default function SettingsPage() {
  useDocumentTitle('Settings · Mendro');
  const view = getViewMode();
  const source = useDataSource();

  const {
    data: settings,
    error: settingsError,
    isLoading: settingsLoading,
    mutate: mutateSettings,
  } = useSettings(view === 'local');

  // 1. Thresholds state
  const [thresholdDraft, setThresholdDraft] = useState<ThresholdsDraft>({
    disk_pct: 90,
    ram_pct: 90,
    cpu_pct: 90,
    disk_growth_pct_per_min: 2,
  });
  const [thresholdErrors, setThresholdErrors] = useState<ThresholdErrors>({
    disk_pct: null,
    ram_pct: null,
    cpu_pct: null,
    disk_growth_pct_per_min: null,
  });
  const [thresholdSaving, setThresholdSaving] = useState(false);
  const [thresholdSaved, setThresholdSaved] = useState(false);
  const [thresholdSaveError, setThresholdSaveError] = useState(false);
  const thresholdSavedTimer = useRef<NodeJS.Timeout | null>(null);

  // 2. Alerts state
  const [emailEnabled, setEmailEnabled] = useState(true);
  const [whatsappEnabled, setWhatsappEnabled] = useState(true);
  const [emailEditing, setEmailEditing] = useState(false);
  const [whatsappEditing, setWhatsappEditing] = useState(false);
  const [emailDraft, setEmailDraft] = useState('');
  const [whatsappDraft, setWhatsappDraft] = useState('');
  const [emailError, setEmailError] = useState<string | null>(null);
  const [whatsappError, setWhatsappError] = useState<string | null>(null);
  const [alertsSaving, setAlertsSaving] = useState(false);
  const [alertsSaved, setAlertsSaved] = useState(false);
  const [alertsSaveError, setAlertsSaveError] = useState(false);
  const alertsSavedTimer = useRef<NodeJS.Timeout | null>(null);

  // 3. Demo mode state
  const [demoSaved, setDemoSaved] = useState(false);
  const demoSavedTimer = useRef<NodeJS.Timeout | null>(null);

  // Sync draft from settings when settings load or update
  useEffect(() => {
    if (settings) {
      setThresholdDraft({
        disk_pct: settings.thresholds.disk_pct,
        ram_pct: settings.thresholds.ram_pct,
        cpu_pct: settings.thresholds.cpu_pct,
        disk_growth_pct_per_min: settings.thresholds.disk_growth_pct_per_min,
      });
      setEmailEnabled(settings.channels.email.enabled);
      setWhatsappEnabled(settings.channels.whatsapp.enabled);
      setEmailDraft(settings.channels.email.recipient);
      setWhatsappDraft(settings.channels.whatsapp.recipient);
    }
  }, [settings]);

  // Clean up timers on unmount
  useEffect(() => {
    return () => {
      if (thresholdSavedTimer.current) clearTimeout(thresholdSavedTimer.current);
      if (alertsSavedTimer.current) clearTimeout(alertsSavedTimer.current);
      if (demoSavedTimer.current) clearTimeout(demoSavedTimer.current);
    };
  }, []);

  if (view === 'remote') {
    return (
      <main className="py-8">
        <h1 className="text-2xl font-bold mb-2">Settings</h1>
        <p className="text-sm">This page is only available in local view.</p>
      </main>
    );
  }

  if (settingsLoading && !settings && !settingsError) {
    return <SettingsSkeleton />;
  }

  if (settingsError && !settings) {
    return (
      <div className="space-y-8 max-w-[1040px] mx-auto py-8">
        <PageHeader
          title="Settings"
          description="How Mendro decides when to act, and what it is allowed to do."
        />
        <Card className="p-8 text-center border-border">
          <div className="flex flex-col items-center justify-center max-w-md mx-auto space-y-4">
            <div className="w-10 h-10 rounded-full bg-hover flex items-center justify-center">
              <AlertCircle className="w-5 h-5 text-fg" />
            </div>
            <div className="space-y-1">
              <h2 className="text-section font-semibold text-fg">
                Mendro could not load the settings.
              </h2>
              <p className="text-body text-muted">
                Please check the agent connection and try again.
              </p>
            </div>
            <Button variant="secondary" onClick={() => mutateSettings()}>
              Retry
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  if (!settings) {
    return <SettingsSkeleton />;
  }

  // --- 1. Thresholds calculations ---
  const thresholdsDirty =
    settings &&
    (String(thresholdDraft.disk_pct) !== String(settings.thresholds.disk_pct) ||
      String(thresholdDraft.ram_pct) !== String(settings.thresholds.ram_pct) ||
      String(thresholdDraft.cpu_pct) !== String(settings.thresholds.cpu_pct) ||
      String(thresholdDraft.disk_growth_pct_per_min) !==
        String(settings.thresholds.disk_growth_pct_per_min));

  const hasThresholdErrors =
    Boolean(thresholdErrors.disk_pct) ||
    Boolean(thresholdErrors.ram_pct) ||
    Boolean(thresholdErrors.cpu_pct) ||
    Boolean(thresholdErrors.disk_growth_pct_per_min);

  const canSaveThresholds = thresholdsDirty && !hasThresholdErrors && !thresholdSaving;

  const handleThresholdChange = (
    key: keyof ThresholdsDraft,
    value: string
  ) => {
    const updated = { ...thresholdDraft, [key]: value };
    setThresholdDraft(updated);
    const errors = validateThresholds(updated);
    setThresholdErrors(errors);
    setThresholdSaveError(false);
  };

  const handleDiscardThresholds = () => {
    if (!settings) return;
    setThresholdDraft({
      disk_pct: settings.thresholds.disk_pct,
      ram_pct: settings.thresholds.ram_pct,
      cpu_pct: settings.thresholds.cpu_pct,
      disk_growth_pct_per_min: settings.thresholds.disk_growth_pct_per_min,
    });
    setThresholdErrors({
      disk_pct: null,
      ram_pct: null,
      cpu_pct: null,
      disk_growth_pct_per_min: null,
    });
    setThresholdSaveError(false);
  };

  const handleSaveThresholds = async () => {
    if (!canSaveThresholds) return;
    setThresholdSaving(true);
    setThresholdSaveError(false);

    try {
      const updated = await source.updateSettings({
        thresholds: {
          disk_pct: Number(thresholdDraft.disk_pct),
          ram_pct: Number(thresholdDraft.ram_pct),
          cpu_pct: Number(thresholdDraft.cpu_pct),
          disk_growth_pct_per_min: Number(thresholdDraft.disk_growth_pct_per_min),
        },
      });
      await mutateSettings(updated);
      setThresholdSaved(true);
      if (thresholdSavedTimer.current) clearTimeout(thresholdSavedTimer.current);
      thresholdSavedTimer.current = setTimeout(() => {
        setThresholdSaved(false);
      }, 4000);
    } catch {
      setThresholdSaveError(true);
    } finally {
      setThresholdSaving(false);
    }
  };

  // --- 2. Alerts calculations ---
  const alertsDirty =
    settings &&
    (emailEnabled !== settings.channels.email.enabled ||
      whatsappEnabled !== settings.channels.whatsapp.enabled ||
      (emailEditing && emailDraft !== settings.channels.email.recipient) ||
      (whatsappEditing && whatsappDraft !== settings.channels.whatsapp.recipient));

  const hasAlertErrors =
    (emailEditing && Boolean(emailError)) ||
    (whatsappEditing && Boolean(whatsappError));

  const canSaveAlerts = alertsDirty && !hasAlertErrors && !alertsSaving;

  const handleEmailChange = (val: string) => {
    setEmailDraft(val);
    setEmailError(validateRecipient(val, 'email'));
    setAlertsSaveError(false);
  };

  const handleWhatsappChange = (val: string) => {
    setWhatsappDraft(val);
    setWhatsappError(validateRecipient(val, 'whatsapp'));
    setAlertsSaveError(false);
  };

  const handleDiscardAlerts = () => {
    if (!settings) return;
    setEmailEnabled(settings.channels.email.enabled);
    setWhatsappEnabled(settings.channels.whatsapp.enabled);
    setEmailDraft(settings.channels.email.recipient);
    setWhatsappDraft(settings.channels.whatsapp.recipient);
    setEmailEditing(false);
    setWhatsappEditing(false);
    setEmailError(null);
    setWhatsappError(null);
    setAlertsSaveError(false);
  };

  const handleSaveAlerts = async () => {
    if (!canSaveAlerts) return;
    setAlertsSaving(true);
    setAlertsSaveError(false);

    try {
      const updated = await source.updateSettings({
        channels: {
          email: {
            enabled: emailEnabled,
            recipient: emailEditing ? emailDraft : settings.channels.email.recipient,
          },
          whatsapp: {
            enabled: whatsappEnabled,
            recipient: whatsappEditing ? whatsappDraft : settings.channels.whatsapp.recipient,
          },
        },
      });
      await mutateSettings(updated);
      setEmailEditing(false);
      setWhatsappEditing(false);
      setAlertsSaved(true);
      if (alertsSavedTimer.current) clearTimeout(alertsSavedTimer.current);
      alertsSavedTimer.current = setTimeout(() => {
        setAlertsSaved(false);
      }, 4000);
    } catch {
      setAlertsSaveError(true);
    } finally {
      setAlertsSaving(false);
    }
  };

  // --- 3. Demo mode handler ---
  const handleDemoToggle = async (newChecked: boolean) => {
    defaultAudioPlayer.resume();
    try {
      const updated = await source.updateSettings({
        demo_mode: newChecked,
      });
      await mutateSettings(updated);
      setDemoSaved(true);
      if (demoSavedTimer.current) clearTimeout(demoSavedTimer.current);
      demoSavedTimer.current = setTimeout(() => {
        setDemoSaved(false);
      }, 4000);
    } catch {
      // Ignored
    }
  };

  const handleTestSound = () => {
    defaultAudioPlayer.resume();
    defaultAudioPlayer.playSingleTone();
  };

  return (
    <div className="space-y-10 max-w-[1040px] mx-auto py-8">
      <title>Settings · Mendro</title>
      {/* Page Header */}
      <PageHeader
        title="Settings"
        description="How Mendro decides when to act, and what it is allowed to do."
      />

      {/* 1. When Mendro acts */}
      <Card className="p-6 space-y-6">
        <div>
          <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
            When Mendro acts
          </h2>
          <p className="text-body text-muted mt-1">
            Thresholds that decide when Mendro pays attention to unusual readings.
          </p>
        </div>

        <fieldset className="space-y-4">
          <legend className="text-body font-medium text-fg mb-4">
            Threshold limits
          </legend>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
            {/* Disk use limit */}
            <div className="space-y-1.5">
              <label htmlFor="field-disk-pct" className="block text-body font-medium text-fg">
                Disk use limit (%)
              </label>
              <Input
                id="field-disk-pct"
                type="number"
                min={50}
                max={99}
                value={thresholdDraft.disk_pct}
                onChange={(e) => handleThresholdChange('disk_pct', e.target.value)}
                aria-invalid={Boolean(thresholdErrors.disk_pct)}
                aria-describedby="hint-disk-pct error-disk-pct"
                disabled={thresholdSaving}
              />
              <p id="hint-disk-pct" className="text-caption text-muted">
                Mendro starts paying attention above this.
              </p>
              {thresholdErrors.disk_pct && (
                <p id="error-disk-pct" className="text-caption text-fg font-medium">
                  {thresholdErrors.disk_pct}
                </p>
              )}
            </div>

            {/* Memory use limit */}
            <div className="space-y-1.5">
              <label htmlFor="field-ram-pct" className="block text-body font-medium text-fg">
                Memory use limit (%)
              </label>
              <Input
                id="field-ram-pct"
                type="number"
                min={50}
                max={99}
                value={thresholdDraft.ram_pct}
                onChange={(e) => handleThresholdChange('ram_pct', e.target.value)}
                aria-invalid={Boolean(thresholdErrors.ram_pct)}
                aria-describedby="hint-ram-pct error-ram-pct"
                disabled={thresholdSaving}
              />
              <p id="hint-ram-pct" className="text-caption text-muted">
                Mendro starts paying attention above this.
              </p>
              {thresholdErrors.ram_pct && (
                <p id="error-ram-pct" className="text-caption text-fg font-medium">
                  {thresholdErrors.ram_pct}
                </p>
              )}
            </div>

            {/* Processor use limit */}
            <div className="space-y-1.5">
              <label htmlFor="field-cpu-pct" className="block text-body font-medium text-fg">
                Processor use limit (%)
              </label>
              <Input
                id="field-cpu-pct"
                type="number"
                min={50}
                max={99}
                value={thresholdDraft.cpu_pct}
                onChange={(e) => handleThresholdChange('cpu_pct', e.target.value)}
                aria-invalid={Boolean(thresholdErrors.cpu_pct)}
                aria-describedby="hint-cpu-pct error-cpu-pct"
                disabled={thresholdSaving}
              />
              <p id="hint-cpu-pct" className="text-caption text-muted">
                Mendro starts paying attention above this.
              </p>
              {thresholdErrors.cpu_pct && (
                <p id="error-cpu-pct" className="text-caption text-fg font-medium">
                  {thresholdErrors.cpu_pct}
                </p>
              )}
            </div>

            {/* Disk growth limit */}
            <div className="space-y-1.5">
              <label htmlFor="field-disk-growth" className="block text-body font-medium text-fg">
                Disk growth limit (%/min)
              </label>
              <Input
                id="field-disk-growth"
                type="number"
                step="0.1"
                min={0.5}
                max={20}
                value={thresholdDraft.disk_growth_pct_per_min}
                onChange={(e) =>
                  handleThresholdChange('disk_growth_pct_per_min', e.target.value)
                }
                aria-invalid={Boolean(thresholdErrors.disk_growth_pct_per_min)}
                aria-describedby="hint-disk-growth error-disk-growth"
                disabled={thresholdSaving}
              />
              <p id="hint-disk-growth" className="text-caption text-muted">
                Mendro starts paying attention above this.
              </p>
              {thresholdErrors.disk_growth_pct_per_min && (
                <p id="error-disk-growth" className="text-caption text-fg font-medium">
                  {thresholdErrors.disk_growth_pct_per_min}
                </p>
              )}
            </div>
          </div>
        </fieldset>

        <p className="text-caption text-muted pt-2 border-t border-border">
          Changing these changes when Mendro notices a problem and acts.
        </p>

        {/* Buttons and status */}
        <div className="flex flex-wrap items-center justify-between gap-4 pt-2">
          <div className="flex items-center gap-3">
            <Button
              variant="primary"
              disabled={!canSaveThresholds}
              onClick={handleSaveThresholds}
            >
              {thresholdSaving ? 'Saving…' : 'Save changes'}
            </Button>
            <Button
              variant="ghost"
              disabled={!thresholdsDirty || thresholdSaving}
              onClick={handleDiscardThresholds}
            >
              Discard
            </Button>
          </div>

          <div className="text-caption" aria-live="polite">
            {thresholdsDirty && !thresholdSaved && !thresholdSaveError && (
              <span className="text-muted">You have unsaved changes</span>
            )}
            {thresholdSaved && (
              <span className="font-medium text-fg">Saved</span>
            )}
            {thresholdSaveError && (
              <span className="font-medium text-fg">
                Could not save. Your changes are still here.
              </span>
            )}
          </div>
        </div>
      </Card>

      {/* 2. Alerts */}
      <Card className="p-6 space-y-6">
        <div>
          <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
            Alerts
          </h2>
          <p className="text-body text-muted mt-1">
            Where Mendro sends notifications when problems arise.
          </p>
        </div>

        <div className="space-y-6 divide-y divide-border">
          {/* Email Channel */}
          <div className="pt-2 first:pt-0 space-y-3">
            <Switch
              checked={emailEnabled}
              onCheckedChange={(val) => {
                setEmailEnabled(val);
                setAlertsSaveError(false);
              }}
              label="Email alerts"
              description="Send alert emails to your inbox"
            />

            <div className="flex flex-wrap items-center gap-3 pl-0 sm:pl-1">
              <span className="text-caption text-muted">Recipient:</span>
              {!emailEditing ? (
                <>
                  <span className="font-mono text-caption text-fg bg-hover px-2 py-1 rounded">
                    {settings.channels.email.recipient}
                  </span>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setEmailEditing(true);
                      setEmailDraft('');
                    }}
                  >
                    Change
                  </Button>
                </>
              ) : (
                <div className="flex flex-wrap items-center gap-2 w-full max-w-md">
                  <Input
                    placeholder="Enter email address"
                    value={emailDraft}
                    onChange={(e) => handleEmailChange(e.target.value)}
                    aria-invalid={Boolean(emailError)}
                    className="flex-1"
                  />
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setEmailEditing(false);
                      setEmailDraft(settings.channels.email.recipient);
                      setEmailError(null);
                    }}
                  >
                    Cancel
                  </Button>
                  {emailError && (
                    <p className="text-caption text-fg font-medium w-full mt-1">
                      {emailError}
                    </p>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* WhatsApp Channel */}
          <div className="pt-6 space-y-3">
            <Switch
              checked={whatsappEnabled}
              onCheckedChange={(val) => {
                setWhatsappEnabled(val);
                setAlertsSaveError(false);
              }}
              label="WhatsApp alerts"
              description="Send alert messages to your mobile phone"
            />

            <div className="flex flex-wrap items-center gap-3 pl-0 sm:pl-1">
              <span className="text-caption text-muted">Recipient:</span>
              {!whatsappEditing ? (
                <>
                  <span className="font-mono text-caption text-fg bg-hover px-2 py-1 rounded">
                    {settings.channels.whatsapp.recipient}
                  </span>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setWhatsappEditing(true);
                      setWhatsappDraft('');
                    }}
                  >
                    Change
                  </Button>
                </>
              ) : (
                <div className="flex flex-wrap items-center gap-2 w-full max-w-md">
                  <Input
                    placeholder="Enter phone number"
                    value={whatsappDraft}
                    onChange={(e) => handleWhatsappChange(e.target.value)}
                    aria-invalid={Boolean(whatsappError)}
                    className="flex-1"
                  />
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setWhatsappEditing(false);
                      setWhatsappDraft(settings.channels.whatsapp.recipient);
                      setWhatsappError(null);
                    }}
                  >
                    Cancel
                  </Button>
                  {whatsappError && (
                    <p className="text-caption text-fg font-medium w-full mt-1">
                      {whatsappError}
                    </p>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Buttons and status */}
        <div className="flex flex-wrap items-center justify-between gap-4 pt-4 border-t border-border">
          <div className="flex items-center gap-3">
            <Button
              variant="primary"
              disabled={!canSaveAlerts}
              onClick={handleSaveAlerts}
            >
              {alertsSaving ? 'Saving…' : 'Save changes'}
            </Button>
            <Button
              variant="ghost"
              disabled={!alertsDirty || alertsSaving}
              onClick={handleDiscardAlerts}
            >
              Discard
            </Button>
          </div>

          <div className="text-caption" aria-live="polite">
            {alertsDirty && !alertsSaved && !alertsSaveError && (
              <span className="text-muted">You have unsaved changes</span>
            )}
            {alertsSaved && <span className="font-medium text-fg">Saved</span>}
            {alertsSaveError && (
              <span className="font-medium text-fg">
                Could not save. Your changes are still here.
              </span>
            )}
          </div>
        </div>
      </Card>

      {/* 3. Demonstration mode */}
      <Card className="p-6 space-y-6">
        <div>
          <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
            Demonstration mode
          </h2>
          <p className="text-body text-muted mt-1">
            Settings for presentations and testing.
          </p>
        </div>

        <div className="space-y-4">
          <Switch
            checked={settings.demo_mode}
            onCheckedChange={handleDemoToggle}
            label="Demonstration mode"
            description="Shows the Demo page in the menu and plays a short sound when an incident opens. For presentations."
          />

          <div className="flex items-center gap-4 pt-2">
            <Button variant="ghost" size="sm" onClick={handleTestSound}>
              Test sound
            </Button>
            <div className="text-caption" aria-live="polite">
              {demoSaved && <span className="font-medium text-fg">Saved</span>}
            </div>
          </div>
        </div>
      </Card>

      {/* 4. What Mendro is allowed to do (Read-only) */}
      <Card className="p-6 space-y-6">
        <div>
          <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
            What Mendro is allowed to do
          </h2>
          <p className="text-body text-muted mt-1">
            Actions Mendro can run when resolving incidents.
          </p>
        </div>

        <div className="flex items-center gap-2 text-body text-fg pt-1">
          <Lock className="w-4 h-4 shrink-0 text-muted" aria-hidden="true" />
          <span>
            These rules are fixed. They can only be changed in Mendro&apos;s rule list
            file, not from this page.
          </span>
        </div>

        <p className="font-mono text-caption text-muted">
          Rule list version {settings.policy.version}
        </p>

        <div className="grid grid-cols-1 gap-4 pt-2">
          {settings.policy.actions.map((action) => {
            const operationHeading =
              OPERATION_NAMES[action.operation] || action.operation;
            const operationDescription = getOperationDescription(action.operation);
            const riskText =
              action.base_risk === 'low'
                ? 'Low risk'
                : action.base_risk === 'medium'
                  ? 'Medium risk'
                  : 'High risk';

            const plainFaults = action.allowed_faults.map(
              (f) => FAULT_TYPE_NAMES[f]?.name || f
            );

            const recoverySentence = getRecoveryStepText(action.recovery_step);

            return (
              <Card key={action.operation} className="p-5 space-y-3 bg-surface border-border">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="text-body font-semibold text-fg">
                      {operationHeading}
                    </h3>
                    <p className="text-caption text-muted mt-0.5">
                      {operationDescription}
                    </p>
                  </div>

                  <span className="border border-border text-fg text-caption px-2.5 py-0.5 rounded-full inline-flex items-center font-normal shrink-0">
                    {riskText}
                  </span>
                </div>

                <div className="pt-2 border-t border-border">
                  <Disclosure title="Details">
                    <div className="space-y-3 pt-2 text-caption">
                      <div>
                        <span className="font-medium text-fg block mb-1">
                          Used for:
                        </span>
                        <span className="text-muted">
                          {plainFaults.join(', ')}
                        </span>
                      </div>

                      <div>
                        <span className="font-medium text-fg block mb-1">
                          Allowed only in:
                        </span>
                        <p className="text-muted mb-1">Mendro may only touch:</p>
                        <ul className="font-mono text-muted space-y-1 pl-2">
                          {action.scope_roots.map((root) => (
                            <li key={root}>{root}</li>
                          ))}
                        </ul>
                      </div>

                      <div>
                        <span className="font-medium text-fg block mb-1">
                          If it goes wrong:
                        </span>
                        <span className="text-muted">{recoverySentence}</span>
                      </div>
                    </div>
                  </Disclosure>
                </div>
              </Card>
            );
          })}
        </div>
      </Card>

      {/* 5. Protected files and services (Read-only) */}
      <Card className="p-6 space-y-6">
        <div>
          <h2 className="text-section font-semibold text-fg tracking-[-0.01em]">
            Protected files and services
          </h2>
          <p className="text-body text-muted mt-1">
            Files and folders that are strictly protected from modification.
          </p>
        </div>

        <p className="text-body text-fg">Mendro will never change these.</p>

        <div className="border border-border rounded-card divide-y divide-border overflow-hidden">
          {settings.policy.protected_targets.map((target) => {
            const derivedLabel = getProtectedTargetLabel(target);
            return (
              <div
                key={target}
                className="p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-caption bg-surface"
              >
                <span className="font-mono text-muted">{target}</span>
                <span className="font-medium text-fg shrink-0">{derivedLabel}</span>
              </div>
            );
          })}
        </div>
      </Card>
    </div>
  );
}
