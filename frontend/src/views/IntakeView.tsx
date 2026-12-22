import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Check, CircleAlert, CircleSlash, Flag, LoaderCircle, ShieldAlert, ShieldCheck, ShieldOff, Upload, X } from 'lucide-react'
import { api, ApiError, type Attempt, type BatchResult, type HandOutcome, type IntakeAnswer, type Posting } from '@/api'
import { OpenLinksAnchor, UNREADABLE_LIST } from '@/components/alert-pick'
import { AttemptList } from '@/components/attempts'
import { CountBadge } from '@/components/count-badge'
import { OriginalLink, PostingFields } from '@/components/posting'
import { Similarity } from '@/components/similarity'
import { StoreAsOwn } from '@/components/store-as-own'
import { AlertMailView } from '@/views/AlertMailView'
import { MailboxView } from '@/views/MailboxView'
import { ImportView } from '@/views/ImportView'
import { UnsettledLinksView } from '@/views/UnsettledLinksView'
import { ErrorWithRetry, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { Input, Textarea } from '@/components/ui/input'
import { categoryNames } from '@/lib/german'
import { countOf, handMark, isUnreadable, type NamedEntry, notifyUnsettledLinks, UNREADABLE_ERROR, useUnsettledLinks } from '@/lib/unsettled-links'
import { cn } from '@/lib/utils'

type Source = 'url' | 'text' | 'pdf' | 'mail' | 'mailbox'
type Status =
  | { kind: 'idle' }
  | { kind: 'running' }
  | { kind: 'failed'; attempts: Attempt[]; forced: boolean }
  | { kind: 'closed'; attempts: Attempt[] }
  | { kind: 'settled'; outcome: HandOutcome }
  | { kind: 'error'; message: string }
  | { kind: 'done'; answer: IntakeAnswer; link: string | null; forced: boolean; entry: NamedEntry | null }
  | { kind: 'batch'; results: BatchResult[] }

const SOURCES: [Source, string][] = [['url', 'Link(s)'], ['text', 'Text einfügen'], ['pdf', 'PDF'], ['mail', 'Alert-Mail'], ['mailbox', 'Postfach']]

/** German text for a failed intake request; the API's own detail is English and stays out. An
 * invalid list of open links (503) says so (`UNREADABLE_LIST`), and so do an add for an open link
 * that a run still has to fetch (409 `link in run`) and an unreadable policy pack (503). */
function intakeError(error: unknown): string {
  if (!(error instanceof ApiError) || error.status === 0) return 'Der Server ist nicht erreichbar.'
  if (isUnreadable(error)) return UNREADABLE_LIST
  if (error.error === 'link in run') return 'Ein Lauf ruft diesen Link gerade ab. Danach kannst du den Text hinzufügen.'
  if (error.error === 'policy pack unreadable') return 'Die Regeln (policy-pack.json) sind nicht lesbar. Es wurde nichts hinzugefügt.'
  if (error.error === 'no posting text') return 'Darin wurde kein Anzeigentext gefunden.'
  if (error.error === 'invalid request') {
    return 'Die Eingabe wurde nicht angenommen. Ein Link muss mit http:// oder https:// beginnen.'
  }
  return 'Beim Speichern ist ein Fehler aufgetreten.'
}

/** The intake view: submit a posting by link (several at once, one per line), text or PDF, or by a
 * pasted job alert mail (the source "Alert-Mail", `AlertMailView`) or a check of the mailbox (the
 * source "Postfach", `MailboxView`), check the fields the app
 * filled, release a flagged posting, and edit the hosts that are never fetched anonymously.
 * With `list` (route `#/importieren`) it shows the source "Liste", the list import
 * (`ImportView`); with `open` (route `#/offene-links`) the source "Offene Links", whose count
 * (`useUnsettledLinks`) is a badge on its button. The views stay mounted while another source
 * shows, so an import or an alert run keeps polling; choosing "Liste" or "Offene Links" or
 * leaving them changes the route.
 *
 * „Text einfügen“ or „PDF hochladen“ of an entry of „Offene Links“ or of a failed run entry opens
 * the text or PDF form with that entry named (`openFor`, `EntryNote`): the text and the file are
 * cleared and the field takes the focus, and the add sends `open_link` or `locked_title`, so the
 * entry leaves the list. Switching between „Text einfügen“ and „PDF“ keeps the entry; another
 * source, „Zuordnung lösen“ and a successful add end it. A failed add keeps it with the text and
 * the file, for „Erneut versuchen“. */
export function IntakeView({ list = false, open = false }: { list?: boolean; open?: boolean }) {
  const [source, setSource] = useState<Source>('url')
  const chosen: Source | 'list' | 'open' = list ? 'list' : open ? 'open' : source
  const unsettled = useUnsettledLinks(chosen === 'open')
  const [url, setUrl] = useState('')
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  /** Remounts the file input, so a cleared `file` also clears the chosen file it shows. */
  const [fileKey, setFileKey] = useState(0)
  const [named, setNamed] = useState<NamedEntry | null>(null)
  /** The field that takes the focus once the form shows, after it was opened for an entry. */
  const focusField = useRef<'text' | 'pdf' | null>(null)
  const [status, setStatus] = useState<Status>({ kind: 'idle' })
  const running = status.kind === 'running'
  const forced = useRef<FormData | null>(null) // the add of a link as its own posting, kept for its retry

  /** Posts one posting (`POST /postings`) and shows its answer or why it failed. `form` holds a
   * `url`, `text` or `file`; a link stored as its own posting adds `force`. `entry` is the entry
   * of „Offene Links“ the add names: a successful add ends the naming and reads the list again. */
  async function send(form: FormData, entry: NamedEntry | null = null) {
    setStatus({ kind: 'running' })
    try {
      const answer = await api<IntakeAnswer>('/postings', { method: 'POST', form })
      setStatus({ kind: 'done', answer, link: form.get('url') as string | null, forced: form.has('force'), entry })
      if (entry) {
        setNamed(null)
        notifyUnsettledLinks()
      }
    } catch (error) {
      const settled = error instanceof ApiError && error.error === 'settled by hand' ? error.body.settled as { outcome: HandOutcome } | undefined : undefined
      if (settled) {
        setStatus({ kind: 'settled', outcome: settled.outcome })
        return
      }
      if (!(error instanceof ApiError && error.error === 'posting not found')) {
        setStatus({ kind: 'error', message: intakeError(error) })
        return
      }
      const attempts = (error.body.attempts as Attempt[]) ?? []
      setStatus(error.body.closed === true ? { kind: 'closed', attempts }
        : { kind: 'failed', attempts, forced: form.has('force') })
    }
  }

  /** Stores `link`, a duplicate by text that was added to a stored posting, as its own posting. */
  function storeAsOwn(link: string) {
    if (running) return
    const form = new FormData()
    form.set('url', link)
    form.set('force', 'true')
    forced.current = form
    void send(form)
  }

  async function submit(event?: FormEvent) {
    event?.preventDefault()
    if (running) return
    forced.current = null
    const links = url.split('\n').map((line) => line.trim()).filter(Boolean)
    const form = new FormData()
    if (source === 'url' && links.length > 1) {
      setStatus({ kind: 'running' })
      try {
        const { results } = await api<{ results: BatchResult[] }>('/postings/batch',
                                                                   { method: 'POST', json: { urls: links } })
        setStatus({ kind: 'batch', results })
      } catch (error) {
        setStatus({ kind: 'error', message: intakeError(error) })
      }
      return
    }
    if (source === 'url' && links.length === 1) form.set('url', links[0])
    else if (source === 'text' && text.trim()) form.set('text', text)
    else if (source === 'pdf' && file) form.set('file', file)
    else return
    const entry = source === 'url' ? null : named
    if (entry?.url) form.set('open_link', entry.url)
    else if (entry) form.set('locked_title', entry.title)
    await send(form, entry)
  }

  /** The retry of a failed add: a link stored as its own posting goes out forced again, anything else is submitted anew. */
  const retry = () => forced.current ? void send(forced.current) : void submit()

  /** Shows the source `next`. A source button keeps the named entry only between „Text einfügen“
   * and „PDF“; `keep` false ends it whatever the source. */
  function switchTo(next: Source, keep = true) {
    if (list || open) window.location.assign('#/hinzufuegen')
    const textual = (choice: Source | 'list' | 'open') => choice === 'text' || choice === 'pdf'
    if (!keep || !textual(chosen) || !textual(next)) setNamed(null)
    setSource(next)
    setStatus({ kind: 'idle' })
  }

  /** Opens the text or PDF form from another view: with `entry` (an entry of „Offene Links“ or a
   * failed run entry with a link) it is named, the text and the file are cleared and the field
   * takes the focus; without one the form names no entry. */
  function openFor(next: 'text' | 'pdf', entry?: NamedEntry) {
    switchTo(next, false)
    if (!entry) return
    setNamed(entry)
    setText('')
    setFile(null)
    setFileKey((key) => key + 1)
    focusField.current = next
  }
  const onText = (entry?: NamedEntry) => openFor('text', entry)
  const onPdf = (entry?: NamedEntry) => openFor('pdf', entry)

  useEffect(() => {
    if (focusField.current === null || chosen !== focusField.current) return
    document.getElementById(focusField.current === 'text' ? 'posting-text' : 'posting-pdf')?.focus()
    focusField.current = null
  })

  const submitLabel = running ? 'Wird hinzugefügt…' : 'Hinzufügen'
  return (
    <div className="mx-auto flex max-w-[760px] flex-col gap-6">
      <div>
        <h1 className="text-3xl leading-tight font-bold tracking-tight">Anzeige hinzufügen</h1>
        <p className="mt-1.5 text-muted-foreground">
          Gib einen Link, den Anzeigentext oder ein PDF an, füge eine Alert-Mail ein, prüfe dein
          Postfach oder importiere eine ganze Liste. Titel, Firma und Ort werden ausgefüllt, du prüfst sie danach.
        </p>
      </div>

      <div role="group" aria-label="Quelle der Anzeige"
           className="inline-flex flex-wrap gap-1 self-start rounded-[10px] bg-muted p-1">
        {[...SOURCES, ['open', 'Offene Links'] as const, ['list', 'Liste'] as const].map(([id, label]) => (
          <button key={id} type="button" aria-pressed={chosen === id} disabled={running}
                  onClick={() => id === 'list' ? window.location.assign('#/importieren')
                    : id === 'open' ? window.location.assign('#/offene-links') : switchTo(id)}
                  className={cn('min-h-10 rounded-[7px] px-3.5 disabled:opacity-60',
                    chosen === id ? 'bg-card font-bold text-foreground shadow-card'
                      : 'font-medium text-muted-foreground')}>
            {label}{id === 'open' && <CountBadge count={countOf(unsettled)} />}
          </button>
        ))}
      </div>

      <div hidden={chosen !== 'list'}><ImportView /></div>

      <div hidden={chosen !== 'mail'}>
        <AlertMailView onUrl={() => switchTo('url', false)} onText={onText} onPdf={onPdf} />
      </div>

      <div hidden={chosen !== 'mailbox'}>
        <MailboxView active={chosen === 'mailbox'} onText={onText} onPdf={onPdf} />
      </div>

      <div hidden={chosen !== 'open'}>
        <UnsettledLinksView state={unsettled} onText={onText} onPdf={onPdf} />
      </div>

      <div hidden={chosen !== 'url' && chosen !== 'text' && chosen !== 'pdf'} className="flex flex-col gap-6">
        <form onSubmit={submit} className="flex flex-col gap-4 rounded-xl border bg-card p-5 shadow-card">
          {source === 'url' && (
            <div className="flex flex-col gap-1.5">
              <label htmlFor="posting-url" className="font-bold">Link zur Anzeige</label>
              <Textarea id="posting-url" rows={3} placeholder="https://" value={url} disabled={running}
                        aria-describedby="posting-url-hint" onChange={(event) => setUrl(event.target.value)} />
              <span id="posting-url-hint" className="text-[13px] text-muted-foreground">
                Mehrere Links gehen auf einmal: einer pro Zeile.
              </span>
              <Button type="submit" disabled={running} className="self-start">{submitLabel}</Button>
            </div>
          )}
          {named && (source === 'text' || source === 'pdf') && (
            <EntryNote entry={named} onDetach={() => setNamed(null)} />
          )}
          {source === 'text' && (
            <div className="flex flex-col gap-1.5">
              <label htmlFor="posting-text" className="font-bold">Anzeigentext</label>
              <Textarea id="posting-text" rows={8} value={text} disabled={running}
                        placeholder="Füge die ganze Anzeige ein, mit Firma und Ort, falls sie darin stehen."
                        onChange={(event) => setText(event.target.value)} />
              <Button type="submit" disabled={running} className="self-start">{submitLabel}</Button>
            </div>
          )}
          {source === 'pdf' && (
            <div className="flex flex-col items-start gap-2.5 rounded-xl border-2 border-dashed p-6">
              <label htmlFor="posting-pdf" className="inline-flex items-center gap-2 font-bold">
                <Upload className="size-5" aria-hidden="true" />Anzeige als PDF
              </label>
              <input key={fileKey} id="posting-pdf" type="file" accept="application/pdf" disabled={running}
                     onChange={(event) => setFile(event.target.files?.[0] ?? null)} className="text-[15px]" />
              <p className="text-sm text-muted-foreground">
                Praktisch, wenn die Jobseite einen Login verlangt. Drucke die Anzeige im Browser als PDF.
              </p>
              <Button type="submit" disabled={running}>{submitLabel}</Button>
            </div>
          )}

          {running && (
            <div role="status" className="flex items-center gap-3 rounded-[10px] bg-muted px-4 py-3.5">
              <LoaderCircle className="size-5 flex-none motion-safe:animate-spin" aria-hidden="true" />
              <span>
                <strong>Anzeige wird hinzugefügt.</strong> Ein Link kann bis zu einer Minute dauern: Die
                Seite wird abgerufen, wenn nötig in einem Browser, danach werden Titel, Firma und Ort
                ausgefüllt.
              </span>
            </div>
          )}
        </form>

        {status.kind === 'failed' && (
          <FailedLink attempts={status.attempts} onRetry={retry}
                      {...(!status.forced && { onText: () => onText(), onPdf: () => onPdf() })} />
        )}
        {status.kind === 'closed' && <ClosedLink attempts={status.attempts} />}
        {status.kind === 'settled' && <SettledLinkResult outcome={status.outcome} />}
        {status.kind === 'error' && (
          <ErrorWithRetry title="Anzeige konnte nicht hinzugefügt werden" detail={status.message}
                          onRetry={retry} />
        )}
        {status.kind === 'done' && (
          <IntakeResult key={status.answer.posting_id} answer={status.answer} focus={status.forced} entry={status.entry}
                        onOwn={status.link ? () => storeAsOwn(status.link!) : undefined} />
        )}
        {status.kind === 'batch' && (
          <BatchResults results={status.results} onText={() => onText()}
                        onPdf={() => onPdf()} />
        )}
      </div>

      <HostList path="/policy-pack/login-wall-hosts" words={LOGIN_WALL_WORDS} />
      <HostList path="/policy-pack/tracking-hosts" words={TRACKING_WORDS} />
    </div>
  )
}

/** The grey note above the text or PDF field that names the entry of „Offene Links“ the add is
 * for: an open link with its title (or its link, without a title) and the link, which opens in a
 * new tab, or a locked entry with its title. It says that the entry leaves the list once the
 * posting is stored, and for an open link that the posting gets the link unless it is on a
 * tracking host. „Zuordnung lösen“ (`onDetach`) ends the naming and keeps the text. */
function EntryNote({ entry, onDetach }: { entry: NamedEntry; onDetach: () => void }) {
  return (
    <div className="flex flex-col items-start gap-2 rounded-[10px] bg-muted px-3.5 py-3">
      {entry.url ? (
        <>
          <p className="font-bold">{`Für den offenen Link „${entry.title || entry.url}“`}</p>
          <OriginalLink url={entry.url} label={entry.url} name={entry.title} className="font-mono text-sm" />
          <p className="text-[15px]">
            Nach dem Speichern verschwindet er aus „Offene Links“. Die Anzeige bekommt diesen Link, außer er liegt auf einem
            Tracking-Host.
          </p>
        </>
      ) : (
        <>
          <p className="font-bold">{`Für den Eintrag „${entry.title}“ ohne Link`}</p>
          <p className="text-[15px]">Nach dem Speichern verschwindet er aus „Offene Links“.</p>
        </>
      )}
      <Button type="button" size="sm" variant="outline" onClick={onDetach}>Zuordnung lösen</Button>
    </div>
  )
}

/** The outcome of a link whose posting is gone (`POST /postings` 422 with `closed: true`): nothing
 * was stored, the attempts show why, and there is no text or PDF option, since the posting no
 * longer exists. Not an alert: a closed posting is a result, not a fault. */
function ClosedLink({ attempts }: { attempts: Attempt[] }) {
  return (
    <section role="status" aria-labelledby="closed-title" className="flex flex-col gap-3.5 rounded-xl border bg-card p-5">
      <div className="flex items-start gap-2.5">
        <CircleSlash className="mt-0.5 size-[22px] flex-none text-muted-foreground" aria-hidden="true" />
        <div>
          <h2 id="closed-title" className="text-lg font-bold">Stelle geschlossen</h2>
          <p className="mt-1">
            Die Anzeige ist nicht mehr ausgeschrieben, und eine andere Quelle hat sie auch nicht. Es wurde nichts
            gespeichert. Diese Versuche wurden gemacht:
          </p>
        </div>
      </div>
      <AttemptList attempts={attempts} className="ml-8" />
    </section>
  )
}

/** The outcome of a link the user settled by hand (`POST /postings` 409 `settled by hand`): the app
 * fetched nothing and stored nothing, the mark says which outcome the user set, and the link leads
 * to „Offene Links“, where „Rückgängig“ opens the link again. Not an alert, like `ClosedLink`. */
function SettledLinkResult({ outcome }: { outcome: HandOutcome }) {
  return (
    <section role="status" aria-labelledby="settled-title" className="flex flex-col gap-3.5 rounded-xl border bg-card p-5">
      <div className="flex items-start gap-2.5">
        <Flag className="mt-0.5 size-[22px] flex-none text-muted-foreground" aria-hidden="true" />
        <div>
          <h2 id="settled-title" className="text-lg font-bold">{handMark(outcome)}</h2>
          <p className="mt-1">
            Es wurde nichts abgerufen und nichts gespeichert. Die App ruft diesen Link nicht ab, bis du den Ausgang
            rückgängig machst.
          </p>
        </div>
      </div>
      <OpenLinksAnchor className="ml-8 self-start" />
    </section>
  )
}

/** The failure of a link no attempt could read: the attempts, and the text and PDF options. Without
 * `onText` and `onPdf` (a link stored as its own posting, whose text is already stored) it says the
 * link stays with the stored posting and offers only the retry. */
function FailedLink({ attempts, onText, onPdf, onRetry }: {
  attempts: Attempt[]
  onText?: () => void
  onPdf?: () => void
  onRetry: () => void
}) {
  const walled = attempts.some((attempt) => attempt.step === 'login_wall')
  return (
    <section role="alert" className="flex flex-col gap-3.5 rounded-xl border border-danger bg-danger-soft p-5">
      <div className="flex items-start gap-2.5">
        <CircleAlert className="mt-0.5 size-[22px] flex-none text-danger" aria-hidden="true" />
        <div>
          <h2 className="text-lg font-bold">Anzeige konnte nicht gelesen werden</h2>
          <p className="mt-1">
            {walled ? 'Der Link führt zu einer Seite mit Login-Pflicht. ' : ''}Diese Versuche wurden gemacht:
          </p>
        </div>
      </div>
      <AttemptList attempts={attempts} className="ml-8" />
      <p className="ml-8">
        {onText ? 'Füge stattdessen den Text ein oder lade ein PDF hoch.' : 'Der Link bleibt bei der gespeicherten Anzeige.'}
      </p>
      <div className="ml-8 flex flex-wrap gap-2">
        {onText && <Button type="button" onClick={onText}>Text einfügen</Button>}
        {onPdf && <Button type="button" variant="outline" onClick={onPdf}>PDF hochladen</Button>}
        <Button type="button" variant="outline" onClick={onRetry}>Link erneut versuchen</Button>
      </div>
    </section>
  )
}

const OUTCOMES = { stored: 'Hinzugefügt', duplicate: 'Schon gespeichert', closed: 'Stelle geschlossen', failed: 'Nicht gelesen' }

/** The outcome word of a batch result: a duplicate by text added its link to the stored posting, a
 * link the user settled by hand says so (`handMark`). */
function outcomeWord(result: BatchResult): string {
  if (result.outcome === 'settled') return handMark(result.settled.outcome)
  return result.outcome === 'duplicate' && result.duplicate_by !== 'url'
    ? 'Schon gespeichert, Link übernommen' : OUTCOMES[result.outcome]
}

/** The outcome of each link of a batch: stored or duplicate with a link to the posting's page,
 * closed with the attempts made (no text or PDF option: the posting is gone), failed with the
 * attempts and the text and PDF options, a link settled by hand with its mark and the link to
 * „Offene Links“ (not fetched, not counted as stored). A closed, settled or failed link never
 * hides the rest. */
function BatchResults({ results, onText, onPdf }: {
  results: BatchResult[]
  onText: () => void
  onPdf: () => void
}) {
  const failed = results.filter((result) => result.outcome === 'failed').length
  const closed = results.filter((result) => result.outcome === 'closed').length
  const settled = results.filter((result) => result.outcome === 'settled').length
  const notStored = failed + closed + settled
  const notes = [
    closed > 0 && (closed === 1 ? 'eine Stelle ist geschlossen' : `${closed} Stellen sind geschlossen`),
    settled > 0 && (settled === 1 ? 'ein Link ist von dir erledigt' : `${settled} Links sind von dir erledigt`),
    failed > 0 && `bei ${failed === 1 ? 'einem Link' : `${failed} Links`} hat das Lesen nicht geklappt`,
  ].filter(Boolean).join(', ').replace(/^./, (first) => first.toUpperCase())
  return (
    <section aria-labelledby="batch-title" className="flex flex-col gap-3.5 rounded-xl border bg-card p-5">
      <div>
        <h2 id="batch-title" className="text-lg font-bold">
          {results.length - notStored} von {results.length} Links gespeichert
        </h2>
        {notes && (
          <p className="mt-1 text-muted-foreground">
            {notes}.{results.length > notStored && ' Die anderen sind gespeichert.'}
          </p>
        )}
      </div>
      <ul aria-label="Ergebnis je Link" className="flex flex-col gap-3">
        {results.map((result, index) => (
          <li key={index} className={cn('flex flex-col gap-2 rounded-[10px] border px-4 py-3',
                                        result.outcome === 'failed' && 'border-danger bg-danger-soft')}>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <strong className="inline-flex items-center gap-1.5">
                {result.outcome === 'failed'
                  ? <CircleAlert className="size-4 text-danger" aria-hidden="true" />
                  : result.outcome === 'closed'
                    ? <CircleSlash className="size-4 text-muted-foreground" aria-hidden="true" />
                    : result.outcome === 'settled'
                      ? <Flag className="size-4 text-muted-foreground" aria-hidden="true" />
                      : <Check className="size-4 text-success" strokeWidth={3} aria-hidden="true" />}
                {outcomeWord(result)}
              </strong>
              <span className="min-w-0 break-all font-mono text-sm">{result.url}</span>
              {result.outcome === 'settled' && <OpenLinksAnchor />}
              {'posting_id' in result && (
                <a href={`#/anzeigen/${encodeURIComponent(result.posting_id)}`}
                   className="text-primary underline">Anzeige ansehen</a>
              )}
            </div>
            {result.outcome === 'closed' && (
              <>
                <p>Nichts gespeichert. Diese Versuche wurden gemacht:</p>
                <AttemptList attempts={result.attempts ?? []} />
              </>
            )}
            {result.outcome === 'failed' && (
              <>
                {result.attempts && result.attempts.length > 0 ? (
                  <>
                    <p>Diese Versuche wurden gemacht:</p>
                    <AttemptList attempts={result.attempts} />
                  </>
                ) : result.error === UNREADABLE_ERROR ? (
                  <p>{UNREADABLE_LIST}</p>
                ) : (
                  <p>Dieser Link wurde nicht angenommen. Er muss mit http:// oder https:// beginnen.</p>
                )}
                <div className="flex flex-wrap gap-2">
                  <Button type="button" size="sm" onClick={onText}>Text einfügen</Button>
                  <Button type="button" size="sm" variant="outline" onClick={onPdf}>PDF hochladen</Button>
                </div>
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

/** A stored posting: its screening state, a release action when flagged, and its title,
 * company and location for correction (`PostingFields`). A duplicate by text of a submitted link
 * (`onOwn` set, since only a link add runs it) says the link was added to the stored posting, with
 * the similarity meter and „Als eigene Anzeige speichern“, which calls `onOwn` once confirmed.
 * `focus` moves the focus to the heading, for a result that replaces the one the user acted on.
 *
 * `entry` is the entry of „Offene Links“ the add named (`EntryOutcome`). A duplicate by text that
 * got the open link says so with the similarity meter, but without „Als eigene Anzeige speichern“. */
function IntakeResult({ answer, focus, entry = null, onOwn }: {
  answer: IntakeAnswer
  focus: boolean
  entry?: NamedEntry | null
  onOwn?: () => void
}) {
  const [posting, setPosting] = useState<Posting>(answer.posting)
  const [releaseError, setReleaseError] = useState(false)
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => { if (focus) heading.current?.focus() }, [focus])
  const byText = answer.duplicate && answer.duplicate_by !== null && answer.duplicate_by !== 'url'
  const linkedByText = byText && Boolean(entry?.url) && answer.entry?.linked === true
  const added = byText && (onOwn !== undefined || linkedByText)

  async function patch(body: object): Promise<Posting> {
    const updated = await api<{ posting: Posting }>(`/postings/${answer.posting_id}`,
                                                    { method: 'PATCH', json: body })
    setPosting(updated.posting)
    return updated.posting
  }

  async function release() {
    setReleaseError(false)
    try {
      await patch({ release: true })
    } catch {
      setReleaseError(true)
    }
  }

  const guard = posting.guard
  return (
    <section aria-labelledby="result-title" className="flex flex-col gap-4 rounded-xl border bg-card p-5">
      <div className="flex items-start gap-2.5">
        <span className="inline-flex size-7 flex-none items-center justify-center rounded-full bg-success-soft text-success">
          <Check className="size-4" strokeWidth={3} aria-hidden="true" />
        </span>
        <div>
          <h2 id="result-title" ref={heading} tabIndex={-1} className="text-lg font-bold">
            {answer.duplicate ? 'Schon gespeichert' : 'Anzeige hinzugefügt'}
          </h2>
          <p className="mt-0.5 text-muted-foreground">
            {added
              ? `Der Link ist neu, aber der Anzeigentext ${answer.duplicate_by === 'text' ? 'gleicht' : 'ähnelt'} dieser gespeicherten Anzeige. `
                + `Der Link wurde ihr hinzugefügt${answer.reopened ? ', sie ist wieder als verfügbar markiert' : ''}. Das sind die gespeicherten Felder.`
              : answer.duplicate
                ? 'Diese Anzeige wurde schon einmal hinzugefügt, es wurde nichts Neues gespeichert. Das sind die gespeicherten Felder.'
                : 'Prüfe diese drei Felder. Ausschlussregeln lesen sie, eine falsche Firma kann eine Anzeige also verstecken. Das nächste Scoren nimmt sie mit.'}
          </p>
        </div>
      </div>

      {added && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-[10px] bg-muted px-3.5 py-3">
          {typeof answer.similarity === 'number' && <Similarity percent={answer.similarity} />}
          {onOwn && <StoreAsOwn name={`„${posting.title}“ bei ${posting.company}`} onConfirm={onOwn} />}
        </div>
      )}

      {entry && answer.entry && (
        <EntryOutcome entry={entry} outcome={answer.entry} byUrl={answer.duplicate_by === 'url'} linkedByText={linkedByText} />
      )}

      {!answer.screening && !guard ? (
        <div className="flex items-start gap-2.5 rounded-[10px] bg-muted px-3.5 py-3 text-[15px]">
          <ShieldOff className="mt-0.5 size-[18px] flex-none" aria-hidden="true" />
          <p>
            <strong>Inhaltsprüfung ist aus.</strong> Es ist kein Prüfmodell eingerichtet, diese Anzeige
            wurde also nicht geprüft. Beim Scoren wirst du nach ihr gefragt, bevor ein Modell sie liest.
          </p>
        </div>
      ) : guard?.flagged ? (
        <div className="flex flex-col gap-2.5 rounded-[10px] border border-danger bg-danger-soft px-4 py-3.5">
          <div className="flex items-start gap-2.5">
            <ShieldAlert className="mt-0.5 size-5 flex-none text-danger" aria-hidden="true" />
            <div>
              <p>
                <strong>Von der Inhaltsprüfung markiert:</strong>{' '}
                {categoryNames(guard.categories)}.
              </p>
              <p className="mt-1 text-[15px]">
                Die Anzeige ist gespeichert, bleibt aber beim Scoren außen vor. Gib sie nur frei,
                wenn du den Text gelesen hast und es eine normale Anzeige ist.
              </p>
            </div>
          </div>
          {guard.released_at ? (
            <p role="status" className="ml-[30px] inline-flex items-center gap-1.5 font-bold text-success">
              <Check className="size-4" strokeWidth={3} aria-hidden="true" />
              Freigegeben. Das nächste Scoren nimmt sie mit.
            </p>
          ) : (
            <Button type="button" variant="outline" onClick={release}
                    className="ml-[30px] self-start border-danger text-danger">
              Anzeige freigeben
            </Button>
          )}
          {releaseError && (
            <p role="alert" className="ml-[30px] text-danger">Freigeben hat nicht geklappt. Versuch es noch einmal.</p>
          )}
        </div>
      ) : (
        <p className="inline-flex items-center gap-2 text-[15px]">
          <ShieldCheck className="size-[18px] text-success" aria-hidden="true" />
          Inhaltsprüfung ist an. In dieser Anzeige wurde nichts gefunden.
        </p>
      )}

      <PostingFields postingId={answer.posting_id} posting={posting} onSaved={setPosting}>
        <a href={`#/anzeigen/${encodeURIComponent(answer.posting_id)}`} className="text-primary underline">Anzeige ansehen</a>
        {posting.urls[0] && <a href={posting.urls[0]} target="_blank" rel="noreferrer" className="text-primary underline">Anzeige öffnen</a>}
      </PostingFields>
    </section>
  )
}

/** What an add for an entry of „Offene Links“ did with it: for an open link whether the posting
 * got the link, had it already (`byUrl`) or did not get it because it is on a tracking host (then
 * with the link), left out where the duplicate sentence above says it (`linkedByText`); then
 * whether the entry left the list, with the link to „Offene Links“. */
function EntryOutcome({ entry, outcome, byUrl, linkedByText }: {
  entry: NamedEntry
  outcome: { removed: boolean; linked: boolean }
  byUrl: boolean
  linkedByText: boolean
}) {
  return (
    <div className="flex flex-col items-start gap-1.5 text-[15px]">
      {entry.url && !linkedByText && (
        outcome.linked ? <p>{byUrl ? 'Die Anzeige hat diesen Link schon.' : 'Die Anzeige hat den Link bekommen.'}</p> : (
          <>
            <p>Die Anzeige hat den Link nicht bekommen, weil er auf einem Tracking-Host liegt.</p>
            <OriginalLink url={entry.url} label={entry.url} name={entry.title} className="font-mono text-sm" />
          </>
        )
      )}
      <p>
        {outcome.removed ? 'Der Eintrag ist aus „Offene Links“ verschwunden.'
          : 'Der Eintrag steht noch unter „Offene Links“. Entferne ihn dort.'}
      </p>
      <OpenLinksAnchor />
    </div>
  )
}

/** Normalizes what the user typed into a bare host name: no scheme, `www.`, path, port or
 * spaces. A host covers its subdomains, so `www.` would only narrow it. */
function hostName(typed: string): string {
  return typed.trim().toLowerCase().replace(/^[a-z]+:\/\//, '').replace(/^www\./, '')
    .replace(/[/:?#].*$/, '')
}

/** The words of one host list editor: the heading and intro, the list's label and its empty
 * state, the field, add and save buttons and what a save says. `id` prefixes the element IDs,
 * unique in the page. */
type HostWords = {
  id: string; title: string; intro: string; listLabel: string; empty: string
  field: string; add: string; save: string; saved: string
}

const LOGIN_WALL_WORDS: HostWords = {
  id: 'hosts', title: 'Seiten mit Login-Pflicht', listLabel: 'Seiten mit Login-Pflicht',
  intro: 'Links auf diese Seiten werden nicht abgerufen, weil sie nur ein Login-Formular zeigen. Füge dort den Text ein oder lade ein PDF hoch. Eine Anzeige aus einer Alert-Mail mit Tracking-Link liest der Lauf trotzdem, über die Adresse aus diesem Link. Eine Seite schließt ihre Subdomains ein.',
  empty: 'Keine Seiten eingetragen. Jeder Link wird abgerufen.',
  field: 'Neue Seite', add: 'Seite hinzufügen', save: 'Liste speichern',
  saved: 'Gespeichert. Der nächste Link nutzt diese Liste.',
}

const TRACKING_WORDS: HostWords = {
  id: 'tracking', title: 'Tracking-Hosts', listLabel: 'Tracking-Hosts',
  intro: 'Ein Tracking-Host ist der Dienst, über den ein Absender jeden Link seiner Mail leitet, um Klicks zu zählen. Du erkennst ihn daran, dass alle Stellen einer Mail auf denselben Host und Pfad zeigen, etwa trk.example.com/ls/click. Der Host ist der Name zwischen https:// und dem ersten Schrägstrich. Bei Links einer Alert-Mail auf diese Hosts liest die Vorschau die Weiterleitung, ohne die Seite zu laden. Die Vorschau kann beim Anbieter Klicks auslösen. Ein Lauf liest die Anzeige danach über die Adresse, auf die der Link weiterleitet. Die Seite der Anzeige verbucht das als Klick und als Login in deinem Konto. Ein Host schließt seine Subdomains ein.',
  empty: 'Keine Tracking-Hosts eingetragen. Die Vorschau ruft keinen Tracking-Link ab.',
  field: 'Neuer Tracking-Host', add: 'Tracking-Host hinzufügen', save: 'Tracking-Hosts speichern',
  saved: 'Gespeichert. Die nächste Vorschau nutzt diese Liste.',
}

/** The editor for a policy pack's host list, read and saved through `path`
 * (`/policy-pack/login-wall-hosts` or `/policy-pack/tracking-hosts`, the same body). */
function HostList({ path, words }: { path: string; words: HostWords }) {
  const [hosts, setHosts] = useState<string[] | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [typed, setTyped] = useState('')
  const [state, setState] = useState<'clean' | 'dirty' | 'saving' | 'saved' | 'error'>('clean')
  const [invalid, setInvalid] = useState('')

  function load() {
    api<{ hosts: string[] }>(path)
      .then((answer) => setHosts(answer.hosts), () => setLoadFailed(true))
  }
  useEffect(load, [path])

  function change(next: string[]) {
    setHosts(next)
    setState('dirty')
  }

  function add(event: FormEvent) {
    event.preventDefault()
    const host = hostName(typed)
    setTyped('')
    if (host && hosts && !hosts.includes(host)) change([...hosts, host])
  }

  async function save() {
    if (!hosts) return
    setState('saving')
    try {
      setHosts((await api<{ hosts: string[] }>(path, { method: 'PUT', json: { hosts } })).hosts)
      setState('saved')
    } catch (error) {
      setInvalid(error instanceof ApiError && error.error === 'invalid host'
        ? error.detail.replace(/^not a host name: /, '') : '')
      setState('error')
    }
  }

  return (
    <section aria-labelledby={`${words.id}-title`} className="flex flex-col gap-3.5 rounded-xl border bg-card p-5">
      <div>
        <h2 id={`${words.id}-title`} className="text-lg font-bold">{words.title}</h2>
        <p className="mt-1 text-muted-foreground">{words.intro}</p>
      </div>
      {loadFailed ? (
        <ErrorWithRetry title="Liste konnte nicht geladen werden"
                        detail="Der Server ist nicht erreichbar."
                        onRetry={() => { setLoadFailed(false); load() }} />
      ) : hosts === null ? (
        <Loading label="Liste wird geladen" />
      ) : (
        <>
          {hosts.length === 0 ? (
            <p className="text-[15px] text-muted-foreground">{words.empty}</p>
          ) : (
            <ul aria-label={words.listLabel} className="flex flex-wrap gap-2">
              {hosts.map((host) => (
                <li key={host} className="inline-flex min-h-10 items-center gap-1 rounded-full border bg-background pr-1 pl-3">
                  <span className="font-mono text-sm">{host}</span>
                  <button type="button" aria-label={`${host} entfernen`}
                          onClick={() => change(hosts.filter((item) => item !== host))}
                          className="inline-flex size-8 items-center justify-center rounded-full hover:bg-muted">
                    <X className="size-4" aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <form onSubmit={add} className="flex flex-col gap-1.5">
            <label htmlFor={`${words.id}-new`} className="text-sm font-bold">{words.field}</label>
            <div className="flex flex-wrap gap-2">
              <Input id={`${words.id}-new`} value={typed} placeholder="jobs.example.com" aria-describedby={`${words.id}-new-hint`}
                     onChange={(event) => setTyped(event.target.value)} className="min-w-0 flex-[1_1_240px]" />
              <Button type="submit" variant="outline">{words.add}</Button>
            </div>
            <span id={`${words.id}-new-hint`} className="text-[13px] text-muted-foreground">
              Nur der Hostname, ohne https:// und ohne Pfad.
            </span>
          </form>
          <div className="flex flex-wrap items-center gap-3 border-t pt-3.5">
            <Button type="button" onClick={save} disabled={state === 'saving'}>{words.save}</Button>
            {state === 'dirty' && <span className="text-[15px] text-muted-foreground">Ungespeicherte Änderungen</span>}
            {state === 'saved' && (
              <span role="status" className="inline-flex items-center gap-1.5 font-bold text-success">
                <Check className="size-4" strokeWidth={3} aria-hidden="true" />
                {words.saved}
              </span>
            )}
            {state === 'error' && (
              <span role="alert" className="text-danger">
                {invalid ? `Kein gültiger Hostname: ${invalid}` : 'Speichern hat nicht geklappt. Versuch es noch einmal.'}
              </span>
            )}
          </div>
        </>
      )}
    </section>
  )
}
