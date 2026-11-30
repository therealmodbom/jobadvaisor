import { useEffect, useId, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { ROW_BUTTON } from '@/lib/alert'
import { cn } from '@/lib/utils'

/** „Als eigene Anzeige speichern“ for a link that was added to a stored posting: the button asks
 * first (a group with the question, what happens and „Ja, als eigene Anzeige speichern“ /
 * „Abbrechen“) and stores nothing until the user confirms. `name` is the stored posting as
 * „<Titel>“ bei <Firma>, or a general phrase while it is unknown; `onConfirm` runs the store and
 * is the caller's business, as is what happens to the focus once it started. Opening the question
 * puts the focus on its yes button; cancelling brings the button back with the focus on it. The
 * button takes no focus when it first appears. */
export function StoreAsOwn({ name, onConfirm, className }: {
  name: string
  onConfirm: () => void
  className?: string
}) {
  const [confirming, setConfirming] = useState(false)
  const questionId = useId()
  const toggled = useRef(false)
  const focusTarget = useRef<HTMLButtonElement>(null)
  // The pressed button unmounts, so the focus follows to the one that replaces it.
  useEffect(() => { if (toggled.current) focusTarget.current?.focus() }, [confirming])
  const toggle = (open: boolean) => { toggled.current = true; setConfirming(open) }
  if (!confirming) {
    return (
      <Button ref={focusTarget} type="button" size="sm" variant="outline" onClick={() => toggle(true)}
              className={cn(ROW_BUTTON, className)}>
        Als eigene Anzeige speichern
      </Button>
    )
  }
  return (
    <div role="group" aria-labelledby={questionId}
         className="flex w-full flex-col gap-2.5 rounded-[10px] border border-primary bg-positive-soft px-3.5 py-3">
      <p id={questionId}>
        <strong>Als eigene Anzeige speichern?</strong> Der Link wird von {name} gelöst und als
        eigene Anzeige gespeichert. Die Seite wird dafür noch einmal abgerufen.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button ref={focusTarget} type="button" size="sm" className={ROW_BUTTON} onClick={onConfirm}>
          Ja, als eigene Anzeige speichern
        </Button>
        <Button type="button" size="sm" variant="outline" onClick={() => toggle(false)} className={ROW_BUTTON}>
          Abbrechen
        </Button>
      </div>
    </div>
  )
}
