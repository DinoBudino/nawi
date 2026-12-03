/** Lower case without accents, for search: "Víctor" matches "victor". */
export function normalize(text: string): string {
  return text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()
}
