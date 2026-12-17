import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { whenLabel } from '@/lib/german'
import { LIST_POLL_MS, notifyUnsettledLinks, type UnsettledLink } from '@/lib/unsettled-links'
import { axe } from '@/test-axe'
import { type Call, stubApi } from '@/test-api'
import { POOL } from '@/test-fixtures'
import App from '@/App'

const UNREADABLE_IN_LIST = 'Die Liste der offenen Links (unsettled-links.json) ist nicht lesbar.'
const TRIED = '2026-11-27T08:05:00Z'
const ADDED = '2026-11-27T08:00:00Z'

const link = (n: number, over: Partial<UnsettledLink> = {}): UnsettledLink => ({
  url: `https://jobs.example.com/${n}`, title: `Stelle ${n}`, source: 'mailbox', state: 'unread', tries: 1,
  added_at: ADDED, last_tried_at: TRIED, attempts: [{ step: 'plain', outcome: 'HTTP 503' }], reason: null,
  settled: null, in_run: false, ...over,
})

const nav = () => within(screen.getByRole('navigation', { name: 'Hauptnavigation' }))
const tabs = () => within(screen.getByRole('group', { name: 'Quelle der Anzeige' }))
/** The rows of the list: its direct children, since a row holds a list of attempts itself. */
const rows = () => Array.from(screen.getByRole('list', { name: 'Offene Links' }).children) as HTMLElement[]

/** Serves `GET /unsettled-links` from `list`, which a test may change, and `DELETE` and `PATCH` from it too
 * (a `PATCH` sets or clears `settled` of the row and keeps the order). */
function serve(list: UnsettledLink[], runId: string | null = null, extra: Parameters<typeof stubApi>[0] = {}) {
  return stubApi({
    'GET /pool': { body: POOL },
    'GET /policy-pack/login-wall-hosts': { body: { hosts: [] } },
    'GET /unsettled-links': () => ({ body: { links: list, run_id: runId } }),
    'PATCH /unsettled-links': (call) => {
      const { url, outcome } = call.body as { url: string; outcome: 'closed' | 'unreachable' | null }
      const row = list.find((item) => item.url === url)
      if (!row) return { status: 404, body: { error: 'not found' } }
      row.settled = outcome && { outcome, at: '2026-12-02T09:00:00Z' }
      return { body: { links: list } }
    },
    'DELETE /unsettled-links': (call) => {
      const url = (call.body as { url: string }).url
      list.splice(0, list.length, ...list.filter((row) => row.url !== url))
      return { body: { links: list } }
    },
    ...extra,
  })
}

beforeEach(() => {
  sessionStorage.clear()
  window.location.hash = '#/offene-links'
})

afterEach(() => {
  window.location.hash = ''
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

test('after a run, the tab lists each link with outcome, title, source, runs and last try, in neutral rows', async () => {
  serve([link(1), link(2), link(3, { state: 'unclear' })])
  render(<App />)
  expect(await screen.findByRole('heading', { level: 2, name: '3 offene Links' })).toBeVisible()
  const [first, , third] = rows()
  expect(first).toHaveTextContent('Nicht gelesen')
  expect(first).toHaveTextContent('Stelle 1')
  expect(first).toHaveTextContent(`Postfach · in 1 Lauf abgerufen · offen seit ${whenLabel(ADDED)} · zuletzt ${whenLabel(TRIED)}`)
  expect(within(first).getByRole('link', { name: /Stelle 1/ })).toHaveAttribute('href', 'https://jobs.example.com/1')
  expect(within(first).getByRole('link', { name: /Stelle 1/ })).toHaveAttribute('target', '_blank')
  expect(third).toHaveTextContent('Nicht beurteilbar')
  for (const row of rows()) expect(row.className).not.toMatch(/danger/)
})

const LOCKED = [
  { title: 'Senior AI Engineer (m/w/d)', reason: 'timeout', added_at: '2026-12-02T08:00:00Z' },
  { title: 'Plattform Engineer (m/w/d)', reason: 'request_failed', added_at: '2026-12-01T08:00:00Z' },
]

/** Serves `list` as the open links and `locked` as the entries without a link; `DELETE
 * /unsettled-links/locked` drops the one of its title. */
function serveLocked(list: UnsettledLink[], locked = LOCKED.map((entry) => ({ ...entry }))) {
  return serve(list, null, {
    'GET /unsettled-links': () => ({ body: { links: list, run_id: null, locked } }),
    'DELETE /unsettled-links/locked': (call) => {
      const title = (call.body as { title: string }).title
      locked.splice(0, locked.length, ...locked.filter((entry) => entry.title !== title))
      return { body: { locked } }
    },
  })
}

const lockedRows = () => Array.from(screen.getByRole('list', { name: 'Ohne Link' }).children) as HTMLElement[]

test('a locked entry is listed under „Ohne Link“ with its title, reason and meta line, and no link', async () => {
  serveLocked([link(1)])
  render(<App />)
  expect(await screen.findByRole('heading', { level: 3, name: 'Ohne Link (2)' })).toBeVisible()
  const [first, second] = lockedRows()
  expect(first).toHaveTextContent('Kein Stellenlink')
  expect(first).toHaveTextContent('Senior AI Engineer (m/w/d)')
  expect(first).toHaveTextContent('Die Anfrage hat zu lange gedauert.')
  expect(first).toHaveTextContent(`Postfach · offen seit ${whenLabel('2026-12-02T08:00:00Z')}`)
  expect(second).toHaveTextContent('Der Link konnte nicht abgerufen werden.')
  expect(within(first).queryByRole('link')).toBeNull()
  expect(within(first).queryByRole('button', { name: /Erneut versuchen/ })).toBeNull()
  expect(screen.getByRole('button', { name: 'Alle erneut versuchen (1)' })).toBeVisible()
  expect(nav().getByText('3')).toBeVisible()
  expect(await axe(document.body)).toHaveNoViolations()
})

test('„Text einfügen“ of a locked entry opens the text source with that entry named', async () => {
  serveLocked([])
  render(<App />)
  await screen.findByRole('heading', { level: 3, name: 'Ohne Link (2)' })
  await userEvent.click(within(lockedRows()[0]).getByRole('button', { name: 'Text einfügen' }))
  expect(tabs().getByRole('button', { name: 'Text einfügen' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByText('Für den Eintrag „Senior AI Engineer (m/w/d)“ ohne Link')).toBeVisible()
})

test('a text added for a locked entry drops it from „Ohne Link“, and both badges count one less', async () => {
  const locked = LOCKED.map((entry) => ({ ...entry }))
  const calls = serve([link(1)], null, {
    'GET /unsettled-links': () => ({ body: { links: [link(1)], run_id: null, locked } }),
    'POST /postings': (call) => {
      const title = (call.body as { locked_title: string }).locked_title
      locked.splice(0, locked.length, ...locked.filter((entry) => entry.title !== title))
      return { status: 201, body: { posting_id: 'p-1', posting: { title: 'T', company: 'C', location_raw: 'K', source_type: 'text', urls: [], text: 'x' },
                                    duplicate: false, duplicate_by: null, similarity: null, reopened: false, attempts: null,
                                    screening: true, entry: { removed: true, linked: false } } }
    },
  })
  render(<App />)
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 3 offene Links' })).toBeVisible()
  await userEvent.click(within(lockedRows()[0]).getByRole('button', { name: 'Text einfügen' }))
  await userEvent.type(screen.getByLabelText('Anzeigentext'), 'Text')
  await userEvent.click(screen.getByRole('button', { name: 'Hinzufügen' }))
  expect(calls.find((call) => call.method === 'POST')!.body).toEqual({ text: 'Text', locked_title: LOCKED[0].title })
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 2 offene Links' })).toBeVisible()
  window.location.hash = '#/offene-links'
  expect(await screen.findByRole('heading', { level: 3, name: 'Ohne Link (1)' })).toBeVisible()
})

test('„Entfernen“ drops a locked entry at once, announces it and moves the focus to the next one', async () => {
  const calls = serveLocked([])
  render(<App />)
  expect(await screen.findByRole('heading', { level: 2, name: 'Keine offenen Links' })).toBeVisible()
  expect(screen.getByText(/Darunter stehen Stellen aus Mails, die keinen Stellenlink haben/)).toBeVisible()
  await userEvent.click(within(lockedRows()[0]).getByRole('button', { name: 'Entfernen' }))
  expect(await screen.findByRole('heading', { level: 3, name: 'Ohne Link (1)' })).toBeVisible()
  expect(calls).toContainEqual(expect.objectContaining({
    method: 'DELETE', path: '/unsettled-links/locked', body: { title: 'Senior AI Engineer (m/w/d)' } }))
  expect(screen.getByRole('status')).toHaveTextContent('„Senior AI Engineer (m/w/d)“ entfernt.')
  expect(within(lockedRows()[0]).getByRole('button', { name: 'Entfernen' })).toHaveFocus()
  await userEvent.click(within(lockedRows()[0]).getByRole('button', { name: 'Entfernen' }))
  expect(await screen.findByRole('heading', { level: 2, name: 'Keine offenen Links' })).toHaveFocus()
  expect(screen.queryByRole('heading', { level: 3, name: /Ohne Link/ })).toBeNull()
})

test('a pasted link is labelled "Alert-Mail", and several runs read "in 3 Läufen abgerufen"', async () => {
  serve([link(1, { source: 'paste', tries: 3 })])
  render(<App />)
  expect(await screen.findByRole('heading', { level: 2, name: '1 offener Link' })).toBeVisible()
  expect(rows()[0]).toHaveTextContent('Alert-Mail · in 3 Läufen abgerufen')
})

test('the attempts of the last try sit behind "Details: n Versuche", in German and without an address', async () => {
  serve([link(1, { attempts: [{ step: 'plain', outcome: 'HTTP 503' }, { step: 'rendered', outcome: 'browser failed' }] })])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  const details = within(rows()[0]).getByText('Details: 2 Versuche')
  await userEvent.click(details)
  expect(within(rows()[0]).getByText(/Einfacher Abruf:/)).toBeVisible()
  expect(within(rows()[0]).getByText('(Abruf im Browser gescheitert)')).toBeVisible()
})

test('a link a run did not reach reads "Nicht gestartet" and says the run ended before it', async () => {
  serve([link(1, { state: 'not_reached', tries: 0, last_tried_at: null, attempts: [] })])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  const [row] = rows()
  expect(row).toHaveTextContent('Nicht gestartet')
  expect(row).toHaveTextContent('noch in keinem Lauf abgerufen')
  expect(row).toHaveTextContent('Der Lauf wurde beendet, bevor er diesen Link erreicht hat.')
  expect(row).not.toHaveTextContent('zuletzt')
})

test('an unread link without attempts says it could not be read', async () => {
  serve([link(1, { attempts: [], reason: 'ValueError' })])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  expect(rows()[0]).toHaveTextContent('Diese Anzeige konnte nicht gelesen werden.')
})

test('without open links the tab says that no link is open', async () => {
  serve([])
  render(<App />)
  expect(await screen.findByRole('heading', { level: 2, name: 'Keine offenen Links' })).toBeVisible()
  expect(screen.queryByRole('list', { name: 'Offene Links' })).toBeNull()
})

test('a list that turns unreadable says so and names the file, and its badges go', async () => {
  let unreadable = false
  serve([link(1), link(2)], null, { 'GET /unsettled-links': () => unreadable
    ? { status: 503, body: { error: 'unsettled links unreadable', detail: 'unsettled-links.json: invalid' } }
    : { body: { links: [link(1), link(2)], run_id: null } } })
  render(<App />)
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 2 offene Links' })).toBeVisible()
  unreadable = true
  act(() => notifyUnsettledLinks())
  const notice = await screen.findByRole('alert')
  expect(notice).toHaveTextContent('Die Liste der offenen Links (unsettled-links.json) ist nicht lesbar.')
  expect(nav().getByRole('link', { name: 'Anzeige hinzufügen' })).toBeVisible()
  expect(tabs().getByRole('button', { name: 'Offene Links' })).toBeVisible()
})

test('a list that cannot be loaded offers a retry', async () => {
  let fail = true
  serve([link(1)], null, { 'GET /unsettled-links': () => fail ? { status: 500, body: { error: 'boom' } } : { body: { links: [link(1)], run_id: null } } })
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Offene Links konnten nicht geladen werden' })).toBeVisible()
  fail = false
  await userEvent.click(screen.getByRole('button', { name: 'Erneut versuchen' }))
  expect(await screen.findByRole('heading', { level: 2, name: '1 offener Link' })).toBeVisible()
})

test('removing a link takes its row away at once, announces it, lowers both badges and focuses the next row', async () => {
  const list = [link(1), link(2), link(3)]
  const calls = serve(list)
  render(<App />)
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 3 offene Links' })).toBeVisible()
  await userEvent.click(within(rows()[1]).getByRole('button', { name: 'Entfernen' }))
  expect(calls.find((call) => call.method === 'DELETE')!.body).toEqual({ url: 'https://jobs.example.com/2' })
  expect(await screen.findByRole('heading', { level: 2, name: '2 offene Links' })).toBeVisible()
  expect(rows()).toHaveLength(2)
  expect(screen.getByText('„Stelle 2“ entfernt.')).toHaveAttribute('role', 'status')
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 2 offene Links' })).toBeVisible()
  expect(tabs().getByRole('button', { name: 'Offene Links, 2 offene Links' })).toBeVisible()
  expect(rows()[1]).toHaveTextContent('Stelle 3') // the row after the removed one
  expect(within(rows()[1]).getByRole('button', { name: 'Entfernen' })).toHaveFocus()
})

test('removing the last row moves the focus to the heading', async () => {
  serve([link(1)])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  await userEvent.click(within(rows()[0]).getByRole('button', { name: 'Entfernen' }))
  const heading = await screen.findByRole('heading', { level: 2, name: 'Keine offenen Links' })
  expect(heading).toHaveFocus()
})

test('a link that is gone already counts as removed, and one a run holds shows why it stays', async () => {
  serve([link(1), link(2)], null, {
    'DELETE /unsettled-links': (call) => (call.body as { url: string }).url.endsWith('/1')
      ? { status: 404, body: { error: 'not found' } } : { status: 409, body: { error: 'link in run' } },
  })
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  await userEvent.click(within(rows()[0]).getByRole('button', { name: 'Entfernen' }))
  expect(await screen.findByText('„Stelle 1“ ist nicht mehr in der Liste.')).toBeInTheDocument()
  await userEvent.click(within(rows()[1]).getByRole('button', { name: 'Entfernen' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Dieser Link wird gerade von einem Lauf abgerufen.')
})

test('while a run computes, the rows it still has to fetch cannot be removed and their info icon says why', async () => {
  serve([link(1), link(2, { state: 'waiting', in_run: true, tries: 0, last_tried_at: null, attempts: [] })], 'r1')
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  const [settled, waiting] = rows()
  expect(within(settled).getByRole('button', { name: 'Entfernen' })).toBeEnabled()
  expect(within(waiting).getByText('Wartet')).toBeVisible()
  expect(within(waiting).getByRole('button', { name: 'Entfernen' })).toBeDisabled()
  await userEvent.click(within(waiting).getByRole('button', { name: 'Warum sind die Knöpfe gesperrt?' }))
  expect(within(waiting).getByRole('tooltip')).toHaveTextContent('Der laufende Lauf hat diesen Link noch vor sich.')
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 1 offener Link' })).toBeVisible()
})

// ---- retry ----

const RETRY_KEY = 'jobadvaisor.retry-run'
const runOf = (links: UnsettledLink[], states: Record<number, 'stored' | 'failed' | 'waiting' | 'running'> = {},
               over: object = {}) => {
  const entries = links.map((item, index) => ({ url: item.url, title: item.title, state: states[index] ?? 'waiting' }))
  return { run_id: 'r1', status: 'running', error: null, cancel_requested: false, total: entries.length,
           done: entries.filter((entry) => ['stored', 'failed'].includes(entry.state)).length, entries, ...over }
}

test('"Alle erneut versuchen" counts every row, posts all links without a source and shows the run with its cancel', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const list = [1, 2, 3, 4, 5].map((n) => link(n))
  const calls = serve(list, null, {
    'POST /alert-mails/runs': { status: 202, body: { run_id: 'r1' } },
    'GET /alert-mails/runs/r1': { body: runOf(list, { 0: 'running' }) },
  })
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Alle erneut versuchen (5)' }))
  expect(await screen.findByRole('button', { name: 'Lauf abbrechen' })).toBeVisible()
  const start = calls.find((call) => call.method === 'POST' && call.path === '/alert-mails/runs')!
  expect(start.body).toEqual({ entries: list.map((item) => ({ url: item.url, title: item.title, force: false })) })
  expect(screen.queryByRole('list', { name: 'Offene Links' })).toBeNull()
  expect(sessionStorage.getItem(RETRY_KEY)).toBe('r1')
})

test('"Alle erneut versuchen" sends at most the 1000 links a run body takes, and its count says so', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const list = Array.from({ length: 1001 }, (_, index) => link(index + 1))
  const calls = serve(list, null, {
    'POST /alert-mails/runs': { status: 202, body: { run_id: 'r1' } },
    'GET /alert-mails/runs/r1': { body: runOf(list.slice(0, 1000), { 0: 'running' }) },
  })
  render(<App />)
  expect(await screen.findByRole('heading', { level: 2, name: '1001 offene Links' })).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Alle erneut versuchen (1000)' }))
  await screen.findByRole('button', { name: 'Lauf abbrechen' })
  const start = calls.find((call) => call.method === 'POST' && call.path === '/alert-mails/runs')!
  expect((start.body as { entries: { url: string }[] }).entries.map((entry) => entry.url))
    .toEqual(list.slice(0, 1000).map((item) => item.url))
}, 30_000)

test('"Erneut versuchen" on a row posts that link alone', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const list = [link(1), link(2)]
  const calls = serve(list, null, {
    'POST /alert-mails/runs': { status: 202, body: { run_id: 'r1' } },
    'GET /alert-mails/runs/r1': { body: runOf([list[1]], { 0: 'running' }) },
  })
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  await userEvent.click(within(rows()[1]).getByRole('button', { name: 'Erneut versuchen' }))
  await screen.findByRole('button', { name: 'Lauf abbrechen' })
  expect(calls.find((call) => call.method === 'POST' && call.path === '/alert-mails/runs')!.body)
    .toEqual({ entries: [{ url: list[1].url, title: 'Stelle 2', force: false }] })
})

test('"Zurück zu den offenen Links" lists the others, each with one more run, and the heading has the focus', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const list = [link(1), link(2), link(3)]
  let ended = false
  serve(list, null, {
    'POST /alert-mails/runs': { status: 202, body: { run_id: 'r1' } },
    'GET /alert-mails/runs/r1': () => {
      if (!ended) { // the list changes as the run ends, so only a read after that shows it
        ended = true
        list.splice(0, 1) // the first link was stored
        list.forEach((item) => { item.tries += 1 })
      }
      return { body: runOf([link(1), link(2), link(3)], { 0: 'stored', 1: 'failed', 2: 'failed' }, { status: 'done' }) }
    },
  })
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Alle erneut versuchen (3)' }))
  // the end of the run reads the list again, before „Zurück“ does
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 2 offene Links' })).toBeVisible()
  await userEvent.click(await screen.findByRole('button', { name: 'Zurück zu den offenen Links' }))
  const heading = await screen.findByRole('heading', { level: 2, name: '2 offene Links' })
  expect(rows()).toHaveLength(2)
  expect(rows()[0]).toHaveTextContent('in 2 Läufen abgerufen')
  expect(heading).toHaveFocus()
  expect(sessionStorage.getItem(RETRY_KEY)).toBeNull()
})

test('a retry refused because another run computes shows that run instead', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const list = [link(1)]
  serve(list, null, {
    'POST /alert-mails/runs': { status: 409, body: { error: 'alert run in progress', detail: 'x', run_id: 'r9' } },
    'GET /alert-mails/runs/r9': { body: runOf([link(7), link(8)], { 0: 'running' }, { run_id: 'r9' }) },
  })
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  await userEvent.click(within(rows()[0]).getByRole('button', { name: 'Erneut versuchen' }))
  expect(await screen.findByRole('heading', { name: '0 von 2 erledigt' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Lauf abbrechen' })).toBeVisible()
  expect(sessionStorage.getItem(RETRY_KEY)).toBe('r9')
})

test('while a run computes, every retry button is disabled with an info icon that names the run, and a press starts nothing', async () => {
  const list = [link(1), link(2, { state: 'waiting', in_run: true, tries: 0, last_tried_at: null, attempts: [] })]
  const calls = serve(list, 'r1')
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  const all = screen.getByRole('button', { name: 'Alle erneut versuchen (2)' })
  expect(all).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Warum ist erneut versuchen nicht möglich?' }))
  expect(screen.getByRole('tooltip')).toHaveTextContent('Gerade rechnet ein Lauf.')
  for (const row of rows()) expect(within(row).getByRole('button', { name: 'Erneut versuchen' })).toBeDisabled()
  expect(within(rows()[0]).getByRole('button', { name: 'Entfernen' })).toBeEnabled()
  // one disabled button in a row the run does not hold, both in a row it still has to fetch
  expect(within(rows()[0]).getByRole('button', { name: 'Warum ist „Erneut versuchen“ gesperrt?' })).toBeVisible()
  expect(within(rows()[0]).queryByRole('button', { name: 'Warum sind die Knöpfe gesperrt?' })).toBeNull()
  expect(within(rows()[1]).getByRole('button', { name: 'Warum sind die Knöpfe gesperrt?' })).toBeVisible()
  await userEvent.click(all)
  expect(calls.filter((call) => call.method === 'POST')).toHaveLength(0)
})

test('opened while a run of another device computes, the tab frees its buttons and counts once that run ends', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  let runId: string | null = 'other'
  const list = [link(1), link(2, { state: 'waiting', in_run: true, tries: 0, last_tried_at: null, attempts: [] })]
  serve(list, null, { 'GET /unsettled-links': () => ({ body: { links: list, run_id: runId } }) })
  render(<App />)
  await act(async () => { await vi.advanceTimersByTimeAsync(0) })
  expect(screen.getByRole('button', { name: 'Alle erneut versuchen (2)' })).toBeDisabled()
  expect(nav().getByRole('link', { name: 'Anzeige hinzufügen, 1 offener Link' })).toBeVisible()
  runId = null
  list[1] = link(2)
  await act(async () => { await vi.advanceTimersByTimeAsync(LIST_POLL_MS) })
  expect(screen.getByRole('button', { name: 'Alle erneut versuchen (2)' })).toBeEnabled()
  for (const row of rows()) expect(within(row).getByRole('button', { name: 'Entfernen' })).toBeEnabled()
  expect(nav().getByRole('link', { name: 'Anzeige hinzufügen, 2 offene Links' })).toBeVisible()
})

test('a start that fails shows in the list, which stays', async () => {
  const list = [link(1), link(2)]
  serve(list, null, { 'POST /alert-mails/runs': { status: 500, body: { error: 'boom' } } })
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Alle erneut versuchen (2)' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Der Lauf konnte nicht gestartet werden.')
  expect(rows()).toHaveLength(2)
  expect(screen.getByRole('button', { name: 'Alle erneut versuchen (2)' })).toBeEnabled()
})

test('a start refused because the list is unreadable says nothing was added, in the list', async () => {
  serve([link(1)], null, { 'POST /alert-mails/runs': { status: 503, body: { error: 'unsettled links unreadable', detail: 'x' } } })
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Alle erneut versuchen (1)' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Die Liste der offenen Links (unsettled-links.json) ist nicht lesbar. Es wurde nichts hinzugefügt.')
  expect(rows()).toHaveLength(1)
})

test('the retry run points to no list, since it shows in the list tab: its report and its lost notice have no link', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  sessionStorage.setItem(RETRY_KEY, 'r1')
  serve([link(1)], null, { 'GET /alert-mails/runs/r1': { body: runOf([link(1)], { 0: 'failed' }, { status: 'done' }) } })
  const { unmount } = render(<App />)
  expect(await screen.findByText('Die Links, die nicht gelesen, nicht beurteilbar oder nicht gestartet sind, stehen in der Liste der offenen Links.')).toBeVisible()
  expect(screen.queryByRole('link', { name: 'Offene Links ansehen' })).toBeNull()
  unmount()
  serve([link(1)], null, { 'GET /alert-mails/runs/r1': { status: 404, body: { error: 'not found' } } })
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Lauf nicht mehr bekannt' })).toBeVisible()
  expect(screen.queryByRole('link', { name: 'Offene Links ansehen' })).toBeNull()
})

test('a retry run kept across a reload shows in the tab again', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  sessionStorage.setItem(RETRY_KEY, 'r1')
  serve([link(1)], 'r1', { 'GET /alert-mails/runs/r1': { body: runOf([link(1)], { 0: 'running' }) } })
  render(<App />)
  expect(await screen.findByRole('button', { name: 'Lauf abbrechen' })).toBeVisible()
})

test('„Text einfügen“ of an entry the retry failed names its link, and the add sends it', async () => {
  sessionStorage.setItem(RETRY_KEY, 'r1')
  const calls = serve([link(1)], null, {
    'GET /alert-mails/runs/r1': { body: runOf([link(1)], { 0: 'failed' }, { status: 'done', done: 1 }) },
    'POST /postings': { status: 201, body: {
      posting_id: 'p-1', posting: { title: 'T', company: 'C', location_raw: 'K', source_type: 'text', urls: [link(1).url], text: 'x' },
      duplicate: false, duplicate_by: null, similarity: null, reopened: false, attempts: null, screening: true,
      entry: { removed: true, linked: true } } },
  })
  render(<App />)
  const run = await screen.findByRole('list', { name: 'Stand je Anzeige' })
  await userEvent.click(within(run).getByRole('button', { name: 'Text einfügen' }))
  expect(screen.getByText('Für den offenen Link „Stelle 1“')).toBeVisible()
  await userEvent.type(screen.getByLabelText('Anzeigentext'), 'Text')
  await userEvent.click(screen.getByRole('button', { name: 'Hinzufügen' }))
  expect(calls.find((call) => call.method === 'POST' && call.path === '/postings')!.body).toEqual(
    { text: 'Text', open_link: link(1).url })
  expect(await screen.findByText('Der Eintrag ist aus „Offene Links“ verschwunden.')).toBeVisible()
})

// ---- set an outcome by hand, and the section „Von dir erledigt“ ----

const handAt = (outcome: 'closed' | 'unreachable', at: string) => ({ outcome, at })
const NEWER = '2026-12-01T09:30:00Z'
const OLDER = '2026-11-29T10:00:00Z'
/** The rows of the section „Von dir erledigt“. */
const settledRows = () => Array.from(screen.getByRole('list', { name: 'Von dir erledigt' }).children) as HTMLElement[]
const sectionSummary = (count: number) => screen.getByText(`Von dir erledigt (${count})`)
const sectionOf = (count: number) => sectionSummary(count).closest('details')!
/** Opens the menu „Von Hand erledigen“ of `row` by keyboard: jsdom lacks the pointer APIs Radix wants for a click. */
async function openSettleMenu(row: HTMLElement) {
  within(row).getByRole('button', { name: 'Von Hand erledigen' }).focus()
  await userEvent.keyboard('{Enter}')
  return screen.findByRole('menu')
}
const patches = (calls: Call[]) => calls.filter((call) => call.method === 'PATCH')

test('setting a link to closed by keyboard moves its row into the section, announces it, lowers both badges and focuses the next row', async () => {
  const list = [link(1), link(2), link(3)]
  const calls = serve(list)
  render(<App />)
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 3 offene Links' })).toBeVisible()
  const menu = await openSettleMenu(rows()[1])
  await userEvent.keyboard('{ArrowDown}')
  expect(within(menu).getByRole('menuitem', { name: 'Seite nicht erreichbar' })).toHaveFocus()
  await userEvent.keyboard('{ArrowUp}')
  expect(within(menu).getByRole('menuitem', { name: 'Stelle geschlossen' })).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(await screen.findByRole('heading', { level: 2, name: '2 offene Links · 1 von dir erledigt' })).toBeVisible()
  expect(patches(calls).map((call) => call.body)).toEqual([{ url: 'https://jobs.example.com/2', outcome: 'closed' }])
  expect(rows()).toHaveLength(2)
  expect(sectionSummary(1)).toBeVisible()
  expect(screen.getByText('„Stelle 2“ als geschlossen markiert.')).toHaveAttribute('role', 'status')
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 2 offene Links' })).toBeVisible()
  expect(tabs().getByRole('button', { name: 'Offene Links, 2 offene Links' })).toBeVisible()
  expect(rows()[1]).toHaveTextContent('Stelle 3') // the row after the settled one
  expect(within(rows()[1]).getByRole('button', { name: 'Von Hand erledigen' })).toHaveFocus()
})

test('"Seite nicht erreichbar" sends the other outcome and says so; the last open row hands the focus to the heading', async () => {
  const calls = serve([link(1)])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  await openSettleMenu(rows()[0])
  await userEvent.keyboard('{ArrowDown}{Enter}')
  const heading = await screen.findByRole('heading', { level: 2, name: 'Keine offenen Links · 1 von dir erledigt' })
  expect(patches(calls).map((call) => call.body)).toEqual([{ url: 'https://jobs.example.com/1', outcome: 'unreachable' }])
  expect(screen.getByText('„Stelle 1“ als nicht erreichbar markiert.')).toHaveAttribute('role', 'status')
  expect(heading).toHaveFocus()
})

test('the menu asks what the user saw and says the app does not fetch the link again', async () => {
  serve([link(1)])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  const menu = await openSettleMenu(rows()[0])
  // the menu is named by its question and side effect, so a screen reader hears them
  expect(screen.getByRole('menu', { name: /Was hast du beim Öffnen des Links gesehen\?.*nicht mehr ab/ })).toBe(menu)
  expect(menu).toHaveTextContent('Was hast du beim Öffnen des Links gesehen?')
  expect(menu).toHaveTextContent('Danach ruft die App den Link nicht mehr ab.')
  expect(within(menu).getAllByRole('menuitem').map((item) => item.textContent)).toEqual(['Stelle geschlossen', 'Seite nicht erreichbar'])
})

test('settling five links two by two leaves both badges at 3', async () => {
  serve([1, 2, 3, 4, 5].map((n) => link(n)))
  render(<App />)
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 5 offene Links' })).toBeVisible()
  await openSettleMenu(rows()[0])
  await userEvent.keyboard('{Enter}')
  await screen.findByRole('heading', { level: 2, name: '4 offene Links · 1 von dir erledigt' })
  await openSettleMenu(rows()[0])
  await userEvent.keyboard('{ArrowDown}{Enter}')
  await screen.findByRole('heading', { level: 2, name: '3 offene Links · 2 von dir erledigt' })
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 3 offene Links' })).toBeVisible()
  expect(tabs().getByRole('button', { name: 'Offene Links, 3 offene Links' })).toBeVisible()
})

test('while a run holds a link, all four buttons of its row are disabled and one info icon names them', async () => {
  serve([link(1), link(2, { state: 'waiting', in_run: true, tries: 0, last_tried_at: null, attempts: [] })], 'r1')
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  const [other, waiting] = rows()
  for (const name of ['Erneut versuchen', 'Text einfügen', 'Entfernen', 'Von Hand erledigen']) {
    expect(within(waiting).getByRole('button', { name })).toBeDisabled()
  }
  expect(within(other).getByRole('button', { name: 'Text einfügen' })).toBeEnabled()
  expect(within(waiting).getByRole('button', { name: 'Text einfügen' })).toHaveAccessibleDescription(
    'Der laufende Lauf hat diesen Link noch vor sich. Danach kannst du ihn erneut versuchen, seinen Text einfügen, ihn entfernen oder von Hand erledigen.')
  expect(within(waiting).getAllByRole('button', { name: 'Warum sind die Knöpfe gesperrt?' })).toHaveLength(1)
  expect(within(other).getByRole('button', { name: 'Von Hand erledigen' })).toBeEnabled()
  expect(within(waiting).getByRole('button', { name: 'Von Hand erledigen' })).toHaveAccessibleDescription(/noch vor sich/)
  await userEvent.click(within(waiting).getByRole('button', { name: 'Warum sind die Knöpfe gesperrt?' }))
  expect(within(waiting).getByRole('tooltip')).toHaveTextContent('von Hand erledigen')
})

test('the four buttons of an open row stack in one 220 px column in their order, icons and texts left-aligned', async () => {
  serve([link(1)])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  const names = ['Erneut versuchen', 'Text einfügen', 'Entfernen', 'Von Hand erledigen']
  const buttons = names.map((name) => within(rows()[0]).getByRole('button', { name }))
  for (const button of buttons) expect(button).toHaveClass('justify-start', 'text-left', 'sm:w-full')
  expect(buttons[0].parentElement).toHaveClass('sm:w-[220px]')
  expect(Array.from(buttons[0].parentElement!.querySelectorAll('button')).map((button) => button.textContent)).toEqual(names)
})

test('„Text einfügen“ of an open row looks like the one under „Ohne Link“ and opens the text form with that link named', async () => {
  serveLocked([link(1), link(2)])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  const open = within(rows()[1]).getByRole('button', { name: 'Text einfügen' })
  const locked = within(lockedRows()[0]).getByRole('button', { name: 'Text einfügen' })
  expect(open.className).toBe(locked.className)
  expect(open.querySelector('svg')!.getAttribute('class')).toBe(locked.querySelector('svg')!.getAttribute('class'))
  await userEvent.click(open)
  expect(tabs().getByRole('button', { name: 'Text einfügen' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByText('Für den offenen Link „Stelle 2“')).toBeVisible()
  expect(screen.getByLabelText('Anzeigentext')).toHaveFocus()
})

test('a link the computing run does not hold keeps „Text einfügen“ enabled', async () => {
  serve([link(1)], 'r1')
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  expect(within(rows()[0]).getByRole('button', { name: 'Text einfügen' })).toBeEnabled()
})

test('the column of a settled row spans the row on a phone, so „Rückgängig“ does too', async () => {
  serve([link(1, { settled: handAt('closed', OLDER) })])
  render(<App />)
  await userEvent.click(await screen.findByText('Von dir erledigt (1)'))
  const column = within(settledRows()[0]).getByRole('button', { name: 'Rückgängig' }).parentElement
  expect(column).toHaveClass('sm:w-[220px]', 'max-sm:w-full')
})

test('with every link settled by hand the head says the rest is settled by the user', async () => {
  serve([link(1, { settled: handAt('closed', OLDER) })])
  render(<App />)
  const heading = await screen.findByRole('heading', { level: 2, name: 'Keine offenen Links · 1 von dir erledigt' })
  const sub = heading.nextElementSibling!
  expect(sub).toHaveTextContent('Die übrigen Links hast du selbst erledigt.')
  expect(sub).not.toHaveTextContent('gespeichert')
})

test('the section „Von dir erledigt (n)“ is closed at first and lists the links with outcome and date in the order the server sends them', async () => {
  serve([link(1), link(3, { settled: handAt('unreachable', NEWER), source: 'paste' }), link(2, { settled: handAt('closed', OLDER) })])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  expect(sectionOf(2).open).toBe(false)
  expect(rows()).toHaveLength(1)
  await userEvent.click(sectionSummary(2))
  expect(sectionOf(2).open).toBe(true)
  const [first, second] = settledRows()
  expect(first).toHaveTextContent('Nicht erreichbar')
  expect(first).toHaveTextContent('Stelle 3')
  expect(first).toHaveTextContent(`Alert-Mail · von dir erledigt ${whenLabel(NEWER)}`)
  expect(within(first).getByRole('link', { name: /Stelle 3/ })).toHaveAttribute('href', 'https://jobs.example.com/3')
  expect(second).toHaveTextContent('Geschlossen')
  expect(second).toHaveTextContent('Stelle 2')
  expect(second).toHaveTextContent(`Postfach · von dir erledigt ${whenLabel(OLDER)}`)
  for (const row of settledRows()) expect(row.className).not.toMatch(/danger/)
})

test('the section says the app does not fetch its links again until the outcome is undone, from a mail or an entry', async () => {
  serve([link(1, { settled: handAt('closed', OLDER) })])
  render(<App />)
  await screen.findByText('Von dir erledigt (1)')
  expect(sectionOf(1)).toHaveTextContent('Diese Links ruft die App nicht mehr ab, weder aus einer Mail noch wenn du einen selbst einträgst, bis du den Ausgang rückgängig machst.')
})

test('without a settled link there is no section, and the head names the open links only', async () => {
  serve([link(1), link(2), link(3)])
  render(<App />)
  expect(await screen.findByRole('heading', { level: 2, name: '3 offene Links' })).toBeVisible()
  expect(screen.queryByText(/^Von dir erledigt/)).toBeNull()
  expect(screen.queryByRole('button', { name: /von dir erledigt/ })).toBeNull()
})

test('a settled row offers „Rückgängig“ and no „Entfernen“', async () => {
  serve([link(1, { settled: handAt('closed', OLDER) })])
  render(<App />)
  await userEvent.click(await screen.findByText('Von dir erledigt (1)'))
  const [row] = settledRows()
  expect(within(row).getByRole('button', { name: 'Rückgängig' })).toBeVisible()
  expect(within(row).queryByRole('button', { name: 'Entfernen' })).toBeNull()
  expect(within(row).queryByRole('button', { name: 'Erneut versuchen' })).toBeNull()
  expect(within(row).getByRole('button', { name: 'Rückgängig' })).toHaveClass('max-sm:w-full')
})

test('„Rückgängig“ opens the link again with its previous state, announces it, raises both badges and focuses the next settled row', async () => {
  const list = [link(1, { state: 'unread' }), link(2, { settled: handAt('closed', NEWER) }), link(3, { settled: handAt('closed', OLDER) })]
  const calls = serve(list)
  render(<App />)
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 1 offener Link' })).toBeVisible()
  await userEvent.click(sectionSummary(2))
  await userEvent.click(within(settledRows()[0]).getByRole('button', { name: 'Rückgängig' }))
  expect(await screen.findByRole('heading', { level: 2, name: '2 offene Links · 1 von dir erledigt' })).toBeVisible()
  expect(patches(calls).map((call) => call.body)).toEqual([{ url: 'https://jobs.example.com/2', outcome: null }])
  expect(rows()[1]).toHaveTextContent('Stelle 2')
  expect(rows()[1]).toHaveTextContent('Nicht gelesen')
  expect(sectionSummary(1)).toBeVisible()
  expect(screen.getByText('„Stelle 2“ ist wieder offen.')).toHaveAttribute('role', 'status')
  expect(await nav().findByRole('link', { name: 'Anzeige hinzufügen, 2 offene Links' })).toBeVisible()
  expect(within(settledRows()[0]).getByRole('button', { name: 'Rückgängig' })).toHaveFocus()
})

test('the last settled row undone hands the focus to the section summary, then the very last one to the heading', async () => {
  serve([link(1, { settled: handAt('closed', NEWER) }), link(2, { settled: handAt('unreachable', OLDER) })])
  render(<App />)
  await userEvent.click(await screen.findByText('Von dir erledigt (2)'))
  await userEvent.click(within(settledRows()[1]).getByRole('button', { name: 'Rückgängig' }))
  await screen.findByText('Von dir erledigt (1)')
  expect(sectionSummary(1)).toHaveFocus()
  await userEvent.click(within(settledRows()[0]).getByRole('button', { name: 'Rückgängig' }))
  const heading = await screen.findByRole('heading', { level: 2, name: '2 offene Links' })
  expect(screen.queryByText(/^Von dir erledigt/)).toBeNull()
  expect(heading).toHaveFocus()
})

test('the second part of the head opens the section, scrolls to it and focuses its summary', async () => {
  const scroll = vi.fn()
  Element.prototype.scrollIntoView = scroll
  try {
    serve([link(1), link(2, { settled: handAt('closed', OLDER) })])
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: '1 von dir erledigt' }))
    expect(sectionOf(1).open).toBe(true)
    expect(sectionSummary(1)).toHaveFocus()
    expect(scroll).toHaveBeenCalledOnce()
    expect(window.location.hash).toBe('#/offene-links') // a button, not an anchor: the route stays
  } finally {
    delete (Element.prototype as Partial<Element>).scrollIntoView
  }
})

test('with every link settled the head says no link is open and how many are settled by you, and no retry is offered', async () => {
  serve([link(1, { settled: handAt('closed', NEWER) }), link(2, { settled: handAt('unreachable', OLDER) })])
  render(<App />)
  expect(await screen.findByRole('heading', { level: 2, name: 'Keine offenen Links · 2 von dir erledigt' })).toBeVisible()
  expect(screen.queryByRole('list', { name: 'Offene Links' })).toBeNull()
  expect(screen.queryByRole('button', { name: /Alle erneut versuchen/ })).toBeNull()
  expect(settledRows()).toHaveLength(2)
})

test('"Alle erneut versuchen" counts and sends the open rows only', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const list = [1, 2, 3, 4, 5].map((n) => link(n))
  list.push(link(6, { settled: handAt('closed', OLDER) }), link(7, { settled: handAt('unreachable', NEWER) }))
  const calls = serve(list, null, {
    'POST /alert-mails/runs': { status: 202, body: { run_id: 'r1' } },
    'GET /alert-mails/runs/r1': { body: runOf(list.slice(0, 5), { 0: 'running' }) },
  })
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Alle erneut versuchen (5)' }))
  await screen.findByRole('button', { name: 'Lauf abbrechen' })
  const start = calls.find((call) => call.method === 'POST' && call.path === '/alert-mails/runs')!
  expect((start.body as { entries: { url: string }[] }).entries.map((entry) => entry.url))
    .toEqual(list.slice(0, 5).map((item) => item.url))
})

test('a refused set says why: 404 the link is gone, 409 a run holds it, else a retry hint; the row stays open', async () => {
  serve([link(1), link(2), link(3)], null, {
    'PATCH /unsettled-links': (call) => {
      const url = (call.body as { url: string }).url
      return url.endsWith('/1') ? { status: 404, body: { error: 'not found' } }
        : url.endsWith('/2') ? { status: 409, body: { error: 'link in run' } }
          : { status: 500, body: { error: 'internal error', detail: 'x' } }
    },
  })
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  await openSettleMenu(rows()[0])
  await userEvent.keyboard('{Enter}')
  expect(await screen.findByText('„Stelle 1“ ist nicht mehr in der Liste.')).toHaveAttribute('role', 'status')
  await openSettleMenu(rows()[1])
  await userEvent.keyboard('{Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent('Dieser Link wird gerade von einem Lauf abgerufen. Danach kannst du ihn von Hand erledigen.')
  await openSettleMenu(rows()[2])
  await userEvent.keyboard('{Enter}')
  await vi.waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Das Erledigen hat nicht geklappt. Versuch es noch einmal.'))
  expect(rows()).toHaveLength(3)
  expect(screen.queryByText(/^Von dir erledigt/)).toBeNull()
})

test('a set refused because the list is unreadable says so, not the retry hint; the row stays open', async () => {
  serve([link(1)], null, {
    'PATCH /unsettled-links': { status: 503, body: { error: 'unsettled links unreadable', detail: 'x' } },
  })
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  await openSettleMenu(rows()[0])
  await userEvent.keyboard('{Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent(UNREADABLE_IN_LIST)
  expect(screen.getByRole('alert')).not.toHaveTextContent('Versuch es noch einmal')
  expect(screen.getByRole('alert')).not.toHaveTextContent('nichts hinzugefügt')
  expect(rows()).toHaveLength(1)
})

test('a removal refused because the list is unreadable says so, without "nichts hinzugefügt"', async () => {
  serve([link(1)], null, {
    'DELETE /unsettled-links': { status: 503, body: { error: 'unsettled links unreadable', detail: 'x' } },
  })
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  await userEvent.click(within(rows()[0]).getByRole('button', { name: 'Entfernen' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(UNREADABLE_IN_LIST)
  expect(screen.getByRole('alert')).not.toHaveTextContent('nichts hinzugefügt')
  expect(rows()).toHaveLength(1)
})

test('a refused undo says so and keeps the row in the section', async () => {
  serve([link(1, { settled: handAt('closed', OLDER) })], null, {
    'PATCH /unsettled-links': { status: 500, body: { error: 'internal error', detail: 'x' } },
  })
  render(<App />)
  await userEvent.click(await screen.findByText('Von dir erledigt (1)'))
  await userEvent.click(within(settledRows()[0]).getByRole('button', { name: 'Rückgängig' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Das Rückgängigmachen hat nicht geklappt. Versuch es noch einmal.')
  expect(settledRows()).toHaveLength(1)
})

test('an undo refused because the list is unreadable says so', async () => {
  serve([link(1, { settled: handAt('closed', OLDER) })], null, {
    'PATCH /unsettled-links': { status: 503, body: { error: 'unsettled links unreadable', detail: 'x' } },
  })
  render(<App />)
  await userEvent.click(await screen.findByText('Von dir erledigt (1)'))
  await userEvent.click(within(settledRows()[0]).getByRole('button', { name: 'Rückgängig' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(UNREADABLE_IN_LIST)
  expect(screen.getByRole('alert')).not.toHaveTextContent('nichts hinzugefügt')
  expect(settledRows()).toHaveLength(1)
})

test('the tab with a settled row and its section open has no accessibility violations', async () => {
  serve([link(1), link(2, { settled: handAt('closed', OLDER) })])
  const { container } = render(<App />)
  await userEvent.click(await screen.findByText('Von dir erledigt (1)'))
  expect(await axe(container)).toHaveNoViolations()
})

// ---- long-failing links ----

/** A long-failing row: two tries, the last 5 days after the link entered the list (or `over`). */
const longFailing = (n: number, over: Partial<UnsettledLink> = {}) =>
  link(n, { tries: 2, added_at: '2026-11-28T09:00:00Z', last_tried_at: '2026-12-03T09:00:00Z', ...over })
const ADVICE = 'Ein weiterer Versuch hilft hier vermutlich nicht. Öffne den Link selbst und erledige ihn von Hand, oder entferne ihn.'

test('a long-failing row shows "Über 9 Tage erfolglos" next to its outcome word, and only that row', async () => {
  serve([longFailing(1, { added_at: '2026-11-24T09:00:00Z', last_tried_at: '2026-12-03T14:00:00Z' }), link(2, { tries: 2 })])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  const [first, second] = rows()
  expect(first).toHaveTextContent('Nicht gelesen')
  expect(within(first).getByText('Über 9 Tage erfolglos')).toBeVisible()
  const pill = within(first).getByText('Über 9 Tage erfolglos')
  expect(pill.parentElement).toBe(within(first).getByText('Nicht gelesen').parentElement)
  // A calendar icon, and the text in the row's neutral colour: no tone class on the pill or its wrapper (the outcome word has one).
  expect(pill.querySelector('svg')).not.toBeNull()
  expect(pill.className).not.toMatch(/\btext-(danger|muted-foreground)\b/)
  expect(pill.parentElement!.className).not.toMatch(/\btext-(danger|muted-foreground)\b/)
  expect(second).not.toHaveTextContent('erfolglos')
})

test('the advice on settling a long-failing link by hand shows on that row only', async () => {
  serve([longFailing(1), link(2)])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  expect(rows()[0]).toHaveTextContent(ADVICE)
  expect(rows()[1]).not.toHaveTextContent('Ein weiterer Versuch hilft hier vermutlich nicht')
})

test('a long-failing link with an older try comes before a link tried today, each group in the served order', async () => {
  serve([link(1, { last_tried_at: '2026-12-03T08:05:00Z' }), longFailing(2, { last_tried_at: '2026-12-02T09:00:00Z' }),
         link(3), longFailing(4)])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  expect(rows().map((row) => /Stelle \d/.exec(row.textContent!)![0])).toEqual(['Stelle 2', 'Stelle 4', 'Stelle 1', 'Stelle 3'])
})

test('a long-failing link a run still has to fetch shows "Wartet", the pill and the advice', async () => {
  serve([longFailing(1, { state: 'waiting', in_run: true })], 'r1')
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  expect(rows()[0]).toHaveTextContent('Wartet')
  expect(rows()[0]).toHaveTextContent('Über 5 Tage erfolglos')
  expect(rows()[0]).toHaveTextContent(ADVICE)
})

test('a long-failing link settled by hand shows no pill in the section, and the undo shows it long-failing again', async () => {
  const list = [longFailing(1)]
  serve(list)
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  await openSettleMenu(rows()[0])
  await userEvent.keyboard('{Enter}')
  await screen.findByRole('heading', { level: 2, name: 'Keine offenen Links · 1 von dir erledigt' })
  await userEvent.click(sectionSummary(1))
  expect(settledRows()[0]).not.toHaveTextContent('erfolglos')
  expect(settledRows()[0]).not.toHaveTextContent('Ein weiterer Versuch')
  await userEvent.click(within(settledRows()[0]).getByRole('button', { name: 'Rückgängig' }))
  await screen.findByRole('heading', { level: 2, name: '1 offener Link, zum Entscheiden' })
  expect(rows()[0]).toHaveTextContent('Über 5 Tage erfolglos')
  expect(rows()[0]).toHaveTextContent(ADVICE)
})

test('"Alle erneut versuchen" sends the open links in the served order, a long-failing one among them', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const list = [link(1), longFailing(2), link(3)]
  const calls = serve(list, null, {
    'POST /alert-mails/runs': { status: 202, body: { run_id: 'r1' } },
    'GET /alert-mails/runs/r1': { body: runOf(list, { 0: 'running' }) },
  })
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Alle erneut versuchen (3)' }))
  await screen.findByRole('button', { name: 'Lauf abbrechen' })
  const start = calls.find((call) => call.method === 'POST' && call.path === '/alert-mails/runs')!
  expect((start.body as { entries: { url: string }[] }).entries.map((entry) => entry.url))
    .toEqual(list.map((item) => item.url))
})

test('the head adds the long-failing links: "4 offene Links, 2 davon zum Entscheiden · 1 von dir erledigt"', async () => {
  serve([link(1), longFailing(2), longFailing(3), link(4), longFailing(5, { settled: handAt('closed', OLDER) })])
  render(<App />)
  expect(await screen.findByRole('heading', { level: 2, name: '4 offene Links, 2 davon zum Entscheiden · 1 von dir erledigt' })).toBeVisible()
})

test('a single open link that is long-failing reads "1 offener Link, zum Entscheiden"', async () => {
  serve([longFailing(1)])
  render(<App />)
  expect(await screen.findByRole('heading', { level: 2, name: '1 offener Link, zum Entscheiden' })).toBeVisible()
})

test('without a long-failing link the head names the open links only', async () => {
  serve([link(1), link(2, { tries: 2 }), link(3)])
  render(<App />)
  const heading = await screen.findByRole('heading', { level: 2, name: '3 offene Links' })
  expect(heading).not.toHaveTextContent('zum Entscheiden')
})

// Served [1, 2, 3] sorts to [1, 3, 2]: the row after Stelle 1 is Stelle 3 in the sorted list, Stelle 2 in the served one.
test('removing the first long-failing row focuses the next row of the sorted list', async () => {
  serve([longFailing(1), link(2), longFailing(3)])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  expect(rows().map((row) => /Stelle \d/.exec(row.textContent!)![0])).toEqual(['Stelle 1', 'Stelle 3', 'Stelle 2'])
  await userEvent.click(within(rows()[0]).getByRole('button', { name: 'Entfernen' }))
  await screen.findByRole('heading', { level: 2, name: '2 offene Links, 1 davon zum Entscheiden' })
  expect(rows()[0]).toHaveTextContent('Stelle 3')
  expect(within(rows()[0]).getByRole('button', { name: 'Entfernen' })).toHaveFocus()
})

test('setting the first long-failing row by hand focuses the next row of the sorted list', async () => {
  serve([longFailing(1), link(2), longFailing(3)])
  render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  await openSettleMenu(rows()[0])
  await userEvent.keyboard('{Enter}')
  await screen.findByRole('heading', { level: 2, name: '2 offene Links, 1 davon zum Entscheiden · 1 von dir erledigt' })
  expect(rows()[0]).toHaveTextContent('Stelle 3')
  expect(within(rows()[0]).getByRole('button', { name: 'Von Hand erledigen' })).toHaveFocus()
})

test('the tab with a long-failing row has no accessibility violations', async () => {
  serve([longFailing(1), link(2)])
  const { container } = render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  expect(await axe(container)).toHaveNoViolations()
})

test('the tab has no accessibility violations', async () => {
  serve([link(1), link(2, { state: 'unclear' }), link(3, { state: 'not_reached', tries: 0, last_tried_at: null, attempts: [] })])
  const { container } = render(<App />)
  await screen.findByRole('list', { name: 'Offene Links' })
  expect(await axe(container)).toHaveNoViolations()
})
