import { useEffect, useId, useRef, useState } from 'react'
import { Ban, CalendarX, ChevronDown, CircleAlert, CirclePause, ClipboardPaste, Clock, Flag, RotateCw, Trash2, Undo2, Unlink } from 'lucide-react'
import { DropdownMenu } from 'radix-ui'
import { api, ApiError, type HandOutcome } from '@/api'
import { Notice, StartFailed, UNREADABLE_LIST_FILE } from '@/components/alert-pick'
import { AlertRunView, AttemptDetails } from '@/components/alert-run'
import { Badge, OriginalLink } from '@/components/posting'
import { ErrorWithRetry, Loading } from '@/components/states'
import { Button } from '@/components/ui/button'
import { WhyDisabled } from '@/components/why'
import { PANEL, resolutionReason, RETRY_WORDS, ROW, ROW_BUTTON } from '@/lib/alert'
import { runStore, useAlertRun } from '@/lib/alert-run'
import { whenLabel } from '@/lib/german'
import { daysInList, HAND_WORDS, isLongFailing, isUnreadable, type LockedEntry, type NamedEntry, notifyUnsettledLinks, type UnsettledLink, type UnsettledState } from '@/lib/unsettled-links'
import { cn } from '@/lib/utils'

/** The outcome word of a row, its tone and icon. Capitalised like every outcome word of the list;
 * the run view keeps its lower-case state words. Only the word carries a colour, the row stays neutral. */
const LABELS = {
  unread: { text: 'Nicht gelesen', tone: 'text-danger', Icon: CircleAlert },
  unclear: { text: 'Nicht beurteilbar', tone: 'text-danger', Icon: CircleAlert },
  not_reached: { text: 'Nicht gestartet', tone: 'text-muted-foreground', Icon: CirclePause },
  waiting: { text: 'Wartet', tone: 'text-muted-foreground', Icon: Clock },
}

/** The outcome word and icon of a settled row and of a menu item; the settled row keeps the muted tone. */
const HAND_LABELS: Record<HandOutcome, { text: string; menu: string; Icon: typeof Ban }> = {
  closed: { text: 'Geschlossen', menu: 'Stelle geschlossen', Icon: Ban },
  unreachable: { text: 'Nicht erreichbar', menu: 'Seite nicht erreichbar', Icon: Unlink },
}

/** A button of a row's column: its icon and text left-aligned, one width for all three, and (from
 * `ROW_BUTTON`) as wide as the row on a phone. `ROW_BUTTON` itself stays for the single buttons of
 * the pick list and the run view. */
const STACKED = cn(ROW_BUTTON, 'justify-start text-left sm:w-full')

/** The column of a row's buttons: 220 px from `sm` up, below the text at full width on a phone. */
const COLUMN = 'flex flex-col gap-2 max-sm:flex-1 sm:w-[220px]'

/** A row the user settled by hand: `settled` is set. */
type SettledLink = UnsettledLink & { settled: NonNullable<UnsettledLink['settled']> }

/** What a view's focus goes to once the row the user acted on has left its group: the same kind of
 * button of the row `next` (null: none follows), else the section's summary (`fallback` `summary`),
 * else the list's heading. `from` is the group the row leaves (`open` or `settled`). */
type FocusGoal = { url: string; from: 'open' | 'settled'; next: string | null; button: 'remove' | 'settle' | 'undo'; fallback: 'heading' | 'summary' }

/** Where the run of a retry keeps its ID across a reload, apart from the mailbox's and the paste's. */
const retryRuns = runStore('jobadvaisor.retry-run', 'jobadvaisor.retry-run-base')

/** The most links „Alle erneut versuchen“ sends: a run body takes at most `MAX_RUN_ENTRIES` (1000)
 * entries (`backend/jobadvaisor/api/app.py`), so a longer list sends its first 1000. */
const MAX_RETRY = 1000

/** Why the retry buttons are disabled while an alert run computes (only that run is named). */
const BUSY_REASON = 'Gerade rechnet ein Lauf. Danach kannst du die Links erneut versuchen.'

/** The source tab „Offene Links“: the links alert runs could not settle, one neutral row each
 * with its outcome, title, link, meta line and attempts, „Entfernen“ and „Erneut versuchen“ per
 * row and „Alle erneut versuchen (n)“ in the head (n the links it sends, at most `MAX_RETRY`). `state` is the list as `useUnsettledLinks`
 * reads it (the intake view owns that read, so the tab and its badge share one). A retry is one
 * alert run, shown in this tab (`AlertRunView`, `RETRY_WORDS`) until „Zurück zu den offenen
 * Links“; a start refused because another run computes attaches to that run. While a run computes
 * (`state.runId`) the retry buttons are disabled, and so is „Entfernen“ of a row it still has to
 * fetch (`in_run`), each row with one info icon. A removal is announced, and the focus moves to
 * the next row's „Entfernen“, else to the heading.
 *
 * Each open row also offers „Von Hand erledigen“ (`SettleMenu`), which sets the link's outcome at
 * once; the row then moves into the section „Von dir erledigt (n)“ below the open list (a
 * `<details>`, closed at first, with „Rückgängig“ per row). The head names both counts, the
 * second part opens the section. Both changes are announced, and the focus follows (`FocusGoal`).
 * „Alle erneut versuchen“ takes the open rows only, in the order the list serves them.
 *
 * The open list shows the long-failing links (`isLongFailing`) first, then the others, each group
 * in the served order; the rows, the focus moves and the head's count come from that one sorted
 * array. The head adds „, n davon zum Entscheiden“ (a single open link: „, zum Entscheiden“). A
 * long-failing link is a hint only: nothing about its retry or removal changes. `onText` and
 * `onPdf` open the text or PDF form of the intake view with the entry named (`NamedEntry`): from
 * „Text einfügen“ of an open row or a locked entry, and for an entry of the retry run that could
 * not be read.
 *
 * The section „Ohne Link (n)“ below the open links lists the locked entries (`state.locked`), one
 * `LockedRow` each with „Text einfügen“ (`onText`) and „Entfernen“; they take no retry, no hand
 * outcome and no long-failing hint, and the head's link count leaves them out. */
export function UnsettledLinksView({ state, onText, onPdf }: {
  state: UnsettledState
  onText: (entry?: NamedEntry) => void
  onPdf: (entry?: NamedEntry) => void
}) {
  const run = useAlertRun(retryRuns)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const detailsRef = useRef<HTMLDetailsElement>(null)
  const summaryRef = useRef<HTMLElement>(null)
  /** The focusable buttons of the rows, by `<kind>:<url>`, for the focus moves. */
  const buttons = useRef(new Map<string, HTMLButtonElement>())
  const buttonRef = (key: string) => (button: HTMLButtonElement | null) => {
    if (button) buttons.current.set(key, button)
    else buttons.current.delete(key)
  }
  /** The row an action went for and where the focus goes, until the list no longer holds the row in its group. */
  const moveFocus = useRef<FocusGoal | null>(null)
  const [announce, setAnnounce] = useState('')
  const [problem, setProblem] = useState('')
  /** The user came back from the retry run: the heading takes the focus once the list shows again. */
  const [returned, setReturned] = useState(false)
  const allWhyId = useId()

  useEffect(() => {
    const goal = moveFocus.current
    if (!goal || state.kind !== 'ready') return
    if (state.links.some((link) => link.url === goal.url && Boolean(link.settled) === (goal.from === 'settled'))) return
    moveFocus.current = null
    const next = goal.next ? buttons.current.get(`${goal.button}:${goal.next}`) : undefined
    if (next && !next.disabled) next.focus()
    else if (goal.fallback === 'summary' && summaryRef.current) summaryRef.current.focus()
    else headingRef.current?.focus()
  }, [state])

  /** The locked entry just removed and the one whose „Entfernen“ takes the focus once it is gone. */
  const lockedFocus = useRef<{ gone: string; next: string | null } | null>(null)
  useEffect(() => {
    const goal = lockedFocus.current
    if (!goal || state.kind !== 'ready' || state.locked.some((entry) => entry.title === goal.gone)) return
    lockedFocus.current = null
    const next = goal.next ? buttons.current.get(`locked:${goal.next}`) : undefined
    if (next) next.focus()
    else headingRef.current?.focus()
  }, [state])

  useEffect(() => {
    if (returned && headingRef.current) {
      headingRef.current.focus()
      setReturned(false)
    }
  }, [returned, state, run.runId, run.gone])

  if (run.runId !== null || run.gone) {
    return <AlertRunView run={run} words={RETRY_WORDS} onText={onText} onPdf={onPdf}
                         onOver={() => { run.clear(); setReturned(true); notifyUnsettledLinks() }} />
  }
  if (state.kind === 'loading') return <Loading label="Offene Links werden geladen" />
  if (state.kind === 'failed') {
    return <ErrorWithRetry title="Offene Links konnten nicht geladen werden" detail="Der Server ist nicht erreichbar."
                           onRetry={notifyUnsettledLinks} />
  }
  if (state.kind === 'unreadable') {
    return (
      <Notice danger Icon={CircleAlert} title="Offene Links nicht lesbar"
              text="Die Liste der offenen Links (unsettled-links.json) ist nicht lesbar. Bis sie repariert ist, startet kein Lauf.">
        {null}
      </Notice>
    )
  }

  const served = state.links.filter((link) => link.settled === null)
  const first = served.filter(isLongFailing)
  const open = [...first, ...served.filter((link) => !isLongFailing(link))]
  const longFailing = first.length
  const settled = state.links.filter((link): link is SettledLink => link.settled !== null)
  const busy = state.runId !== null || run.starting
  const retried = served.slice(0, MAX_RETRY)

  /** Runs `request` for `link` at once, without a confirm step: no posting or mail changes.
   * `done` is announced; a link that is gone already (404) counts as done, the focus still moves to
   * `goal`. A 409 says `inRun`, an unreadable list (503) says `UNREADABLE_LIST_FILE` (nothing is
   * said about what was added) and any other failure `failed`, as a problem, and the focus stays.
   * The list is read again either way. */
  async function act(link: UnsettledLink, request: () => Promise<unknown>, goal: FocusGoal, done: string,
                     words: { inRun: string; failed: string }) {
    setProblem('')
    moveFocus.current = goal
    try {
      await request()
      setAnnounce(done)
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        setAnnounce(`„${link.title || link.url}“ ist nicht mehr in der Liste.`)
      } else {
        moveFocus.current = null
        setProblem(isUnreadable(error) ? UNREADABLE_LIST_FILE
          : error instanceof ApiError && error.status === 409 ? words.inRun : words.failed)
      }
    }
    notifyUnsettledLinks()
  }

  /** Removes `link`, the open row at `index`; the focus goes to the next open row's „Entfernen“. */
  const remove = (link: UnsettledLink, index: number) => act(
    link, () => api('/unsettled-links', { method: 'DELETE', json: { url: link.url } }),
    { url: link.url, from: 'open', next: open[index + 1]?.url ?? null, button: 'remove', fallback: 'heading' },
    `„${link.title || link.url}“ entfernt.`,
    { inRun: 'Dieser Link wird gerade von einem Lauf abgerufen. Danach kannst du ihn entfernen.',
      failed: 'Entfernen hat nicht geklappt. Versuch es noch einmal.' })

  /** Sets the hand `outcome` of `link`, the open row at `index`; the row moves into the section and
   * the focus goes to the next open row's „Von Hand erledigen“. */
  const settle = (link: UnsettledLink, index: number, outcome: HandOutcome) => act(
    link, () => api('/unsettled-links', { method: 'PATCH', json: { url: link.url, outcome } }),
    { url: link.url, from: 'open', next: open[index + 1]?.url ?? null, button: 'settle', fallback: 'heading' },
    `„${link.title || link.url}“ als ${HAND_WORDS[outcome]} markiert.`,
    { inRun: 'Dieser Link wird gerade von einem Lauf abgerufen. Danach kannst du ihn von Hand erledigen.',
      failed: 'Das Erledigen hat nicht geklappt. Versuch es noch einmal.' })

  /** Undoes the hand outcome of `link`, the settled row at `index`; the row opens again and the
   * focus goes to the next settled row's „Rückgängig“, else to the section's summary. */
  const undo = (link: UnsettledLink, index: number) => {
    const failed = 'Das Rückgängigmachen hat nicht geklappt. Versuch es noch einmal.'
    return act(
      link, () => api('/unsettled-links', { method: 'PATCH', json: { url: link.url, outcome: null } }),
      { url: link.url, from: 'settled', next: settled[index + 1]?.url ?? null, button: 'undo', fallback: 'summary' },
      `„${link.title || link.url}“ ist wieder offen.`, { inRun: failed, failed })
  }

  /** Removes the locked `entry` at `index` at once (no posting or mail changes) and announces it;
   * the focus goes to the next locked entry's „Entfernen“, else the heading. A 404 counts as done,
   * any other failure is a problem and the focus stays. The list is read again either way. */
  async function removeLocked(entry: LockedEntry, index: number) {
    setProblem('')
    const locked = state.kind === 'ready' ? state.locked : []
    const next = locked[index + 1] ?? locked[index - 1]
    try {
      await api('/unsettled-links/locked', { method: 'DELETE', json: { title: entry.title } })
      setAnnounce(`„${entry.title}“ entfernt.`)
      lockedFocus.current = { gone: entry.title, next: next?.title ?? null }
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        setAnnounce(`„${entry.title}“ ist nicht mehr in der Liste.`)
        lockedFocus.current = { gone: entry.title, next: next?.title ?? null }
      } else {
        setProblem(isUnreadable(error) ? UNREADABLE_LIST_FILE : 'Entfernen hat nicht geklappt. Versuch es noch einmal.')
      }
    }
    notifyUnsettledLinks()
  }

  /** Opens the section „Von dir erledigt“, scrolls to it and focuses its summary. It is a button
   * and not an anchor: the app routes by the hash, so an in-page anchor would change the route. */
  const showSettled = () => {
    if (detailsRef.current) detailsRef.current.open = true
    summaryRef.current?.focus()
    detailsRef.current?.scrollIntoView?.({ block: 'start' })
  }

  /** Starts one alert run of `chosen`, at once. The links are in the list already, so the body
   * carries no source and each row keeps its own. */
  const retry = (chosen: UnsettledLink[]) => {
    void run.start(chosen.map((link) => ({ url: link.url, title: link.title, force: false })))
  }

  return (
    <section aria-labelledby="unsettled-title" className={PANEL}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-[1_1_360px]">
          <h2 id="unsettled-title" ref={headingRef} tabIndex={-1} className="text-lg font-bold">
            {open.length === 0 ? 'Keine offenen Links' : open.length === 1 ? '1 offener Link' : `${open.length} offene Links`}
            {longFailing > 0 && (open.length === 1 ? ', zum Entscheiden' : `, ${longFailing} davon zum Entscheiden`)}
            {settled.length > 0 && (
              <>
                {' · '}
                <button type="button" onClick={showSettled} className="font-bold text-primary underline">
                  {`${settled.length} von dir erledigt`}
                </button>
              </>
            )}
          </h2>
          <p className="mt-0.5 text-[15px] text-muted-foreground">
            {open.length === 0
              ? state.locked.length > 0
                ? 'Darunter stehen Stellen aus Mails, die keinen Stellenlink haben.'
                : settled.length > 0
                ? 'Die übrigen Links hast du selbst erledigt.'
                : 'Jeder Link der letzten Läufe wurde gespeichert, war schon da oder ist geschlossen.'
              : 'Diese Links konnte ein Lauf nicht klären. Ihre Mails gelten als gelesen, die Links warten hier. Versuche sie erneut, oder entferne einen, wenn du ihn nicht mehr brauchst.'}
          </p>
        </div>
        {open.length > 0 && (
          <div className="flex items-center gap-1 max-sm:w-full">
            <Button type="button" disabled={busy} aria-describedby={busy ? allWhyId : undefined}
                    onClick={() => retry(retried)} className="max-sm:min-h-11 max-sm:flex-1">
              <RotateCw className="size-4" aria-hidden="true" />{`Alle erneut versuchen (${retried.length})`}
            </Button>
            {busy && <WhyDisabled id={allWhyId} label="Warum ist erneut versuchen nicht möglich?" reason={BUSY_REASON} />}
          </div>
        )}
      </div>
      <p role="status" className="sr-only">{announce}</p>
      {problem && <p role="alert" className="text-danger">{problem}</p>}
      {run.startError && <StartFailed error={run.startError} keeps="Die Liste" />}
      {open.length > 0 && (
        <ul aria-label="Offene Links" className="flex flex-col gap-2.5">
          {open.map((link, index) => (
            <LinkRow key={link.url} link={link} busy={busy} removeRef={buttonRef(`remove:${link.url}`)}
                     settleRef={buttonRef(`settle:${link.url}`)} onRetry={() => retry([link])}
                     onText={() => onText({ url: link.url, title: link.title })}
                     onRemove={() => void remove(link, index)} onSettle={(outcome) => void settle(link, index, outcome)} />
          ))}
        </ul>
      )}
      {state.locked.length > 0 && (
        <section aria-labelledby="locked-title" className="flex flex-col gap-2.5">
          <h3 id="locked-title" className="text-[17px] font-bold">{`Ohne Link (${state.locked.length})`}</h3>
          <p className="text-[15px] text-muted-foreground">
            Diese Stellen standen in einer Mail aus dem Postfach, ihr Link führte aber zu keiner Stellenanzeige. Such die
            Stelle in der Mail oder beim Anbieter und füge ihren Text ein, oder entferne sie.
          </p>
          <ul aria-label="Ohne Link" className="flex flex-col gap-2.5">
            {state.locked.map((entry, index) => (
              <LockedRow key={entry.title} entry={entry} removeRef={buttonRef(`locked:${entry.title}`)}
                         onText={() => onText({ url: null, title: entry.title })}
                         onRemove={() => void removeLocked(entry, index)} />
            ))}
          </ul>
        </section>
      )}
      {settled.length > 0 && (
        <details ref={detailsRef} className="flex flex-col gap-2.5">
          <summary ref={summaryRef} className="cursor-pointer text-[17px] font-bold">{`Von dir erledigt (${settled.length})`}</summary>
          <p className="mt-2 text-[15px] text-muted-foreground">
            Diese Links ruft die App nicht mehr ab, weder aus einer Mail noch wenn du einen selbst einträgst, bis du den
            Ausgang rückgängig machst.
          </p>
          <ul aria-label="Von dir erledigt" className="mt-2.5 flex flex-col gap-2.5">
            {settled.map((link, index) => (
              <SettledRow key={link.url} link={link} undoRef={buttonRef(`undo:${link.url}`)}
                          onUndo={() => void undo(link, index)} />
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}

/** One unsettled link: its outcome, title, link, the meta line (source, runs, since when, last try),
 * what the outcome means where it needs a word, and the attempts of the last try. A long-failing
 * row (`isLongFailing`) adds the pill „Über n Tage erfolglos“ beside the outcome word and, before
 * the attempts, the advice to settle the link by hand, also while the row is `in_run`. The column
 * stacks „Erneut versuchen“, „Text einfügen“ (`onText`, the text form with this link named),
 * „Entfernen“ and „Von Hand erledigen“. `busy` (an alert run computes) disables „Erneut
 * versuchen“, and the other three too for a row the run still has to fetch, with one info icon
 * that says why (its label names one button or all); `removeRef` and `settleRef` hand those
 * buttons to the list, for the focus move; `onSettle` gets the outcome the user chose in the menu. */
function LinkRow({ link, busy, removeRef, settleRef, onRetry, onText, onRemove, onSettle }: {
  link: UnsettledLink
  busy: boolean
  removeRef: (button: HTMLButtonElement | null) => void
  settleRef: (button: HTMLButtonElement | null) => void
  onRetry: () => void
  onText: () => void
  onRemove: () => void
  onSettle: (outcome: HandOutcome) => void
}) {
  const whyId = useId()
  const longFailing = isLongFailing(link)
  const { text, tone, Icon } = LABELS[link.state]
  const runs = link.tries === 0 ? 'noch in keinem Lauf abgerufen'
    : link.tries === 1 ? 'in 1 Lauf abgerufen' : `in ${link.tries} Läufen abgerufen`
  const meta = [
    link.source === 'mailbox' ? 'Postfach' : 'Alert-Mail',
    runs,
    `offen seit ${whenLabel(link.added_at)}`,
    link.last_tried_at && `zuletzt ${whenLabel(link.last_tried_at)}`,
  ].filter(Boolean).join(' · ')
  return (
    <li className={cn(ROW, 'max-sm:flex-col', link.state === 'waiting' && 'bg-background')}>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className={cn('inline-flex items-center gap-1.5 font-bold', tone)}>
            <Icon className="size-4" aria-hidden="true" />{text}
          </span>
          {longFailing && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-foreground/30 px-2.5 text-[13px] font-bold">
              <CalendarX className="size-3.5" aria-hidden="true" />{`Über ${daysInList(link)} Tage erfolglos`}
            </span>
          )}
        </span>
        <span className="font-bold">{link.title}</span>
        <OriginalLink url={link.url} label={link.url} name={link.title} className="self-start font-mono text-sm" />
        <span className="text-sm text-muted-foreground">{meta}</span>
        {link.state === 'unclear' && (
          <p className="text-[15px]">
            Der Link hat einmal geantwortet, die Stelle sei geschlossen, andere Abrufe wurden aber abgewiesen. Ob sie
            wirklich geschlossen ist, ist unklar.
          </p>
        )}
        {link.state === 'unread' && link.attempts.length === 0 && (
          <p className="text-[15px]">Diese Anzeige konnte nicht gelesen werden.</p>
        )}
        {link.state === 'not_reached' && link.tries === 0 && (
          <p className="text-[15px]">Der Lauf wurde beendet, bevor er diesen Link erreicht hat.</p>
        )}
        {longFailing && (
          <p className="text-[15px]">
            Ein weiterer Versuch hilft hier vermutlich nicht. Öffne den Link selbst und erledige ihn von Hand, oder
            entferne ihn.
          </p>
        )}
        <AttemptDetails attempts={link.attempts} />
      </div>
      <div className="flex items-start gap-1 max-sm:w-full">
        <div className={COLUMN}>
          <Button type="button" size="sm" variant="outline" disabled={busy} aria-describedby={busy ? whyId : undefined}
                  onClick={onRetry} className={STACKED}>
            <RotateCw className="size-4" aria-hidden="true" />Erneut versuchen
          </Button>
          <Button type="button" size="sm" variant="outline" disabled={link.in_run}
                  aria-describedby={link.in_run ? whyId : undefined} onClick={onText} className={STACKED}>
            <ClipboardPaste className="size-4" aria-hidden="true" />Text einfügen
          </Button>
          <Button type="button" size="sm" variant="outline" ref={removeRef} disabled={link.in_run}
                  aria-describedby={link.in_run ? whyId : undefined} onClick={onRemove} className={STACKED}>
            <Trash2 className="size-4" aria-hidden="true" />Entfernen
          </Button>
          <SettleMenu buttonRef={settleRef} disabled={link.in_run} describedBy={link.in_run ? whyId : undefined}
                      onChoose={onSettle} />
        </div>
        {busy && (
          <WhyDisabled id={whyId} label={link.in_run ? 'Warum sind die Knöpfe gesperrt?' : 'Warum ist „Erneut versuchen“ gesperrt?'}
                       reason={link.in_run ? 'Der laufende Lauf hat diesen Link noch vor sich. Danach kannst du ihn erneut versuchen, seinen Text einfügen, ihn entfernen oder von Hand erledigen.' : BUSY_REASON} />
        )}
      </div>
    </li>
  )
}

/** „Von Hand erledigen“: an outline button with a flag icon that opens a menu. The menu asks what
 * the user saw on opening the link, says the app does not fetch it again afterwards, and offers
 * the two outcomes; choosing one calls `onChoose` at once (no confirm step). It works by keyboard
 * (Radix `DropdownMenu`). `disabled` blocks it while the computing run still has to fetch the
 * link; the row's info icon (`describedBy`) says why. `buttonRef` hands the button to the list. */
function SettleMenu({ buttonRef, disabled, describedBy, onChoose }: {
  buttonRef: (button: HTMLButtonElement | null) => void
  disabled: boolean
  describedBy: string | undefined
  onChoose: (outcome: HandOutcome) => void
}) {
  const labelId = useId()
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <Button type="button" size="sm" variant="outline" ref={buttonRef} disabled={disabled}
                aria-describedby={describedBy} className={STACKED}>
          <Flag className="size-4" aria-hidden="true" />Von Hand erledigen<ChevronDown className="size-4" aria-hidden="true" />
        </Button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="start" sideOffset={6} collisionPadding={16} aria-labelledby={labelId}
                              className="z-50 flex w-[min(340px,calc(100vw-2rem))] flex-col gap-0.5 rounded-xl border bg-card p-1.5 shadow-card">
          <DropdownMenu.Label id={labelId} className="px-2.5 py-2 text-sm text-muted-foreground">
            <span className="block font-bold text-foreground">Was hast du beim Öffnen des Links gesehen?</span>
            Danach ruft die App den Link nicht mehr ab.
          </DropdownMenu.Label>
          {(['closed', 'unreachable'] as const).map((outcome) => {
            const { menu, Icon } = HAND_LABELS[outcome]
            return (
              <DropdownMenu.Item key={outcome} onSelect={() => onChoose(outcome)}
                                 className="flex min-h-11 cursor-pointer items-center gap-2.5 rounded-md px-2.5 py-2 font-bold outline-none data-[highlighted]:bg-muted">
                <Icon className="size-4 flex-none" aria-hidden="true" />{menu}
              </DropdownMenu.Item>
            )
          })}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

/** One locked entry: the badge „Kein Stellenlink“, its title, the German reason, the meta line
 * („Postfach · offen seit …“), „Text einfügen“ (`onText`, the text form with this entry named) and „Entfernen“
 * (`onRemove`); `removeRef` hands that button to the list, for the focus move. No link, no retry:
 * the app kept no address to fetch. */
function LockedRow({ entry, removeRef, onText, onRemove }: {
  entry: LockedEntry
  removeRef: (button: HTMLButtonElement | null) => void
  onText: () => void
  onRemove: () => void
}) {
  return (
    <li className={cn(ROW, 'max-sm:flex-col')}>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <Badge className="self-start bg-muted text-foreground">Kein Stellenlink</Badge>
        <span className="font-bold">{entry.title}</span>
        <span className="text-[15px]">{resolutionReason(entry.reason)}</span>
        <span className="text-sm text-muted-foreground">{`Postfach · offen seit ${whenLabel(entry.added_at)}`}</span>
      </div>
      <div className={cn(COLUMN, 'max-sm:w-full')}>
        <Button type="button" size="sm" variant="outline" onClick={onText} className={STACKED}>
          <ClipboardPaste className="size-4" aria-hidden="true" />Text einfügen
        </Button>
        <Button type="button" size="sm" variant="outline" ref={removeRef} onClick={onRemove} className={STACKED}>
          <Trash2 className="size-4" aria-hidden="true" />Entfernen
        </Button>
      </div>
    </li>
  )
}

/** One link the user settled by hand: its outcome word with icon (muted), title, link, the meta
 * line („Postfach · von dir erledigt <date>“, or „Alert-Mail“) and „Rückgängig“, which calls
 * `onUndo`; `undoRef` hands that button to the list, for the focus move. There is no „Entfernen“ and
 * no retry: the row's state and attempts stay behind the outcome until the undo. */
function SettledRow({ link, undoRef, onUndo }: {
  link: SettledLink
  undoRef: (button: HTMLButtonElement | null) => void
  onUndo: () => void
}) {
  const { text, Icon } = HAND_LABELS[link.settled.outcome]
  return (
    <li className={cn(ROW, 'max-sm:flex-col')}>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="inline-flex items-center gap-1.5 font-bold text-muted-foreground">
          <Icon className="size-4" aria-hidden="true" />{text}
        </span>
        <span className="font-bold">{link.title}</span>
        <OriginalLink url={link.url} label={link.url} name={link.title} className="self-start font-mono text-sm" />
        <span className="text-sm text-muted-foreground">
          {`${link.source === 'mailbox' ? 'Postfach' : 'Alert-Mail'} · von dir erledigt ${whenLabel(link.settled.at)}`}
        </span>
      </div>
      <div className={cn(COLUMN, 'max-sm:w-full')}>
        <Button type="button" size="sm" variant="outline" ref={undoRef} onClick={onUndo} className={STACKED}>
          <Undo2 className="size-4" aria-hidden="true" />Rückgängig
        </Button>
      </div>
    </li>
  )
}
