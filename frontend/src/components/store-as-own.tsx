import { useId, useState } from 'react'
import { Button } from '@/components/ui/button'
import { ROW_BUTTON } from '@/lib/alert'
import { cn } from '@/lib/utils'

/** „Als eigene Anzeige speichern“ for a link that was added to a stored posting: the button asks
 * first (a group with the question, what happens and „Ja, als eigene Anzeige speichern“ /
 * „Abbrechen“) and stores nothing until the user confirms. `name` is the stored posting as
 * „<Titel>“ bei <Firma>, or a general phrase while it is unknown; `onConfirm` runs the store and
 * is the caller's business, as is what happens to the focus once it started. Cancelling brings
 * the button back. */
export function StoreAsOwn({ name, onConfirm, className }: {
  name: string
  onConfirm: () => void
  className?: string
}) {
  const [confirming, setConfirming] = useState(false)
  const questionId = useId()
  if (!confirming) {
    return (
      <Button type="button" size="sm" variant="outline" onClick={() => setConfirming(true)}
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
        <Button type="button" size="sm" className={ROW_BUTTON} onClick={onConfirm}>
          Ja, als eigene Anzeige speichern
        </Button>
        <Button type="button" size="sm" variant="outline" onClick={() => setConfirming(false)} className={ROW_BUTTON}>
          Abbrechen
        </Button>
      </div>
    </div>
  )
}
