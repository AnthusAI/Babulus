/** The first non-empty line of a narration's text, for list rows. */
export function firstLine(text: string | undefined | null): string {
  return (text ?? "").split(/\r?\n/).map((line) => line.trim()).find(Boolean) ?? "";
}
