/**
 * The embed snippet a site pastes into its pages. Moved from the old operator console; the page script is hosted by
 * babul.us itself, so the snippet has to say where the narration API is.
 */

export const EMBED_SCRIPT_SRC = "https://babul.us/embed/v1/babulus.js";
export const DEFAULT_VOICE_ID = "af_heart";

export type EmbedSnippetParams = {
  siteKey: string;
  name?: string;
  byline?: string;
  scriptSrc?: string;
  /** The narration API address. Written as `data-babulus-api`; left out only when there is none to give. */
  apiUrl?: string;
  /** The site's voice. The default voice is the embed's own default, so it is not written. */
  voiceId?: string;
};

export function formatEmbedSnippet(params: EmbedSnippetParams): string {
  const { siteKey, name, byline, scriptSrc = EMBED_SCRIPT_SRC, apiUrl = "", voiceId } = params;
  const apiAttribute = apiUrl ? `\n  data-babulus-api="${apiUrl}"` : "";
  const voiceAttribute = voiceId && voiceId !== DEFAULT_VOICE_ID ? `\n  data-babulus-voice="${voiceId}"` : "";
  // The embed falls back to the page's title for the name and the page's host for the byline, so they are only written
  // when given.
  const nameAttribute = name ? `\n  data-babulus-name="${name}"` : "";
  const bylineAttribute = byline ? `\n  data-babulus-byline="${byline}"` : "";
  return `<script\n  src="${scriptSrc}"\n  data-babulus-site-key="${siteKey}"${apiAttribute}${voiceAttribute}${nameAttribute}${bylineAttribute}\n></script>`;
}
