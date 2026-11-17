import { execSync } from 'child_process';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, '..');
const appDir = path.join(rootDir, 'src', 'app');
const nodeModulesDir = path.join(rootDir, 'node_modules');
const stashDir = path.join(nodeModulesDir, '.mendro-view-stash');
const storageDir = path.join(nodeModulesDir, '.mendro-out-builds');

const targetView = process.argv[2];
if (targetView !== 'local' && targetView !== 'remote') {
  console.error(`Invalid view: ${targetView}. Expected "local" or "remote".`);
  process.exit(1);
}

// Routes that belong exclusively to the other view:
const REMOTE_EXCLUSIVE = ['machine', 'counts', 'admin'];
const LOCAL_EXCLUSIVE = ['incidents', 'incident', 'alerts', 'settings', 'demo'];
const DEV_ONLY = ['styleguide'];

const excludeRoutes = targetView === 'local'
  ? [...REMOTE_EXCLUSIVE, ...DEV_ONLY]
  : [...LOCAL_EXCLUSIVE, ...DEV_ONLY];

function restoreStash() {
  if (!fs.existsSync(stashDir)) return;
  const entries = fs.readdirSync(stashDir);
  for (const entry of entries) {
    const fromPath = path.join(stashDir, entry);
    const toPath = path.join(appDir, entry);
    if (!fs.existsSync(toPath)) {
      fs.renameSync(fromPath, toPath);
    } else {
      fs.rmSync(fromPath, { recursive: true, force: true });
    }
  }
  try {
    fs.rmdirSync(stashDir);
  } catch {
    // ignore
  }
}

function stashRoutes() {
  restoreStash();
  if (!fs.existsSync(stashDir)) {
    fs.mkdirSync(stashDir, { recursive: true });
  }
  for (const route of excludeRoutes) {
    const routePath = path.join(appDir, route);
    if (fs.existsSync(routePath)) {
      const destPath = path.join(stashDir, route);
      fs.renameSync(routePath, destPath);
    }
  }
}

try {
  console.log(`[build:${targetView}] Stashing ${excludeRoutes.length} non-${targetView} routes...`);
  stashRoutes();

  // Clear existing out/ and .next/ before next build runs
  const nextOutDir = path.join(rootDir, 'out');
  if (fs.existsSync(nextOutDir)) {
    fs.rmSync(nextOutDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }
  const nextDotDir = path.join(rootDir, '.next');
  if (fs.existsSync(nextDotDir)) {
    fs.rmSync(nextDotDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }

  console.log(`[build:${targetView}] Running Next.js static export...`);
  const buildOutput = execSync('npx next build', {
    cwd: rootDir,
    encoding: 'utf8',
    env: {
      ...process.env,
      NEXT_PUBLIC_MENDRO_VIEW: targetView,
    },
  });
  process.stdout.write(buildOutput);

  if (!fs.existsSync(storageDir)) {
    fs.mkdirSync(storageDir, { recursive: true });
  }
  fs.writeFileSync(path.join(storageDir, `${targetView}-build.log`), buildOutput, 'utf8');

  if (!fs.existsSync(nextOutDir)) {
    throw new Error(`Expected output directory ${nextOutDir} was not created by next build.`);
  }

  // Save the export output to node_modules/.mendro-out-builds/<targetView>
  if (!fs.existsSync(storageDir)) {
    fs.mkdirSync(storageDir, { recursive: true });
  }
  const viewStorageDir = path.join(storageDir, targetView);
  if (fs.existsSync(viewStorageDir)) {
    fs.rmSync(viewStorageDir, { recursive: true, force: true });
  }
  fs.renameSync(nextOutDir, viewStorageDir);

  // Reassemble out/ containing out/local and/or out/remote
  fs.mkdirSync(nextOutDir, { recursive: true });
  for (const view of ['local', 'remote']) {
    const saved = path.join(storageDir, view);
    const dest = path.join(nextOutDir, view);
    if (fs.existsSync(saved)) {
      fs.cpSync(saved, dest, { recursive: true });
    }
  }

  console.log(`[build:${targetView}] Successfully assembled out/${targetView}`);
} finally {
  console.log(`[build:${targetView}] Restoring stashed routes...`);
  restoreStash();
}
