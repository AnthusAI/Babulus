import { DEFAULT_VOICE_ID } from "./embed";

/**
 * The voices a site can choose from. There is no voice API yet, so this short list is configuration. These are
 * Kokoro voices, which the local worker and the cloud both render; the first is the default. The API accepts any
 * well-formed voice id, so growing this list needs no API change.
 */
export type NarrationVoice = { id: string; label: string };

export const NARRATION_VOICES: readonly NarrationVoice[] = [
  { id: DEFAULT_VOICE_ID, label: "Heart (American, female), the default" },
  { id: "af_bella", label: "Bella (American, female)" },
  { id: "af_nicole", label: "Nicole (American, female)" },
  { id: "am_adam", label: "Adam (American, male)" },
  { id: "am_michael", label: "Michael (American, male)" },
  { id: "bf_emma", label: "Emma (British, female)" },
  { id: "bm_george", label: "George (British, male)" },
];

export function voiceLabel(id: string): string {
  return NARRATION_VOICES.find((voice) => voice.id === id)?.label ?? id;
}
