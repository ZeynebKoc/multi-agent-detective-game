import { type ReactNode, useEffect, useRef } from 'react'

type Props = {
  label: string
  onClose: () => void
  className?: string
  children: ReactNode
}

export default function Modal({ label, onClose, className, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  return (
    <dialog ref={ref} aria-label={label} className={className} onClose={onClose}>
      {children}
    </dialog>
  )
}
