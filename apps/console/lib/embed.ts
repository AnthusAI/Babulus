/**
 * Embed snippet generation for Babulus sites.
 * Ported from packages/speech/src/babulus_speech/embed.py:format_embed_snippet
 */

export function formatEmbedSnippet(params: {
  siteKey: string;
  name?: string;
  byline?: string;
  scriptSrc?: string;
  apiUrl?: string;
}): string {
  const { siteKey, name = '', byline = '', scriptSrc = 'https://babul.us/embed/v1/babulus.js', apiUrl = '' } = params;
  // The script is served by babul.us, so the narration API address has to be set explicitly.
  const apiAttr = apiUrl ? `\n  data-babulus-api="${apiUrl}"` : '';
  return `<script\n  src="${scriptSrc}"\n  data-babulus-site-key="${siteKey}"${apiAttr}\n  data-babulus-name="${name}"\n  data-babulus-byline="${byline}"\n></script>`;
}
