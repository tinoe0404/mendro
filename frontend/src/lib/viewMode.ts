import { ViewMode } from './routes';

export function getViewMode(): ViewMode {
  const envView = process.env.NEXT_PUBLIC_MENDRO_VIEW;
  if (envView === 'remote') {
    return 'remote';
  }
  return 'local';
}

