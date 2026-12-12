/**
 * Embed snippet generation for Babulus sites.
 * Ported from packages/speech/src/babulus_speech/embed.py:format_embed_snippet
 */

export function formatEmbedSnippet(params: {
  siteKey: string;
  name?: string;
  byline?: string;
  scriptSrc?: string;
}): string {
  const { siteKey, name = '', byline = '', scriptSrc = 'https://aurit.us/embed.js' } = params;
  return `<script\n  src="${scriptSrc}"\n  data-babulus-site-key="${siteKey}"\n  data-babulus-name="${name}"\n  data-babulus-byline="${byline}"\n></script>`;
}
