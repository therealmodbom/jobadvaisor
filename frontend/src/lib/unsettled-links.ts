import { useEffect, useRef, useState } from 'react'
import { api, ApiError, type Attempt, type HandOutcome } from '@/api'

/** One row of `GET /unsettled-links`: a link an alert run could not settle. `state` is its outcome
 * (`waiting`: a computing run still has to fetch it, `in_run` says the same), `tries` the runs
 * that fetched it, `attempts` the last try's steps (no addresses) and `reason` the last try's
 * English reason when no attempt was made (never shown). `settled` is the outcome the user set
 * by hand (and when), null for an open row; such a row keeps its `state` and is never fetched. */
export type UnsettledLink = {
  url: string
  title: string
  source: 'mailbox' | 'paste'
  state: 'waiting' | 'unread' | 'unclear' | 'not_reached'
  tries: number
  added_at: string
  last_tried_at: string | null
  attempts: Omit<Attempt, 'url'>[]
  reason: string | null
  settled: { outcome: HandOutcome; at: string } | null
  in_run: boolean
}

/** A posting of a handled mailbox mail whose tracking link led to no posting (`locked` of
 * `GET /unsettled-links`, newest first): its title, the `reason` code (`resolutionReason`) and when
 * it was kept. It has no link: the user pastes its text or removes it. */
export type LockedEntry = { title: string; reason: string; added_at: string }

/** The entry of „Offene Links“ a text or PDF is added for (`POST /postings` with `open_link` or
 * `locked_title`): an open row, `url` its link, or a locked entry, `url` null. `title` may be
 * empty for a row without a title; the form then names the link. */
export type NamedEntry = { url: string | null; title: string }

/** The failed tries from which an open link counts as long-failing. */
export const LONG_FAILING_TRIES = 2

/** The whole days between entering the list and the last try from which an open link counts as long-failing. */
export const LONG_FAILING_DAYS = 3

/** The whole days between `added_at` and `last_tried_at` of `link` (the time until now does not count),
 * or 0 for a link without a try. The difference of two instants needs no time zone. */
export function daysInList(link: UnsettledLink): number {
  if (!link.last_tried_at) return 0
  return Math.floor((Date.parse(link.last_tried_at) - Date.parse(link.added_at)) / 86_400_000)
}

/** Whether `link` is open (not settled by hand), failed in at least `LONG_FAILING_TRIES` tries and
 * had its last try at least `LONG_FAILING_DAYS` after it entered the list. A hint only: it changes
 * nothing about what happens to the link. */
export function isLongFailing(link: UnsettledLink): boolean {
  return !link.settled && link.tries >= LONG_FAILING_TRIES && daysInList(link) >= LONG_FAILING_DAYS
}

/** The German word of a hand outcome, as in „Von dir als geschlossen markiert“. */
export const HAND_WORDS: Record<HandOutcome, string> = { closed: 'geschlossen', unreachable: 'nicht erreichbar' }

/** „Von dir als geschlossen markiert“: what the app says of a link the user settled by hand, in the
 * pick list, a run's row and the results of „Anzeige hinzufügen“. */
export const handMark = (outcome: HandOutcome) => `Von dir als ${HAND_WORDS[outcome]} markiert`

/** What a view knows of the list: not read yet, the rows with `run_id` (the computing alert run
 * else null) and the `locked` entries, the file unreadable (503, `detail` is the loader's English problem), or the server
 * not answering. */
export type UnsettledState =
  | { kind: 'loading' }
  | { kind: 'ready'; links: UnsettledLink[]; runId: string | null; locked: LockedEntry[] }
  | { kind: 'unreadable'; detail: string }
  | { kind: 'failed' }

/** The error code of an invalid list file: the 503 of a route that needs the list, and the `error`
 * of a batch result that failed for it. */
export const UNREADABLE_ERROR = 'unsettled links unreadable'

/** Whether `error` is the 503 `unsettled links unreadable` of a route that needs the list file
 * (the list, a removal or hand outcome, a run start, the finish of a pick list, the add of a
 * link): the file is invalid, and nothing was started, marked or added. */
export function isUnreadable(error: unknown): boolean {
  return error instanceof ApiError && error.status === 503 && error.error === UNREADABLE_ERROR
}

const EVENT = 'unsettled-links-changed'

/** Tells every `useUnsettledLinks` to read the list again; called when a run's state moves and
 * after a removal. */
export function notifyUnsettledLinks() {
  window.dispatchEvent(new Event(EVENT))
}

/** How often the list is read again while an alert run computes, so a run another device started
 * frees the retry buttons once it ends. */
export const LIST_POLL_MS = 5000

/** The unsettled links, read on mount, whenever `active` turns true (the tab was opened), on
 * `notifyUnsettledLinks`, and every `LIST_POLL_MS` while the list names a computing run. A re-read
 * keeps the rows it shows until the answer arrives, and only the latest answer counts. A 503
 * `unsettled links unreadable` gives `unreadable`; any other failure keeps a list already read and
 * otherwise gives `failed`. */
export function useUnsettledLinks(active = false): UnsettledState {
  const [state, setState] = useState<UnsettledState>({ kind: 'loading' })
  const wasActive = useRef(active)
  const readAgain = useRef(() => {})
  const runId = state.kind === 'ready' ? state.runId : null
  useEffect(() => {
    if (!runId) return
    const timer = window.setInterval(() => readAgain.current(), LIST_POLL_MS)
    return () => window.clearInterval(timer)
  }, [runId])
  useEffect(() => {
    let stale = false
    let latest = 0
    let open = 0
    const read = () => {
      const mine = ++latest
      open++
      api<{ links: UnsettledLink[]; run_id: string | null; locked?: LockedEntry[] }>('/unsettled-links').finally(() => { open-- }).then(
        (answer) => { if (!stale && mine === latest) setState({ kind: 'ready', links: answer.links, runId: answer.run_id, locked: answer.locked ?? [] }) },
        (error) => {
          if (stale || mine !== latest) return
          if (isUnreadable(error)) {
            setState({ kind: 'unreadable', detail: (error as ApiError).detail })
          } else {
            setState((now) => now.kind === 'ready' ? now : { kind: 'failed' })
          }
        })
    }
    // A poll waits for every open read, so an answer slower than the interval still counts.
    readAgain.current = () => { if (open === 0) read() }
    read()
    window.addEventListener(EVENT, read)
    return () => { stale = true; window.removeEventListener(EVENT, read) }
  }, [])
  useEffect(() => {
    if (active && !wasActive.current) notifyUnsettledLinks()
    wasActive.current = active
  }, [active])
  return state
}

/** The number a badge shows: the links that need attention (not waiting in a computing run, not
 * settled by hand) and the locked entries, or 0 while the list is loading, unreadable or unavailable. */
export function countOf(state: UnsettledState): number {
  return state.kind === 'ready' ? state.links.filter((link) => !link.in_run && !link.settled).length + state.locked.length : 0
}
