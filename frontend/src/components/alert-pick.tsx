import { useId, type ReactNode } from 'react'
import { Info, Lock } from 'lucide-react'
import type { AlertEntry } from '@/api'
import { Badge, OriginalLink } from '@/components/posting'
import { Button } from '@/components/ui/button'
import { locked as isLocked, PANEL, resolutionReason, ROW, ROW_BUTTON } from '@/lib/alert'
import type { StartError } from '@/lib/alert-run'
import { handMark } from '@/lib/unsettled-links'
import { cn, isWebUrl } from '@/lib/utils'

/** A hint above the pick list, in the muted box of the intake view. */
export function Note({ children }: { children: ReactNode }) {
  return (
    <div role="note" className="flex items-start gap-2.5 rounded-[10px] bg-muted px-3.5 py-3 text-[15px]">
      <Info className="mt-0.5 size-[18px] flex-none" aria-hidden="true" />
      <span>{children}</span>
    </div>
  )
}

/** A panel with a heading and a sentence for a state without a list: nothing found, held, lost.
 * `danger` makes it an alert; `children` are its actions. */
export function Notice({ title, text, Icon, danger = false, children }: {
  title: string
  text: string
  Icon: typeof Info
  danger?: boolean
  children: ReactNode
}) {
  const headingId = useId()
  return (
    <section role={danger ? 'alert' : undefined} aria-labelledby={headingId}
             className={cn(PANEL, danger && 'border-danger bg-danger-soft')}>
      <div className="flex items-start gap-2.5">
        <Icon className={cn('mt-0.5 size-[22px] flex-none', danger && 'text-danger')} aria-hidden="true" />
        <div>
          <h2 id={headingId} className="text-lg font-bold">{title}</h2>
          <p className="mt-1">{text}</p>
        </div>
      </div>
      {children}
    </section>
  )
}

/** What any route that needs the list of open links says when the file is invalid (503). */
export const UNREADABLE_LIST_FILE = 'Die Liste der offenen Links (unsettled-links.json) ist nicht lesbar.'

/** What a run start, a pick list's finish and the add of a link say when the list is invalid
 * (503): `UNREADABLE_LIST_FILE` and that nothing was added. The list view's own actions use
 * `UNREADABLE_LIST_FILE` alone. */
export const UNREADABLE_LIST = `${UNREADABLE_LIST_FILE} Es wurde nichts hinzugefügt.`

/** The notice of a run that could not start (`error`: the start's `StartError`); `keeps` names what
 * stays for another try („Die Auswahl“ of a pick list, „Die Liste“ of the open links). The
 * unreadable list says so and that nothing was added. */
export function StartFailed({ error = 'failed', keeps = 'Die Auswahl' }: { error?: StartError; keeps?: string }) {
  return (
    <p role="alert" className="rounded-xl border border-danger bg-danger-soft px-4 py-3">
      {error === 'unreadable'
        ? UNREADABLE_LIST
        : `Der Lauf konnte nicht gestartet werden. Ist der Server erreichbar? ${keeps} bleibt, du kannst es noch einmal versuchen.`}
    </p>
  )
}

/** The link „In „Offene Links“ ansehen“ to the source tab where the user can undo a hand outcome.
 * It sits beside the mark of a hand-settled link: in the pick list, a run's row and the results
 * of „Anzeige hinzufügen“. */
export function OpenLinksAnchor({ className }: { className?: string }) {
  return <a href="#/offene-links" className={cn('text-[15px] text-primary underline', className)}>In „Offene Links“ ansehen</a>
}

/** One entry of the pick list: a checkbox named by the title, the cleaned link, and what keeps
 * the entry from being picked or preselected (a copy of a link another mail offers names that
 * mail; a link settled by hand shows its mark and the link to „Offene Links“). `id` is the
 * checkbox's ID, unique in the page; the reason below it gets `<id>-why`. A stored entry shows
 * „Schon gespeichert“ only, also when its link is settled by hand. */
export function PickRow({ entry, id, checked, onToggle, onText }: {
  entry: AlertEntry
  id: string
  checked: boolean
  onToggle: () => void
  onText: () => void
}) {
  const locked = isLocked(entry)
  const why = `${id}-why`
  return (
    <li className={cn(ROW, locked && 'bg-background')}>
      <input type="checkbox" id={id} checked={checked && !locked} disabled={locked}
             aria-describedby={locked || entry.login_walled ? why : undefined} onChange={onToggle}
             className="mt-0.5 size-[22px] flex-none accent-primary disabled:cursor-not-allowed disabled:opacity-50" />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <label htmlFor={id} className="font-bold">{entry.title || entry.url || 'Eintrag ohne Titel'}</label>
        {isWebUrl(entry.url)
          ? <OriginalLink url={entry.url} label={entry.url} name={entry.title} className="self-start font-mono text-sm" />
          : entry.url && <span className="font-mono text-sm break-all text-muted-foreground">{entry.url}</span>}
        {entry.resolution_error && (
          <>
            <Badge className="self-start bg-muted text-foreground">Kein Stellenlink</Badge>
            <span id={why} className="text-sm text-muted-foreground">{resolutionReason(entry.resolution_error)}</span>
            <Button type="button" size="sm" variant="outline" onClick={onText}
                    className={cn(ROW_BUTTON, 'sm:self-start')}>Text einfügen</Button>
          </>
        )}
        {entry.duplicate && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <Badge id={why} className="bg-muted text-foreground">Schon gespeichert</Badge>
            <a href={`#/anzeigen/${encodeURIComponent(entry.duplicate.posting_id)}`}
               className="text-[15px] text-primary underline">Gespeicherte Anzeige ansehen</a>
          </div>
        )}
        {entry.settled && !entry.duplicate && (
          <>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
              <Badge className="bg-muted text-foreground">{handMark(entry.settled.outcome)}</Badge>
              <OpenLinksAnchor />
            </div>
            <span id={why} className="text-sm text-muted-foreground">
              Von dir erledigt: Der Link wird nicht abgerufen, bis du den Ausgang unter „Offene Links“ rückgängig machst.
            </span>
          </>
        )}
        {entry.login_walled && !entry.duplicate && !entry.settled && !entry.offered_in && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <Badge className="bg-muted text-foreground">
              <Lock className="size-4" aria-hidden="true" />Seite mit Login-Pflicht
            </Badge>
            <span id={why} className="text-sm text-muted-foreground">
              Nicht vorausgewählt: Die Seite selbst wird nicht abgerufen, die Anzeige wird über eine Websuche gesucht.
            </span>
          </div>
        )}
        {entry.offered_in && !entry.duplicate && !entry.settled && !entry.ambiguous && (
          <span id={why} className="text-sm text-muted-foreground">
            Auch in der Mail von {entry.offered_in.sender || 'Unbekannter Absender'}, „{entry.offered_in.subject || 'ohne Betreff'}“.
            Dort auswählbar.
          </span>
        )}
        {entry.ambiguous && !entry.duplicate && !entry.settled && (
          <>
            <Badge className="self-start bg-muted text-foreground">Link nicht eindeutig</Badge>
            <span id={why} className="text-sm text-muted-foreground">
              Mehrere Stellen der Mail führen über dieselbe Adresse. Über diesen Link lässt sich die Anzeige nicht
              hinzufügen. Füge ihren Text ein.
            </span>
            <Button type="button" size="sm" variant="outline" onClick={onText}
                    className={cn(ROW_BUTTON, 'sm:self-start')}>Text einfügen</Button>
          </>
        )}
      </div>
    </li>
  )
}
