/** Splits a reply into subtitle chunks of at most `maxChars`, preferring sentence, then clause, then word breaks. */
export function splitCaption(text: string, maxChars = 120): string[] {
  const clean = text.replace(/\s+/g, " ").trim();
  if (!clean) return [];
  const sentences = clean.match(/[^.!?…]+(?:[.!?…]+["')\]]*|$)\s*/g) ?? [clean];
  const pieces = sentences.flatMap((sentence) => breakLong(sentence.trim(), maxChars));
  return pieces.reduce<string[]>((chunks, piece) => {
    const last = chunks.at(-1);
    return last !== undefined && last.length + 1 + piece.length <= maxChars
      ? [...chunks.slice(0, -1), `${last} ${piece}`]
      : [...chunks, piece];
  }, []);
}

function breakLong(sentence: string, maxChars: number): string[] {
  if (sentence.length <= maxChars) return [sentence];
  // Clauses first (after commas, dashes, semicolons), then single words.
  const parts = sentence.split(/(?<=[,;:—–])\s+|\s+(?=—)/);
  const units = parts.length > 1 ? parts : sentence.split(" ");
  return units.reduce<string[]>((out, unit) => {
    const last = out.at(-1);
    return last !== undefined && last.length + 1 + unit.length <= maxChars
      ? [...out.slice(0, -1), `${last} ${unit}`]
      : [...out, ...(unit.length > maxChars && parts.length > 1 ? breakLong(unit, maxChars) : [unit])];
  }, []);
}

/** Index of the chunk being spoken at `progress` (0..1), assuming speech time is proportional to length. */
export function chunkAt(chunks: readonly string[], progress: number): number {
  const total = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
  if (!total) return 0;
  let spoken = Math.max(0, Math.min(1, progress)) * total;
  for (let i = 0; i < chunks.length; i += 1) {
    spoken -= chunks[i].length;
    if (spoken < 0) return i;
  }
  return chunks.length - 1;
}

/** Comfortable reading time for one chunk when there is no audio to follow. */
export function readingMs(chunk: string): number {
  return Math.max(2200, chunk.length * 60);
}
