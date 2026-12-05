import { useGameStore } from '../game/store'

export default function NotesBox() {
  const notes = useGameStore((s) => s.notes)
  const setNotes = useGameStore((s) => s.setNotes)

  return (
    <section className="flex shrink-0 flex-col gap-2 border-b p-3">
      <h2 className="section-title">
        <label htmlFor="notes">Notlar</label>
        <span className="font-ui text-[0.6875rem] font-normal text-muted not-italic">
          Otomatik kaydedilir
        </span>
      </h2>
      <textarea
        id="notes"
        className="field ruled h-24 resize-none"
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
      />
    </section>
  )
}
