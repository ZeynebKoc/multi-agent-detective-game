import { useGameStore } from '../game/store'

export default function NotesBox() {
  const notes = useGameStore((s) => s.notes)
  const setNotes = useGameStore((s) => s.setNotes)

  return (
    <section className="flex shrink-0 flex-col gap-2 border-b p-3">
      <h2 className="text-lg">
        <label htmlFor="notes">Notlar</label>
      </h2>
      <textarea
        id="notes"
        className="h-24 resize-none border p-2"
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
      />
    </section>
  )
}
