// Must match backend/app/api/sessions.py and backend/app/agents/gm_prompt.py.
export const MAX_QUESTION_CHARS = 1000
export const MAX_REASONING_CHARS = 2000

// Counts code points like Python's len(), not UTF-16 units.
export const charCount = (text: string) => [...text].length
