# Frontend Manual Quality Assurance (QA) Checklist

This document provides a systematic manual QA protocol for testing the Mendro frontend dashboard in modern web browsers (Chrome, Firefox, Safari, Edge) across desktop and mobile form factors.

---

## 1. Tester Instructions

### Running the Environments

1. **Local View (Single-Machine Agent)**:
   ```bash
   make frontend-dev
   # Open http://localhost:3000
   ```
2. **Remote View (Multi-Tenant Owner)**:
   ```bash
   make frontend-dev-remote
   # Open http://localhost:3001
   ```
3. **Remote View (Provider Admin)**:
   ```bash
   make frontend-dev-remote-admin
   # Open http://localhost:3001
   ```
4. **Static Production Builds**:
   ```bash
   make frontend-build
   # Serve out/local:
   npx serve frontend/out/local -p 3000
   # Serve out/remote:
   npx serve frontend/out/remote -p 3001
   ```

### Theme Toggling
- Click the theme toggle icon (Sun / Moon) in the top-right header of the application shell.
- Test system preference detection by setting the OS theme to Light and Dark with the "system" preference active.

---

## 2. Verification Protocol & Checklist

### A. Theme & Contrast Integrity (Light & Dark)
- [ ] **Local Overview (`/`)**: Light and dark themes display legible text, crisp borders (`#E4E4E7` in light, `#27272A` in dark), and no background bleed.
- [ ] **Incidents History (`/incidents`)**: Table rows and mobile cards maintain 4.5:1 text contrast in both themes.
- [ ] **Incident Detail (`/incident?id=INC-0001`)**: Verifier panel, pill badges, and audit disclosure are clearly legible.
- [ ] **Alerts (`/alerts`)**: Notification channel tags, status indicators, and delivery timestamps render cleanly.
- [ ] **Settings (`/settings`)**: Input boxes, sliders, switches, and threshold inputs display high-contrast focus rings.
- [ ] **Demo (`/demo`)**: Scenario cards, stage pill badges, and step progress buttons remain distinct in dark mode.
- [ ] **Remote Fleet (`/`)**: Machine cards, status badges, and action buttons render without visual artifacts.
- [ ] **Admin Pages (`/admin`, `/admin/customer`, `/admin/counts`)**: Customer tables, charts, and metric cards display crisp contrast.

### B. Mobile & Responsive Reflow (320px – 640px)
- [ ] **Zero Horizontal Scroll**: Set browser viewport to 320px width; confirm no horizontal scroll bar appears on any page.
- [ ] **Table Reflow**: In `/incidents` and `/alerts`, confirm tables gracefully switch to stacked cards at `< 640px`.
- [ ] **Touch Target Sizing**: All interactive buttons, switches, tabs, and row links meet the 44×44px minimum touch target size.
- [ ] **Long Text Wrapping**: Machine IDs, incident codes, and reason strings wrap cleanly using `overflow-wrap: anywhere`.
- [ ] **Navigation Drawer**: Confirm the mobile navigation drawer toggles open, traps focus correctly, and closes on item select or escape.

### C. 200% Zoom Accessibility (WCAG 1.4.4 / 1.4.10)
- [ ] **Reflow at 200%**: Zoom the browser viewport to 200% at 1280px width; assert that layout adjusts without content clipping.
- [ ] **Header & Shell**: Navigation links and header buttons remain reachable and do not overlap.
- [ ] **Metric Gauges**: SVG meters scale proportionally and labels remain visible.

### D. Full Keyboard Navigation
- [ ] **Skip Link**: Press `Tab` upon initial page load; confirm "Skip to content" appears as the very first focusable item.
- [ ] **Main Target**: Activating "Skip to content" jumps focus directly to `<main id="main-content">`.
- [ ] **Visible Focus Rings**: Every button, input, tab, switch, and disclosure exhibits the blue-300 double focus ring.
- [ ] **No Focus Traps**: Full keyboard tab cycle traverses from header through content to footer without trapping.
- [ ] **Disclosure Controls**: Space and Enter keys properly toggle disclosures on `/incident` and `/settings`.
- [ ] **Tab Navigation**: Left and Right arrow keys cycle through tab items on `/incidents` and `/alerts`.

### E. Screen Reader & Landmarks (VoiceOver / NVDA)
- [ ] **Single `<h1>`**: VoiceOver confirms exactly one level-1 heading per route announcing the page identity.
- [ ] **No Skipped Heading Levels**: Headings progress logically (`h1` -> `h2` -> `h3`) without gaps.
- [ ] **Live Regions**: Status changes on the banner, verifier panel, and alert outbox announce politely (`aria-live="polite"`).
- [ ] **Form Labels**: All threshold inputs, recipient fields, and switches announce descriptive accessible names.

### F. Reduced Motion (WCAG 2.3.3)
- [ ] **OS Setting**: Enable "Reduce motion" in macOS / Windows accessibility settings.
- [ ] **In-Progress Pulse**: Confirm the blue pulsating border on active incident banners stops animating.
- [ ] **Transitions**: Tab switches and page transitions apply instantaneously without slide/fade delays.

### G. Interactive Scenario & Fault Verification
- [ ] **Offline Banner (S7)**: On `/demo/`, click "Go offline". Observe countdown timer, queue increment, and sequential flush on reconnect.
- [ ] **Second Attempt (S2)**: Inject scenario S2. Verify the incident detail shows "Second attempt", explains the earlier stopped plan, and displays the verifier block check.
- [ ] **Safety Stop (S4)**: Inject scenario S4. Confirm the verifier halts execution with "Fix held. Nothing was run."
- [ ] **Undone Fix (S5)**: Inject scenario S5. Confirm rollback execution marks the outcome as "Fix undone".

### H. Non-Colour Coded Information (WCAG 1.4.1)
- [ ] **Status Pills**: Every status pill includes clear text (e.g. "Healthy", "Attention", "Approved", "Blocked").
- [ ] **Icons alongside Colours**: Critical cards and outcome alerts include distinctive SVG icons.
- [ ] **Charts**: Score charts include textual score numbers and clear axis labels, not colour alone.

---

## 3. Submission Screenshots Checklist

Capture the following 14 reference screenshots for project verification:

1. `01-local-overview-healthy-light.png`: Local Overview, light theme, healthy state showing gauges and recent history.
2. `02-local-overview-healthy-dark.png`: Local Overview, dark theme, healthy state.
3. `03-local-overview-active-s1.png`: Local Overview, light theme, active incident S1 with live stepper in progress.
4. `04-local-incident-detail-s2-dark.png`: Incident Detail (`/incident?id=INC-0002`), dark theme, S2 second attempt showing verifier panel.
5. `05-local-incident-verifier-block-light.png`: Incident Detail, light theme, verifier safety check table displaying reasons for halt.
6. `06-local-incidents-history-light.png`: Incidents History (`/incidents`), light theme, filter tabs and pagination.
7. `07-local-alerts-offline-queue-dark.png`: Alerts Page (`/alerts`), dark theme, showing offline banner and countdown queue.
8. `08-local-settings-thresholds-light.png`: Settings Page (`/settings`), light theme, threshold inputs and audio chime toggles.
9. `09-local-demo-scenarios-dark.png`: Demo Page (`/demo`), dark theme, scenario catalog and presenter checklist.
10. `10-remote-fleet-owner-light.png`: Remote Fleet (`/`), light theme, owner view of Ndlovu Pharmacy machines.
11. `11-remote-machine-detail-dark.png`: Remote Machine Detail (`/machine?id=m-02`), dark theme, showing silence detection.
12. `12-remote-counts-owner-light.png`: Remote Incident Counts (`/counts`), light theme, 12-week chart and CSV export button.
13. `13-remote-admin-customers-dark.png`: Remote Admin Overview (`/admin`), dark theme, customer list with fleet metrics.
14. `14-remote-admin-counts-light.png`: Remote Admin Counts (`/admin/counts`), light theme, customer filter and billing metrics.
