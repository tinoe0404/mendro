'use client';

import React, { useState, useRef, useEffect, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { Eye, EyeOff } from 'lucide-react';
import { Card } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { useAuth } from '@/auth';
import { useIsMock } from '@/data/provider';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { getViewMode } from '@/lib/viewMode';
import { formatCountdown } from '@/lib/format';

export default function LoginPage() {
  useDocumentTitle('Sign in · Mendro');
  const view = getViewMode();
  const isRemote = view === 'remote';
  const router = useRouter();
  const { auth, signIn, signedIn, account } = useAuth();
  const isMock = useIsMock();

  const getNow = useCallback(() => {
    return (auth as any)?.clock ? (auth as any).clock.now() : Math.floor(Date.now() / 1000);
  }, [auth]);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorReason, setErrorReason] = useState<'wrong' | 'locked' | null>(null);
  const [lockUntilSec, setLockUntilSec] = useState<number | null>(null);
  const [nowSec, setNowSec] = useState<number>(getNow);

  const inputRef = useRef<HTMLInputElement>(null);

  // If already signed in, redirect by role
  useEffect(() => {
    if (signedIn) {
      const currentRole = account?.role ?? auth.getAccount()?.role;
      const target = isRemote && currentRole === 'admin' ? '/admin/' : '/';
      router.replace(target);
    }
  }, [signedIn, account, auth, isRemote, router]);

  // Live timer for lock-out countdown
  useEffect(() => {
    if (lockUntilSec === null) return;

    const interval = setInterval(() => {
      const current = getNow();
      setNowSec(current);
      if (current >= lockUntilSec) {
        setLockUntilSec(null);
        setErrorReason(null);
      }
    }, 100);

    return () => clearInterval(interval);
  }, [lockUntilSec, getNow]);

  const isLocked = lockUntilSec !== null && nowSec < lockUntilSec;

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (submitting || isLocked) return;

    setSubmitting(true);
    setErrorReason(null);

    const res = isRemote
      ? await signIn({ identifier: email, password })
      : await signIn({ password });
    setSubmitting(false);

    if (res.ok) {
      const target = isRemote && res.account.role === 'admin' ? '/admin/' : '/';
      router.replace(target);
    } else {
      if (res.reason === 'locked') {
        const retrySec = res.retryInSeconds ?? 30;
        const current = getNow();
        setNowSec(current);
        setLockUntilSec(current + retrySec);
        setErrorReason('locked');
      } else {
        setErrorReason('wrong');
        inputRef.current?.focus();
      }
    }
  };

  const countdownText =
    lockUntilSec !== null ? formatCountdown(lockUntilSec, nowSec) : '';

  const headingText = isRemote ? 'Remote sign in' : 'Sign in';
  const descriptionText = isRemote
    ? 'Sign in to your Mendro account.'
    : "This computer's dashboard is protected with a password set by your technician.";

  const wrongErrorText = isRemote
    ? 'That email or password did not work.'
    : 'That password did not work.';

  const mockHelperText = isRemote
    ? 'Demonstration build: any email and password work. Emails starting with admin sign in as the provider admin.'
    : 'Demonstration build: any password works.';

  return (
    <div className="w-full flex justify-center items-center py-12 px-4">
      <title>Sign in · Mendro</title>
      <Card className="max-w-[400px] w-full p-8 space-y-6 border-border shadow-none">
        <div className="space-y-1">
          <span className="text-section font-semibold tracking-[-0.01em] text-fg block select-none">
            Mendro
          </span>
          <h1 className="text-heading font-semibold text-fg tracking-[-0.01em]">
            {headingText}
          </h1>
          <p className="text-body text-muted pt-1">
            {descriptionText}
          </p>
        </div>

        <form onSubmit={handleSubmit} noValidate className="space-y-5">
          {/* Email field in remote view */}
          {isRemote && (
            <div className="space-y-1.5">
              <label
                htmlFor="login-email"
                className="block text-body font-medium text-fg"
              >
                Email
              </label>
              <Input
                id="login-email"
                type="email"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (errorReason === 'wrong') {
                    setErrorReason(null);
                  }
                }}
                aria-invalid={Boolean(errorReason)}
                disabled={submitting || isLocked}
                placeholder="name@example.com"
                autoComplete="email"
              />
            </div>
          )}

          {/* Password field */}
          <div className="space-y-1.5">
            <label
              htmlFor="login-password"
              className="block text-body font-medium text-fg"
            >
              Password
            </label>
            <div className="relative">
              <Input
                ref={inputRef}
                id="login-password"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (errorReason === 'wrong') {
                    setErrorReason(null);
                  }
                }}
                aria-invalid={Boolean(errorReason)}
                aria-describedby={errorReason ? 'login-error' : undefined}
                disabled={submitting || isLocked}
                className="pr-12"
              />
              <button
                type="button"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                aria-pressed={showPassword}
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-2 top-1/2 -translate-y-1/2 p-2 rounded-btn text-muted hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300"
              >
                {showPassword ? (
                  <EyeOff className="w-4 h-4" strokeWidth={1.5} />
                ) : (
                  <Eye className="w-4 h-4" strokeWidth={1.5} />
                )}
              </button>
            </div>
          </div>

          <div aria-live="polite" className="min-h-[20px]">
            {errorReason === 'wrong' && (
              <p id="login-error" className="text-caption text-fg font-medium">
                {wrongErrorText}
              </p>
            )}
            {errorReason === 'locked' && (
              <p id="login-error" className="text-caption text-fg font-medium">
                Too many attempts. Try again {countdownText}.
              </p>
            )}
          </div>

          <Button
            type="submit"
            variant="primary"
            disabled={submitting || isLocked}
            className="w-full justify-center"
          >
            {submitting ? 'Signing in…' : 'Sign in'}
          </Button>

          {isMock && (
            <p className="text-caption text-muted text-center pt-2">
              {mockHelperText}
            </p>
          )}
        </form>
      </Card>
    </div>
  );
}
