# @anthusai/babulus

Drop-in browser embed for Babulus: extract page text, request TTS for a stable
content hash, and play audio when the job completes.

## Install

Publish artifacts are built to `dist/`. For local development:

```bash
cd packages/embed
npm install
npm run build
```

## Embed snippet

After `babulus site create`, add the script to your page:

```html
<script
  src="https://babul.us/embed/v1/babulus.js"
  data-babulus-site-key="YOUR_SITE_KEY"
  data-babulus-api="YOUR_API_URL"
  data-babulus-name="Article title"
  data-babulus-byline="By Author"
></script>
```

babul.us serves the built script at `https://babul.us/embed/v1/babulus.js`. The
`v1` in the path is the embed's major version, so a breaking change ships under
a new path and pages on `v1` keep working. The script is cached for five
minutes. Set `data-babulus-api` to your narration API: without it the embed
falls back to the script's own origin, which is babul.us and has no narration
API.

The player mounts immediately after the script tag unless
`data-babulus-player-host` points at another element (CSS selector).

## Script attributes

| Attribute | Purpose |
| --- | --- |
| `data-babulus-site-key` | Required. Site key from the Babulus CLI. |
| `data-babulus-name` | Player title; falls back to `document.title`. |
| `data-babulus-byline` | Player subtitle; falls back to `location.hostname`. |
| `data-babulus-api` | API base URL (default: origin of the script URL). |
| `data-babulus-root` | CSS selector for content root (default: `document.body`). |
| `data-babulus-voice` | Voice id (default: `default`). |
| `data-babulus-tts-backend` | TTS backend (default: `kokoro`). |
| `data-babulus-ignore-selectors` | Comma-separated extra ignore selectors. |
| `data-babulus-player-host` | CSS selector where the player should mount. |

## Page markup

- `data-babulus-ignore` on an element skips that subtree.
- `data-babulus-pronounce="spoken form"` replaces the element's text for TTS.
- `data-babulus-break` inserts a pause marker in the TTS input.

Content hash includes **only** normalized text and `voice_id`.
Name, byline, and `tts_backend` affect the job and player, not the hash.

## Theming

Set CSS variables on the host page (they inherit into the shadow player):

- `--babulus-bg`
- `--babulus-fg`
- `--babulus-accent`
- `--babulus-font`
- `--babulus-radius`
- `--babulus-track`

## ESM usage

```ts
import { boot, generateTtsText, computeContentHash } from "@anthusai/babulus";

await boot();
```

The IIFE build exposes `window.Babulus` with the same exports.

## Scripts

| Command | Description |
| --- | --- |
| `npm run build` | `dist/embed.js` (IIFE) and `dist/embed.esm.js` |
| `npm run lint` | ESLint |
| `npm run test` | Vitest |
| `npm run typecheck` | `tsc --noEmit` |
