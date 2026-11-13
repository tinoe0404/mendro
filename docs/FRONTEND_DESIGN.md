# Mendro Frontend Design System

Applies to everything in `frontend/`. Where this file conflicts with `docs/FRONTEND_SPEC.md` (section 9, verdict colours), this file wins.

**Direction:** minimal, calm and neutral, in the style of OpenAI and ChatGPT products: lots of whitespace, thin borders, restrained type, one accent colour, no decoration. This is a style interpretation, not an official OpenAI specification. Fonts must be free and self-hosted.

---

## 1. Palette (the only colours allowed)

Black, white and light blue. Greys are allowed only as black or white at reduced opacity.

| Token | Light theme | Dark theme | Use |
|---|---|---|---|
| `--bg` | `#FFFFFF` | `#000000` | Page background |
| `--surface` | `#FFFFFF` | `#0A0A0A` | Cards, panels |
| `--fg` | `#000000` | `#FFFFFF` | Text, primary buttons, icons |
| `--fg-muted` | `rgba(0,0,0,0.62)` | `rgba(255,255,255,0.65)` | Secondary text |
| `--border` | `rgba(0,0,0,0.10)` | `rgba(255,255,255,0.14)` | 1px borders and dividers |
| `--hover` | `rgba(0,0,0,0.04)` | `rgba(255,255,255,0.06)` | Hover fill |
| `--blue-100` | `#EAF4FF` | `#0B1B2B` | Soft accent fill |
| `--blue-300` | `#BFDFFF` | `#7CC0FF` | Accent fill, selected, charts |
| `--blue-500` | `#7CC0FF` | `#BFDFFF` | Strong accent fill |

Rules:

- Light blue is for fills, highlights and chart areas. Never use light blue for small text on white, because it fails contrast. Text on a light-blue fill is always black (light theme) or the dark-theme equivalent.
- No red, green, amber or any other hue. No gradients. No shadows heavier than `0 1px 2px rgba(0,0,0,0.04)`.
- Every colour comes from a token. Hard-coded hex values outside the token file fail review.

## 2. Status encoding without extra colours

Status is never carried by colour alone. Each state has a shape, an icon and a word.

| State | Treatment |
|---|---|
| APPROVE, resolved, PASS | Light-blue filled pill, black text, check icon |
| BLOCK, FAIL | Black filled pill, white text, X icon. This is the strongest element on any page |
| DEFER, UNKNOWN | White pill with a 1.5px black border, clock icon |
| NOT_RUN, cleared | Dashed grey outline, muted text, minus icon |
| In progress (planning, verifying, executing) | Light-blue outline with a slow pulse. No pulse under `prefers-reduced-motion` |
| Rolled back | Black outline, black text, undo icon |

Verifier check rows use a 3px left bar: light blue for PASS, black for FAIL, black dashed for UNKNOWN, none for NOT_RUN.

## 3. Typography

- Font: Inter, self-hosted through `@fontsource/inter` (variable). Monospace: the system `ui-monospace` stack. No web requests for fonts.
- Sizes: 13 (captions), 14 (body, tables), 16 (default text), 20 (section heading), 28 (page heading), 40 (status numbers).
- Weights: 400, 500, 600 only. Headings use 600 with `letter-spacing: -0.01em`.
- Sentence case everywhere. No all-caps except tiny labels at 12px with wide tracking.
- Technical values (paths, reason codes, hashes) use the monospace stack at 13px.

## 4. Layout and spacing

- 8px grid. Spacing scale: 4, 8, 12, 16, 24, 32, 48, 64.
- Left sidebar, 240px, with icon and label navigation, collapsing to a top bar on phones.
- Content max width 1040px, centred, with 32px side padding (16px on phones).
- Cards: 1px border, 12px radius, 24px padding, no shadow. Pills: fully rounded. Inputs and buttons: 10px radius, 40px height.
- Generous vertical rhythm: 32 to 48px between page sections.

## 5. Components

- **Buttons:** primary is black with white text (inverted in dark theme). Secondary is white with a border. Light-blue is used only for selected or active states. Focus ring is a 2px light-blue outline with 2px offset.
- **Tables:** no zebra striping, 1px row dividers, hover fill, 48px rows.
- **Charts:** the score line is solid black at 2px, with a light-blue area for the incident period. Thresholds are dashed black lines, lower dashed 4-4 and upper dashed 8-3, each labelled directly on the chart. Gridlines are `--border`.
- **Gauges:** thin arc or bar, black on a `--border` track, with the value at 40px.
- **Stepper:** circles with a 1px border, completed steps filled black with a white check, the current step with a light-blue fill.
- **Empty states:** one line of text, one line of explanation, optional single button. No illustrations.
- **Icons:** `lucide-react`, 1.5 stroke, 16 or 20px, currentColor.

## 6. Motion

- 150 to 200ms, ease-out, for hover, expand and tab changes. Nothing bounces, slides far or auto-plays.
- Live updates fade values in place. Number changes do not animate.
- Everything respects `prefers-reduced-motion`.

## 7. Voice

- Plain words for the shop owner. Calm, never alarming. Examples: "Everything is running normally", "Mendro is fixing a problem", "Mendro stopped a fix because it was not safe".
- Technical detail is one click down, in monospace.

## 8. Accessibility

- Text contrast at least 4.5:1, graphics at least 3:1. Light blue is never the sole carrier of meaning or small text.
- Visible focus on every interactive element, full keyboard operation, semantic headings, labels on all controls.
- Both themes follow the system setting, and both use only the palette in section 1.

## 9. Enforcement

`make frontend-check` fails if any CSS or component contains a colour literal outside the token file, a font request to an external host, or a `box-shadow` heavier than the allowed one.
