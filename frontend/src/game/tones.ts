const PERSON_TONES = ['#7a5a3c', '#5c4a3a', '#8a6440', '#4f3f33']

export const VICTIM_TONE = '#3b2a1e'

export function personTone(index: number): string {
  return PERSON_TONES[index % PERSON_TONES.length]
}
