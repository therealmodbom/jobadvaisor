import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { UNREADABLE_LIST } from '@/components/alert-pick'
import { axe } from '@/test-axe'
import { pending, stubApi } from '@/test-api'
import { MAILBOX, POOL } from '@/test-fixtures'
import App from '@/App'
import { IntakeView } from './IntakeView'
import { POLL_MS } from './PoolView'

const URL = 'https://jobs.example.com/postings/48213'
const HOSTS = { 'GET /policy-pack/login-wall-hosts': { body: { hosts: ['linkedin.com', 'xing.com'] } } }
const POSTING = {
  title: 'Data Analyst (m/w/d)', company: 'Grünwerk Solar', location_raw: 'Kiel',
  source_type: 'url', urls: [URL], text: 'Wir suchen …',
}

function stored(posting: object = {}, screening = true) {
  return { status: 201, body: { posting_id: 'p-1', posting: { ...POSTING, ...posting },
                                duplicate: false, duplicate_by: null, similarity: null, reopened: false,
                                attempts: [], screening } }
}

async function submitUrl() {
  await userEvent.type(screen.getByLabelText('Link zur Anzeige'), URL)
  await userEvent.click(screen.getByRole('button', { name: 'Hinzufügen' }))
}

beforeEach(() => {
  sessionStorage.clear()
})

afterEach(() => {
  window.location.hash = ''
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

test('the link source is named for one or several links', () => {
  stubApi(HOSTS)
  render(<IntakeView />)
  expect(screen.getByRole('button', { name: 'Link(s)' })).toHaveAttribute('aria-pressed', 'true')
})

test('a running intake shows progress and takes no second submission', async () => {
  const calls = stubApi({ ...HOSTS, 'POST /postings': pending })
  render(<IntakeView />)
  await submitUrl()
  expect(screen.getByRole('status')).toHaveTextContent('Anzeige wird hinzugefügt')
  const button = screen.getByRole('button', { name: 'Wird hinzugefügt…' })
  expect(button).toBeDisabled()
  await userEvent.click(button)
  expect(calls.filter((call) => call.method === 'POST')).toHaveLength(1)
  expect(calls.at(-1)!.body).toEqual({ url: URL })
})

test('a failed link lists the attempts and offers text and PDF', async () => {
  stubApi({ ...HOSTS, 'POST /postings': { status: 422, body: {
    error: 'posting not found', detail: 'no attempt yielded the posting',
    attempts: [{ step: 'plain', url: URL, outcome: 'login form' },
               { step: 'rendered', url: URL, outcome: 'login form' }] } } })
  render(<IntakeView />)
  await submitUrl()
  const alert = await screen.findByRole('alert')
  expect(within(alert).getByText(/Einfacher Abruf/)).toBeVisible()
  expect(within(alert).getByText(/Abruf im Browser/)).toBeVisible()
  await userEvent.click(within(alert).getByRole('button', { name: 'Text einfügen' }))
  expect(screen.getByLabelText('Anzeigentext')).toBeVisible()
})

const URL_B = 'https://jobs.example.com/postings/dead'
const URL_C = 'https://jobs.example.com/postings/50001'
const BATCH = { 'POST /postings/batch': { body: { results: [
  { url: URL, outcome: 'stored', posting_id: 'p-1' },
  { url: URL_B, outcome: 'failed', detail: 'no attempt yielded the posting',
    attempts: [{ step: 'plain', url: URL_B, outcome: 'http 404' },
               { step: 'rendered', url: URL_B, outcome: 'http 404' }] },
  { url: URL_C, outcome: 'duplicate', posting_id: 'p-2', duplicate_by: 'url' },
] } } }

async function submitLines(...lines: string[]) {
  await userEvent.type(screen.getByLabelText('Link zur Anzeige'), lines.join('{Enter}'))
  await userEvent.click(screen.getByRole('button', { name: 'Hinzufügen' }))
}

test('several links go out in one batch, one per line, blank lines dropped', async () => {
  const calls = stubApi({ ...HOSTS, ...BATCH })
  render(<IntakeView />)
  await submitLines(` ${URL} `, '', URL_B, URL_C)
  await screen.findByRole('list', { name: 'Ergebnis je Link' })
  expect(calls.filter((call) => call.method === 'POST')).toEqual([
    { method: 'POST', path: '/postings/batch', body: { urls: [URL, URL_B, URL_C] } }])
})

test('each link shows its outcome, and a failed one the attempts with the text and PDF options', async () => {
  stubApi({ ...HOSTS, ...BATCH })
  render(<IntakeView />)
  await submitLines(URL, URL_B, URL_C)
  const list = await screen.findByRole('list', { name: 'Ergebnis je Link' })
  const items = within(list).getAllByRole('listitem').filter((item) => item.parentElement === list)
  expect(items).toHaveLength(3)
  expect(within(items[0]).getByText('Hinzugefügt')).toBeVisible()
  expect(within(items[0]).getByRole('link', { name: 'Anzeige ansehen' }))
    .toHaveAttribute('href', '#/anzeigen/p-1')
  expect(within(items[1]).getByText('Nicht gelesen')).toBeVisible()
  expect(within(items[1]).getByText(/Einfacher Abruf/)).toBeVisible()
  expect(within(items[1]).getByText(/Abruf im Browser/)).toBeVisible()
  expect(within(items[2]).getByText('Schon gespeichert')).toBeVisible()
  await userEvent.click(within(items[1]).getByRole('button', { name: 'Text einfügen' }))
  expect(screen.getByLabelText('Anzeigentext')).toBeVisible()
})

test.each(['text', 'similar_text'] as const)(
  'a link of a batch added to a stored posting for a %s duplicate reads "Schon gespeichert, Link übernommen"', async (by) => {
    stubApi({ ...HOSTS, 'POST /postings/batch': { body: { results: [
      { url: URL, outcome: 'duplicate', posting_id: 'p-4', duplicate_by: by },
      { url: URL_C, outcome: 'duplicate', posting_id: 'p-2', duplicate_by: 'url' },
    ] } } })
    render(<IntakeView />)
    await submitLines(URL, URL_C)
    const list = await screen.findByRole('list', { name: 'Ergebnis je Link' })
    const items = within(list).getAllByRole('listitem').filter((item) => item.parentElement === list)
    expect(within(items[0]).getByText('Schon gespeichert, Link übernommen')).toBeVisible()
    expect(within(items[0]).getByRole('link', { name: 'Anzeige ansehen' })).toHaveAttribute('href', '#/anzeigen/p-4')
    expect(within(items[1]).getByText('Schon gespeichert')).toBeVisible()
    expect(within(items[1]).queryByText(/Link übernommen/)).toBeNull()
  })

test('a running batch shows progress and takes no second submission', async () => {
  const calls = stubApi({ ...HOSTS, 'POST /postings/batch': pending })
  render(<IntakeView />)
  await submitLines(URL, URL_B)
  expect(screen.getByRole('status')).toHaveTextContent('Anzeige wird hinzugefügt')
  await userEvent.click(screen.getByRole('button', { name: 'Wird hinzugefügt…' }))
  expect(calls.filter((call) => call.method === 'POST')).toHaveLength(1)
})

test('a failed batch request keeps the typed links and offers a retry', async () => {
  stubApi({ ...HOSTS, 'POST /postings/batch': { status: 500, body: { error: 'internal error' } } })
  render(<IntakeView />)
  await submitLines(URL, URL_B)
  expect(await screen.findByRole('alert')).toHaveTextContent('Anzeige konnte nicht hinzugefügt werden')
  expect(screen.getByLabelText('Link zur Anzeige')).toHaveValue(`${URL}\n${URL_B}`)
  expect(screen.getByRole('button', { name: 'Erneut versuchen' })).toBeVisible()
})

test('a new posting links its stored page beside the original ad', async () => {
  stubApi({ ...HOSTS, 'POST /postings': stored() })
  render(<IntakeView />)
  await submitUrl()
  expect(await screen.findByRole('link', { name: 'Anzeige ansehen' })).toHaveAttribute('href', '#/anzeigen/p-1')
  expect(screen.getByRole('link', { name: 'Anzeige öffnen' })).toHaveAttribute('href', URL)
})

test('a posting that was already stored links the stored page it matched', async () => {
  stubApi({ ...HOSTS, 'POST /postings': { status: 200, body: { ...stored().body, posting_id: 'p-7',
                                                               duplicate: true, duplicate_by: 'url' } } })
  render(<IntakeView />)
  await submitUrl()
  expect(await screen.findByRole('heading', { name: 'Schon gespeichert' })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Anzeige ansehen' })).toHaveAttribute('href', '#/anzeigen/p-7')
  expect(screen.getByText(/es wurde nichts Neues gespeichert/)).toBeVisible()
  expect(screen.queryByRole('meter')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Als eigene Anzeige speichern' })).toBeNull()
})

function byText(over: object = {}) {
  return { status: 200, body: { ...stored().body, posting_id: 'p-7', duplicate: true, duplicate_by: 'similar_text',
                                similarity: 87, reopened: false, ...over } }
}

test('a link added to a stored posting for a similar text says so, shows the meter and offers its own posting', async () => {
  stubApi({ ...HOSTS, 'POST /postings': byText() })
  render(<IntakeView />)
  await submitUrl()
  expect(await screen.findByRole('heading', { name: 'Schon gespeichert' })).toBeVisible()
  expect(screen.getByText('Der Link ist neu, aber der Anzeigentext ähnelt dieser gespeicherten Anzeige. '
    + 'Der Link wurde ihr hinzugefügt. Das sind die gespeicherten Felder.')).toBeVisible()
  expect(screen.getByRole('meter', { name: 'Textähnlichkeit' })).toHaveAttribute('aria-valuetext', '87 %')
  expect(screen.getByRole('button', { name: 'Als eigene Anzeige speichern' })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Anzeige ansehen' })).toHaveAttribute('href', '#/anzeigen/p-7')
})

test('the same text says "gleicht" and the meter stands at its green end', async () => {
  stubApi({ ...HOSTS, 'POST /postings': byText({ duplicate_by: 'text', similarity: 100 }) })
  render(<IntakeView />)
  await submitUrl()
  expect(await screen.findByText(/der Anzeigentext gleicht dieser gespeicherten Anzeige/)).toBeVisible()
  const meter = screen.getByRole('meter', { name: 'Textähnlichkeit' })
  expect(meter).toHaveAttribute('aria-valuenow', '100')
  expect((meter.firstElementChild as HTMLElement).style.left).toBe('100%')
})

test('the availability is mentioned only when the added link turned the posting available', async () => {
  stubApi({ ...HOSTS, 'POST /postings': byText({ reopened: true }) })
  render(<IntakeView />)
  await submitUrl()
  expect(await screen.findByText('Der Link ist neu, aber der Anzeigentext ähnelt dieser gespeicherten Anzeige. '
    + 'Der Link wurde ihr hinzugefügt, sie ist wieder als verfügbar markiert. Das sind die gespeicherten Felder.')).toBeVisible()
})

test('a pasted text that is a duplicate by text shows no meter and no way to store it as its own posting', async () => {
  stubApi({ ...HOSTS, 'POST /postings': byText({ similarity: 95 }) })
  render(<IntakeView />)
  await userEvent.click(screen.getByRole('button', { name: 'Text einfügen' }))
  await userEvent.type(screen.getByLabelText('Anzeigentext'), 'Wir suchen …')
  await userEvent.click(screen.getByRole('button', { name: 'Hinzufügen' }))
  expect(await screen.findByRole('heading', { name: 'Schon gespeichert' })).toBeVisible()
  expect(screen.getByText(/es wurde nichts Neues gespeichert/)).toBeVisible()
  expect(screen.queryByText(/Der Link/)).toBeNull()
  expect(screen.queryByRole('meter')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Als eigene Anzeige speichern' })).toBeNull()
})

test('storing a link as its own posting asks first, naming the stored posting, and cancelling stores nothing', async () => {
  const calls = stubApi({ ...HOSTS, 'POST /postings': byText() })
  const { container } = render(<IntakeView />)
  await submitUrl()
  await screen.findByRole('meter')
  expect(await axe(container)).toHaveNoViolations()
  await userEvent.click(await screen.findByRole('button', { name: 'Als eigene Anzeige speichern' }))
  const confirm = screen.getByRole('group', { name: /Als eigene Anzeige speichern\?/ })
  expect(within(confirm).getByRole('button', { name: 'Ja, als eigene Anzeige speichern' })).toHaveFocus()
  expect(await axe(container)).toHaveNoViolations()
  expect(confirm).toHaveTextContent('Der Link wird von „Data Analyst (m/w/d)“ bei Grünwerk Solar gelöst und als '
    + 'eigene Anzeige gespeichert. Die Seite wird dafür noch einmal abgerufen.')
  expect(calls.filter((call) => call.method === 'POST')).toHaveLength(1)
  await userEvent.click(within(confirm).getByRole('button', { name: 'Abbrechen' }))
  expect(screen.queryByRole('group', { name: /Als eigene Anzeige speichern\?/ })).toBeNull()
  expect(screen.getByRole('button', { name: 'Als eigene Anzeige speichern' })).toHaveFocus()
  expect(screen.getByRole('heading', { name: 'Schon gespeichert' })).toBeVisible()
  expect(calls.filter((call) => call.method === 'POST')).toHaveLength(1)
})

test('confirmed, the link goes out again with force and the new posting replaces the duplicate', async () => {
  const answers = [byText(), { status: 201, body: { ...stored().body, posting_id: 'p-8' } }]
  const calls = stubApi({ ...HOSTS, 'POST /postings': () => answers.shift()! })
  render(<IntakeView />)
  await submitUrl()
  await userEvent.click(await screen.findByRole('button', { name: 'Als eigene Anzeige speichern' }))
  await userEvent.click(screen.getByRole('button', { name: 'Ja, als eigene Anzeige speichern' }))
  expect(await screen.findByRole('heading', { name: 'Anzeige hinzugefügt' })).toBeVisible()
  expect(calls.filter((call) => call.method === 'POST').map((call) => call.body))
    .toEqual([{ url: URL }, { url: URL, force: 'true' }])
  expect(screen.getByRole('link', { name: 'Anzeige ansehen' })).toHaveAttribute('href', '#/anzeigen/p-8')
  expect(screen.queryByRole('meter')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Als eigene Anzeige speichern' })).toBeNull()
  expect(screen.getByRole('heading', { name: 'Anzeige hinzugefügt' })).toHaveFocus()
})

test('a forced add that fails says so and its retry sends it forced again', async () => {
  const answers = [byText(), { status: 500, body: { error: 'internal error' } },
                   { status: 201, body: { ...stored().body, posting_id: 'p-8' } }]
  const calls = stubApi({ ...HOSTS, 'POST /postings': () => answers.shift()! })
  render(<IntakeView />)
  await submitUrl()
  await userEvent.click(await screen.findByRole('button', { name: 'Als eigene Anzeige speichern' }))
  await userEvent.click(screen.getByRole('button', { name: 'Ja, als eigene Anzeige speichern' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Anzeige konnte nicht hinzugefügt werden')
  await userEvent.click(screen.getByRole('button', { name: 'Erneut versuchen' }))
  expect(await screen.findByRole('heading', { name: 'Anzeige hinzugefügt' })).toBeVisible()
  expect(calls.filter((call) => call.method === 'POST').map((call) => call.body))
    .toEqual([{ url: URL }, { url: URL, force: 'true' }, { url: URL, force: 'true' }])
})

test('a forced add whose page is no longer read keeps the link on the stored posting and offers no text or PDF', async () => {
  const notFound = { status: 422, body: { error: 'posting not found', detail: 'no attempt yielded the posting',
                                          attempts: [{ step: 'plain', url: URL, outcome: 'status 404' }] } }
  const answers = [byText(), notFound, notFound]
  const calls = stubApi({ ...HOSTS, 'POST /postings': () => answers.shift()! })
  render(<IntakeView />)
  await submitUrl()
  await userEvent.click(await screen.findByRole('button', { name: 'Als eigene Anzeige speichern' }))
  await userEvent.click(screen.getByRole('button', { name: 'Ja, als eigene Anzeige speichern' }))
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Der Link bleibt bei der gespeicherten Anzeige.')
  expect(within(alert).queryByRole('button', { name: 'Text einfügen' })).toBeNull()
  expect(within(alert).queryByRole('button', { name: 'PDF hochladen' })).toBeNull()
  await userEvent.click(within(alert).getByRole('button', { name: 'Link erneut versuchen' }))
  await screen.findByRole('alert')
  expect(calls.filter((call) => call.method === 'POST').map((call) => call.body))
    .toEqual([{ url: URL }, { url: URL, force: 'true' }, { url: URL, force: 'true' }])
})

test('a corrected field is saved through PATCH', async () => {
  const calls = stubApi({ ...HOSTS, 'POST /postings': stored(),
    'PATCH /postings/p-1': ({ body }) => ({ body: { posting_id: 'p-1',
                                                    posting: { ...POSTING, ...(body as object) } } }) })
  render(<IntakeView />)
  await submitUrl()
  const company = await screen.findByLabelText('Firma')
  expect(company).toHaveValue('Grünwerk Solar')
  await userEvent.clear(company)
  await userEvent.type(company, 'Grünwerk Solar GmbH')
  await userEvent.click(screen.getByRole('button', { name: 'Korrekturen speichern' }))
  expect(await screen.findByText('Korrekturen gespeichert')).toBeVisible()
  expect(calls.at(-1)).toEqual({ method: 'PATCH', path: '/postings/p-1',
                                 body: { company: 'Grünwerk Solar GmbH' } })
})

test('an emptied field is not reported as saved', async () => {
  const calls = stubApi({ ...HOSTS, 'POST /postings': stored() })
  render(<IntakeView />)
  await submitUrl()
  await userEvent.clear(await screen.findByLabelText('Firma'))
  await userEvent.click(screen.getByRole('button', { name: 'Korrekturen speichern' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Titel, Firma und Ort dürfen nicht leer sein')
  expect(screen.queryByText('Korrekturen gespeichert')).toBeNull()
  expect(calls.filter((call) => call.method === 'PATCH')).toEqual([])
})

test('a flagged posting names its categories and can be released', async () => {
  const guard = { flagged: true, categories: ['instructions_for_ai'], checked_by: 'mistral',
                  checked_at: '2026-10-12T10:00:00Z' }
  const calls = stubApi({ ...HOSTS, 'POST /postings': stored({ guard }),
    'PATCH /postings/p-1': { body: { posting_id: 'p-1', posting: { ...POSTING,
      guard: { ...guard, released_at: '2026-10-12T10:01:00Z' } } } } })
  render(<IntakeView />)
  await submitUrl()
  expect(await screen.findByText(/Anweisungen an eine KI/)).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Anzeige freigeben' }))
  expect(await screen.findByText(/Freigegeben/)).toBeVisible()
  expect(calls.at(-1)).toEqual({ method: 'PATCH', path: '/postings/p-1', body: { release: true } })
})

test('screening off is said plainly', async () => {
  stubApi({ ...HOSTS, 'POST /postings': stored({}, false) })
  render(<IntakeView />)
  await submitUrl()
  expect(await screen.findByText(/Inhaltsprüfung ist aus/)).toBeVisible()
})

test('the login-walled host list is edited and saved', async () => {
  const calls = stubApi({ ...HOSTS,
    'PUT /policy-pack/login-wall-hosts': ({ body }) => ({ body }) })
  render(<IntakeView />)
  const list = await screen.findByRole('list', { name: 'Seiten mit Login-Pflicht' })
  expect(within(list).getByText('xing.com')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'xing.com entfernen' }))
  await userEvent.type(screen.getByLabelText('Neue Seite'), ' https://WWW.Jobs.Example.com/x ')
  await userEvent.click(screen.getByRole('button', { name: 'Seite hinzufügen' }))
  expect(screen.getByText('Ungespeicherte Änderungen')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Liste speichern' }))
  expect(await screen.findByText(/Gespeichert. Der nächste Link nutzt diese Liste./)).toBeVisible()
  expect(calls.at(-1)).toEqual({ method: 'PUT', path: '/policy-pack/login-wall-hosts',
                                 body: { hosts: ['linkedin.com', 'jobs.example.com'] } })
})

const TRACKING = 'GET /policy-pack/tracking-hosts'

test('the tracking host editor warns about clicks before saving, adds a host and saves the list', async () => {
  const calls = stubApi({ ...HOSTS, [TRACKING]: { body: { hosts: ['trk.example.com'] } },
    'PUT /policy-pack/tracking-hosts': ({ body }) => ({ body }) })
  render(<IntakeView />)
  const section = (await screen.findByRole('heading', { name: 'Tracking-Hosts' })).closest('section')!
  expect(within(section).getByText(/Die Vorschau kann beim Anbieter Klicks auslösen\./)).toBeVisible()
  expect(within(section).getByText(/Die Seite der Anzeige verbucht das als Klick und als Login in deinem Konto\./)).toBeVisible()
  expect(within(section).getByText(/Ein Tracking-Host ist der Dienst, über den ein Absender jeden Link seiner Mail leitet/)).toBeVisible()
  expect(await within(section).findByText('trk.example.com')).toBeVisible()
  await userEvent.type(within(section).getByLabelText('Neuer Tracking-Host'), ' https://WWW.Click.Example.com/x ')
  await userEvent.click(within(section).getByRole('button', { name: 'Tracking-Host hinzufügen' }))
  await userEvent.click(within(section).getByRole('button', { name: 'Tracking-Hosts speichern' }))
  expect(await within(section).findByText(/Gespeichert\. Die nächste Vorschau nutzt diese Liste\./)).toBeVisible()
  expect(calls.at(-1)).toEqual({ method: 'PUT', path: '/policy-pack/tracking-hosts',
                                 body: { hosts: ['trk.example.com', 'click.example.com'] } })
})

test('the tracking host editor shows the validation error of a rejected host and keeps the list', async () => {
  stubApi({ ...HOSTS, [TRACKING]: { body: { hosts: [] } },
    'PUT /policy-pack/tracking-hosts': { status: 422, body: { error: 'invalid host', detail: 'not a host name: bad host' } } })
  render(<IntakeView />)
  const section = (await screen.findByRole('heading', { name: 'Tracking-Hosts' })).closest('section')!
  await userEvent.type(await within(section).findByLabelText('Neuer Tracking-Host'), 'bad host')
  await userEvent.click(within(section).getByRole('button', { name: 'Tracking-Host hinzufügen' }))
  await userEvent.click(within(section).getByRole('button', { name: 'Tracking-Hosts speichern' }))
  expect(await within(section).findByRole('alert')).toHaveTextContent('Kein gültiger Hostname: bad host')
  expect(within(section).getByText('bad host')).toBeVisible()
})

test('removing the last tracking host and saving stores an empty list', async () => {
  const calls = stubApi({ ...HOSTS, [TRACKING]: { body: { hosts: ['trk.example.com'] } },
    'PUT /policy-pack/tracking-hosts': ({ body }) => ({ body }) })
  render(<IntakeView />)
  const section = (await screen.findByRole('heading', { name: 'Tracking-Hosts' })).closest('section')!
  await userEvent.click(await within(section).findByRole('button', { name: 'trk.example.com entfernen' }))
  expect(within(section).getByText(/Keine Tracking-Hosts eingetragen/)).toBeVisible()
  await userEvent.click(within(section).getByRole('button', { name: 'Tracking-Hosts speichern' }))
  expect(await within(section).findByText(/Gespeichert\./)).toBeVisible()
  expect(calls.at(-1)).toEqual({ method: 'PUT', path: '/policy-pack/tracking-hosts', body: { hosts: [] } })
})

test('the batch results have no accessibility violations', async () => {
  stubApi({ ...HOSTS, ...BATCH })
  const { container } = render(<IntakeView />)
  await submitLines(URL, URL_B, URL_C)
  await screen.findByRole('list', { name: 'Ergebnis je Link' })
  expect(await axe(container)).toHaveNoViolations()
})

const RUN_KEY = 'jobadvaisor.alert-run'
const RUN_ROW = { url: 'https://www.linkedin.com/jobs/view/4100000101', title: 'Stelle 1' }
const alertRun = (state: string, status: string) => ({ run_id: 'r1', status, error: null, total: 1,
  done: state === 'running' ? 0 : 1, entries: [{ ...RUN_ROW, state }] })

test('the alert-mail source shows the paste field and hides the link form', async () => {
  stubApi(HOSTS)
  render(<IntakeView />)
  await userEvent.click(screen.getByRole('button', { name: 'Alert-Mail' }))
  expect(screen.getByRole('button', { name: 'Alert-Mail' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: 'Link(s)' })).toHaveAttribute('aria-pressed', 'false')
  expect(screen.getByLabelText('Alert-Mail', { selector: 'textarea' })).toBeVisible()
  expect(screen.queryByLabelText('Link zur Anzeige')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Hinzufügen' })).not.toBeInTheDocument()
})

test('the mailbox source offers the mailbox check instead of an input field, and asks nothing before it is chosen', async () => {
  const calls = stubApi({ ...HOSTS, 'GET /mailbox': { body: MAILBOX } })
  render(<IntakeView />)
  expect(calls.some((call) => call.path === '/mailbox')).toBe(false)
  await userEvent.click(screen.getByRole('button', { name: 'Postfach' }))
  expect(screen.getByRole('button', { name: 'Postfach' })).toHaveAttribute('aria-pressed', 'true')
  expect(await screen.findByRole('button', { name: 'Postfach prüfen' })).toBeVisible()
  expect(screen.queryByLabelText('Link zur Anzeige')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Hinzufügen' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Link(s)' }))
  expect(screen.getByRole('button', { name: 'Postfach prüfen', hidden: true })).not.toBeVisible()
})

test('the alert-mail field stays hidden while another source shows', () => {
  stubApi(HOSTS)
  render(<IntakeView />)
  expect(screen.getByLabelText('Alert-Mail', { selector: 'textarea' })).not.toBeVisible()
  expect(screen.getByLabelText('Link zur Anzeige')).toBeVisible()
})

test('the text button of a failed alert entry switches to the text source', async () => {
  sessionStorage.setItem(RUN_KEY, 'r1')
  stubApi({ ...HOSTS, 'GET /alert-mails/runs/r1': { body: alertRun('failed', 'done') } })
  render(<IntakeView />)
  await userEvent.click(screen.getByRole('button', { name: 'Alert-Mail' }))
  const run = await screen.findByRole('list', { name: 'Stand je Anzeige' })
  await userEvent.click(within(run).getByRole('button', { name: 'Text einfügen' }))
  expect(screen.getAllByRole('button', { name: 'Text einfügen' })[0]).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByLabelText('Anzeigentext')).toBeVisible()
})

test('the PDF button of a failed alert entry switches to the PDF source', async () => {
  sessionStorage.setItem(RUN_KEY, 'r1')
  stubApi({ ...HOSTS, 'GET /alert-mails/runs/r1': { body: alertRun('failed', 'done') } })
  render(<IntakeView />)
  await userEvent.click(screen.getByRole('button', { name: 'Alert-Mail' }))
  await userEvent.click(await screen.findByRole('button', { name: 'PDF hochladen' }))
  expect(screen.getByRole('button', { name: 'PDF' })).toHaveAttribute('aria-pressed', 'true')
})

test('switching the source away and back keeps a running alert run polling', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  sessionStorage.setItem(RUN_KEY, 'r1')
  let reads = 0
  stubApi({ ...HOSTS, 'GET /alert-mails/runs/r1': () => ({ body: alertRun('running', 'running'), n: ++reads }) })
  render(<IntakeView />)
  await userEvent.click(screen.getByRole('button', { name: 'Alert-Mail' }), { advanceTimers: vi.advanceTimersByTime })
  await screen.findByRole('list', { name: 'Stand je Anzeige' })
  await userEvent.click(screen.getByRole('button', { name: 'Link(s)' }), { advanceTimers: vi.advanceTimersByTime })
  const before = reads
  await act(() => vi.advanceTimersByTimeAsync(POLL_MS * 2))
  expect(reads).toBeGreaterThan(before)
  await userEvent.click(screen.getByRole('button', { name: 'Alert-Mail' }), { advanceTimers: vi.advanceTimersByTime })
  expect(screen.getByRole('list', { name: 'Stand je Anzeige' })).toBeVisible()
  vi.useRealTimers()
})

test('the intake view has no accessibility violations', async () => {
  stubApi({ ...HOSTS, 'POST /postings': stored() })
  const { container } = render(<IntakeView />)
  await submitUrl()
  await screen.findByLabelText('Firma')
  expect(await axe(container)).toHaveNoViolations()
})

// --- closed outcome (3.6) ---------------------------------------------------------------------

const GONE_ATTEMPTS = [{ step: 'plain', url: URL, outcome: 'HTTP 404' },
                       { step: 'loop:search_alternative_source', url: URL, outcome: 'ok' }]

test('a closed link shows "Stelle geschlossen" with the attempts and offers no text or PDF', async () => {
  stubApi({ ...HOSTS, 'POST /postings': { status: 422, body: {
    error: 'posting not found', detail: 'closed', closed: true, attempts: GONE_ATTEMPTS } } })
  render(<IntakeView />)
  await submitUrl()
  const panel = await screen.findByRole('status', { name: 'Stelle geschlossen' })
  expect(within(panel).getByRole('heading', { name: 'Stelle geschlossen' })).toBeVisible()
  expect(panel).toHaveTextContent('Es wurde nichts gespeichert.')
  expect(panel).toHaveTextContent('Einfacher Abruf: Stelle geschlossen (HTTP 404)')
  expect(panel).toHaveTextContent('Websuche nach einer anderen Quelle: keine Anzeige gefunden')
  expect(screen.queryByRole('alert')).toBeNull()
  expect(within(panel).queryByRole('button')).toBeNull()
})

test('a closed link keeps its link for another try', async () => {
  const calls = stubApi({ ...HOSTS, 'POST /postings': { status: 422, body: {
    error: 'posting not found', detail: 'closed', closed: true, attempts: GONE_ATTEMPTS } } })
  render(<IntakeView />)
  await submitUrl()
  await screen.findByRole('status', { name: 'Stelle geschlossen' })
  expect(screen.getByLabelText('Link zur Anzeige')).toHaveValue(URL)
  expect(calls.filter((call) => call.method === 'POST')).toHaveLength(1)
})

test('a closed page is named in German whatever the way it was found', async () => {
  stubApi({ ...HOSTS, 'POST /postings': { status: 422, body: {
    error: 'posting not found', detail: 'closed', closed: true, attempts: [
      { step: 'plain', url: URL, outcome: 'HTTP 410' },
      { step: 'rendered', url: URL, outcome: 'closed page (redirect)' },
      { step: 'plain', url: URL, outcome: 'closed page (page text)' }] } } })
  render(<IntakeView />)
  await submitUrl()
  const panel = await screen.findByRole('status', { name: 'Stelle geschlossen' })
  expect(panel).toHaveTextContent('Einfacher Abruf: Stelle geschlossen (HTTP 410)')
  expect(panel).toHaveTextContent('Abruf im Browser: Stelle geschlossen (Weiterleitung auf eine geschlossene Stelle)')
  expect(panel).toHaveTextContent('Einfacher Abruf: Stelle geschlossen (Seite meldet die Stelle als geschlossen)')
})

test('a failed link with a plain failure still offers text and PDF, beside the closed one', async () => {
  stubApi({ ...HOSTS, 'POST /postings': { status: 422, body: {
    error: 'posting not found', detail: 'x', attempts: [{ step: 'plain', url: URL, outcome: 'HTTP 503' }] } } })
  render(<IntakeView />)
  await submitUrl()
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Einfacher Abruf: fehlgeschlagen (HTTP 503)')
  expect(within(alert).getByRole('button', { name: 'Text einfügen' })).toBeVisible()
})

const BATCH_CLOSED = { 'POST /postings/batch': { body: { results: [
  { url: URL, outcome: 'stored', posting_id: 'p-1' },
  { url: URL_B, outcome: 'closed', detail: 'closed',
    attempts: [{ step: 'plain', url: URL_B, outcome: 'HTTP 404' },
               { step: 'loop:search_alternative_source', url: URL_B, outcome: 'ok' }] },
  { url: URL_C, outcome: 'failed', detail: 'no attempt yielded the posting',
    attempts: [{ step: 'plain', url: URL_C, outcome: 'HTTP 503' }] },
] } } }

test('a closed link among several shows "Stelle geschlossen" with its attempts and no text or PDF option', async () => {
  stubApi({ ...HOSTS, ...BATCH_CLOSED })
  render(<IntakeView />)
  await submitLines(URL, URL_B, URL_C)
  const list = await screen.findByRole('list', { name: 'Ergebnis je Link' })
  const items = within(list).getAllByRole('listitem').filter((item) => item.parentElement === list)
  expect(within(items[1]).getByText('Stelle geschlossen')).toBeVisible()
  expect(items[1]).toHaveTextContent('Nichts gespeichert.')
  expect(items[1]).toHaveTextContent('Einfacher Abruf: Stelle geschlossen (HTTP 404)')
  expect(items[1]).toHaveTextContent('Websuche nach einer anderen Quelle: keine Anzeige gefunden')
  expect(within(items[1]).queryByRole('button')).toBeNull()
  expect(within(items[1]).queryByRole('link')).toBeNull()
  expect(within(items[0]).getByText('Hinzugefügt')).toBeVisible()
  expect(within(items[2]).getByText('Nicht gelesen')).toBeVisible()
  expect(within(items[2]).getByRole('button', { name: 'Text einfügen' })).toBeVisible()
})

test('a single link the user settled by hand shows the mark and the link to „Offene Links“, and no posting', async () => {
  stubApi({ ...HOSTS, 'POST /postings': { status: 409, body: {
    error: 'settled by hand', detail: 'settled by hand: closed', settled: { outcome: 'closed' } } } })
  render(<IntakeView />)
  await submitUrl()
  const result = await screen.findByRole('status', { name: 'Von dir als geschlossen markiert' })
  expect(within(result).getByRole('link', { name: 'In „Offene Links“ ansehen' })).toHaveAttribute('href', '#/offene-links')
  expect(result).toHaveTextContent('Es wurde nichts abgerufen und nichts gespeichert.')
  expect(screen.queryByText('Anzeige hinzugefügt')).toBeNull()
  expect(screen.queryByLabelText('Titel')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

test('the other hand outcome reads "nicht erreichbar markiert"', async () => {
  stubApi({ ...HOSTS, 'POST /postings': { status: 409, body: {
    error: 'settled by hand', detail: 'x', settled: { outcome: 'unreachable' } } } })
  render(<IntakeView />)
  await submitUrl()
  expect(await screen.findByRole('status', { name: 'Von dir als nicht erreichbar markiert' })).toBeVisible()
})

const BATCH_SETTLED = { 'POST /postings/batch': { body: { results: [
  { url: URL, outcome: 'stored', posting_id: 'p-1' },
  { url: URL_B, outcome: 'settled', settled: { outcome: 'unreachable' } },
  { url: URL_C, outcome: 'duplicate', posting_id: 'p-2', duplicate_by: 'url' },
] } } }

test('a settled link among several shows its mark and the link to „Offene Links“, and is not counted as stored', async () => {
  stubApi({ ...HOSTS, ...BATCH_SETTLED })
  render(<IntakeView />)
  await submitLines(URL, URL_B, URL_C)
  const list = await screen.findByRole('list', { name: 'Ergebnis je Link' })
  const items = within(list).getAllByRole('listitem').filter((item) => item.parentElement === list)
  expect(items[1]).toHaveTextContent('Von dir als nicht erreichbar markiert')
  expect(items[1]).toHaveTextContent(URL_B)
  expect(within(items[1]).getByRole('link', { name: 'In „Offene Links“ ansehen' })).toHaveAttribute('href', '#/offene-links')
  expect(within(items[1]).queryByRole('link', { name: 'Anzeige ansehen' })).toBeNull()
  expect(within(items[1]).queryByRole('button')).toBeNull()
  expect(items[1].className).not.toMatch(/danger/)
  expect(screen.getByRole('heading', { name: '2 von 3 Links gespeichert' })).toBeVisible()
  expect(screen.getByText('Ein Link ist von dir erledigt. Die anderen sind gespeichert.')).toBeVisible()
})

test('a single link refused because the list of open links is unreadable says so', async () => {
  stubApi({ ...HOSTS, 'POST /postings': { status: 503, body: {
    error: 'unsettled links unreadable', detail: 'unsettled-links.json: not valid JSON' } } })
  render(<IntakeView />)
  await submitUrl()
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent(UNREADABLE_LIST)
  expect(alert).not.toHaveTextContent('Beim Speichern')
})

test('a batch row that failed because the list of open links is unreadable says so, not "muss mit http beginnen"', async () => {
  stubApi({ ...HOSTS, 'POST /postings/batch': { body: { results: [
    { url: URL, outcome: 'failed', error: 'unsettled links unreadable', detail: 'unsettled-links.json: not valid JSON' },
    { url: URL_B, outcome: 'failed', detail: 'url must be an http or https address' },
  ] } } })
  render(<IntakeView />)
  await submitLines(URL, URL_B)
  const list = await screen.findByRole('list', { name: 'Ergebnis je Link' })
  const items = within(list).getAllByRole('listitem').filter((item) => item.parentElement === list)
  expect(items[0]).toHaveTextContent(UNREADABLE_LIST)
  expect(items[0]).not.toHaveTextContent('http://')
  expect(items[1]).toHaveTextContent('Er muss mit http:// oder https:// beginnen.')  // another cause keeps its text
  expect(items[1]).not.toHaveTextContent(UNREADABLE_LIST)
})

test('the hand-settled intake outcomes have no axe violations', async () => {
  stubApi({ ...HOSTS, ...BATCH_SETTLED })
  const { container } = render(<IntakeView />)
  await submitLines(URL, URL_B, URL_C)
  await screen.findByRole('list', { name: 'Ergebnis je Link' })
  expect(await axe(container)).toHaveNoViolations()
})

test('the batch heading counts a closed link as not stored and says so', async () => {
  stubApi({ ...HOSTS, ...BATCH_CLOSED })
  render(<IntakeView />)
  await submitLines(URL, URL_B, URL_C)
  expect(await screen.findByRole('heading', { name: '1 von 3 Links gespeichert' })).toBeVisible()
  expect(screen.getByText('Eine Stelle ist geschlossen, bei einem Link hat das Lesen nicht geklappt. Die anderen sind gespeichert.')).toBeVisible()
})

test('a batch with only closed links says so without a failure', async () => {
  stubApi({ ...HOSTS, 'POST /postings/batch': { body: { results: [
    { url: URL, outcome: 'closed', detail: 'closed', attempts: [{ step: 'plain', url: URL, outcome: 'HTTP 410' }] },
    { url: URL_B, outcome: 'stored', posting_id: 'p-1' }] } } })
  render(<IntakeView />)
  await submitLines(URL, URL_B)
  expect(await screen.findByText('Eine Stelle ist geschlossen. Die anderen sind gespeichert.')).toBeVisible()
  expect(screen.queryByText(/hat das Lesen nicht geklappt/)).toBeNull()
})

test('a batch where nothing was stored does not say the others are stored', async () => {
  stubApi({ ...HOSTS, 'POST /postings/batch': { body: { results: [
    { url: URL, outcome: 'closed', detail: 'closed', attempts: [{ step: 'plain', url: URL, outcome: 'HTTP 410' }] },
    { url: URL_C, outcome: 'failed', detail: 'no attempt yielded the posting',
      attempts: [{ step: 'plain', url: URL_C, outcome: 'HTTP 503' }] }] } } })
  render(<IntakeView />)
  await submitLines(URL, URL_C)
  expect(await screen.findByRole('heading', { name: '0 von 2 Links gespeichert' })).toBeVisible()
  expect(screen.getByText('Eine Stelle ist geschlossen, bei einem Link hat das Lesen nicht geklappt.')).toBeVisible()
  expect(screen.queryByText(/Die anderen sind gespeichert/)).toBeNull()
})

test('the closed intake outcomes have no axe violations', async () => {
  stubApi({ ...HOSTS, ...BATCH_CLOSED })
  const { container } = render(<IntakeView />)
  await submitLines(URL, URL_B, URL_C)
  await screen.findByRole('list', { name: 'Ergebnis je Link' })
  expect(await axe(container)).toHaveNoViolations()
})

// ---- text or PDF for an entry of „Offene Links“ (openspec/changes/archive/2026-12-17-215-open-link-as-text) ----

const OPEN_A = { url: 'https://jobs.example.com/a', title: 'Stelle A' }
const OPEN_B = { url: 'https://jobs.example.com/b', title: 'Stelle B' }
const LOCKED_X = { title: 'Senior AI Engineer (m/w/d)', reason: 'timeout', added_at: '2026-12-02T08:00:00Z' }

const openRow = (entry: { url: string; title: string }) => ({
  ...entry, source: 'mailbox', state: 'unread', tries: 1, added_at: '2026-12-01T08:00:00Z',
  last_tried_at: '2026-12-01T09:00:00Z', attempts: [], reason: null, settled: null, in_run: false,
})

/** Serves the app on „Offene Links“ with `links` open and `locked` without a link; `POST
 * /postings` answers `answer` and, when it succeeds and names an entry, drops that entry. */
function serveOpenLinks(answer: object | ((call: { body: unknown }) => object),
                        links = [openRow(OPEN_A), openRow(OPEN_B)], locked = [{ ...LOCKED_X }]) {
  return stubApi({
    ...HOSTS,
    'GET /pool': { body: POOL },
    'GET /unsettled-links': () => ({ body: { links, run_id: null, locked } }),
    'POST /postings': (call) => {
      const reply = (typeof answer === 'function' ? answer(call) : answer) as { status?: number }
      const form = call.body as { open_link?: string; locked_title?: string }
      if ((reply.status ?? 200) < 300) {
        links.splice(0, links.length, ...links.filter((row) => row.url !== form.open_link))
        locked.splice(0, locked.length, ...locked.filter((entry) => entry.title !== form.locked_title))
      }
      return reply
    },
  })
}

const openRows = () => Array.from(screen.getByRole('list', { name: 'Offene Links' }).children) as HTMLElement[]
const sources = () => within(screen.getByRole('group', { name: 'Quelle der Anzeige' }))
const entryResult = (entry: { removed: boolean; linked: boolean }, over: object = {}) => {
  const reply = stored({ urls: entry.linked ? [OPEN_A.url] : [], source_type: 'text' })
  return { ...reply, body: { ...reply.body, entry, ...over } }
}

async function openTextFor(row: number) {
  window.location.hash = '#/offene-links'
  await screen.findByRole('list', { name: 'Offene Links' })
  await userEvent.click(within(openRows()[row]).getByRole('button', { name: 'Text einfügen' }))
}

async function pasteAndAdd(text = 'Wir suchen eine Backend-Entwicklerin.') {
  await userEvent.type(screen.getByLabelText('Anzeigentext'), text)
  await userEvent.click(screen.getByRole('button', { name: 'Hinzufügen' }))
}

test('„Text einfügen“ of an open link names it in the text form, with an empty field that has the focus', async () => {
  serveOpenLinks(entryResult({ removed: true, linked: true }))
  render(<App />)
  await openTextFor(0)
  expect(sources().getByRole('button', { name: 'Text einfügen' })).toHaveAttribute('aria-pressed', 'true')
  const note = screen.getByText('Für den offenen Link „Stelle A“').parentElement!
  expect(note).toHaveClass('bg-muted')
  expect(within(note).getByRole('link', { name: /Stelle A/ })).toHaveAttribute('href', OPEN_A.url)
  expect(within(note).getByRole('link', { name: /Stelle A/ })).toHaveAttribute('target', '_blank')
  expect(note).toHaveTextContent('Nach dem Speichern verschwindet er aus „Offene Links“. Die Anzeige bekommt diesen Link, außer er liegt auf einem Tracking-Host.')
  const field = screen.getByLabelText('Anzeigentext')
  expect(field).toHaveValue('')
  expect(field).toHaveFocus()
  expect(await axe(document.body)).toHaveNoViolations()
})

test('a row without a title is named by its link', async () => {
  serveOpenLinks(entryResult({ removed: true, linked: true }), [openRow({ url: OPEN_A.url, title: '' })])
  render(<App />)
  await openTextFor(0)
  expect(screen.getByText(`Für den offenen Link „${OPEN_A.url}“`)).toBeVisible()
})

test('the add of a named open link sends the link, and the result says the posting got it and the entry left the list', async () => {
  const calls = serveOpenLinks(entryResult({ removed: true, linked: true }))
  render(<App />)
  await openTextFor(0)
  expect(await screen.findByRole('link', { name: 'Anzeige hinzufügen, 3 offene Links' })).toBeVisible()
  await pasteAndAdd()
  expect(calls.find((call) => call.method === 'POST')!.body).toEqual(
    { text: 'Wir suchen eine Backend-Entwicklerin.', open_link: OPEN_A.url })
  expect(await screen.findByText('Die Anzeige hat den Link bekommen.')).toBeVisible()
  expect(screen.getByText('Der Eintrag ist aus „Offene Links“ verschwunden.')).toBeVisible()
  expect(screen.getByRole('link', { name: 'In „Offene Links“ ansehen' })).toHaveAttribute('href', '#/offene-links')
  expect(screen.getByRole('link', { name: 'Anzeige öffnen' })).toHaveAttribute('href', OPEN_A.url)
  expect(await screen.findByRole('link', { name: 'Anzeige hinzufügen, 2 offene Links' })).toBeVisible()
  expect(sources().getByRole('button', { name: 'Offene Links, 2 offene Links' })).toBeVisible()
  expect(screen.queryByText(/Für den offenen Link/)).toBeNull()
})

test('the second link after the first opens with an empty field, so the first text cannot go to it', async () => {
  serveOpenLinks(entryResult({ removed: true, linked: true }))
  render(<App />)
  await openTextFor(0)
  await pasteAndAdd()
  await screen.findByText('Die Anzeige hat den Link bekommen.')
  await openTextFor(0)
  expect(screen.getByText('Für den offenen Link „Stelle B“')).toBeVisible()
  expect(screen.getByLabelText('Anzeigentext')).toHaveValue('')
  expect(screen.getByLabelText('Anzeigentext')).toHaveFocus()
})

test('„Text einfügen“ of an entry under „Ohne Link“ names it without a link or a promise of one, and sends its title', async () => {
  const calls = serveOpenLinks(entryResult({ removed: true, linked: false }))
  render(<App />)
  window.location.hash = '#/offene-links'
  const locked = await screen.findByRole('list', { name: 'Ohne Link' })
  await userEvent.click(within(locked).getByRole('button', { name: 'Text einfügen' }))
  const note = screen.getByText('Für den Eintrag „Senior AI Engineer (m/w/d)“ ohne Link').parentElement!
  expect(note).toHaveTextContent('Nach dem Speichern verschwindet er aus „Offene Links“.')
  expect(note).not.toHaveTextContent('Tracking-Host')
  expect(within(note).queryByRole('link')).toBeNull()
  expect(screen.getByLabelText('Anzeigentext')).toHaveFocus()
  await pasteAndAdd()
  expect(calls.find((call) => call.method === 'POST')!.body).toEqual(
    { text: 'Wir suchen eine Backend-Entwicklerin.', locked_title: LOCKED_X.title })
  expect(await screen.findByText('Der Eintrag ist aus „Offene Links“ verschwunden.')).toBeVisible()
  expect(screen.queryByText(/Die Anzeige hat (den|diesen) Link/)).toBeNull()
})

test('switching to „PDF“ keeps the named link, and the PDF goes for it', async () => {
  const calls = serveOpenLinks(entryResult({ removed: true, linked: true }))
  render(<App />)
  await openTextFor(0)
  await userEvent.click(sources().getByRole('button', { name: 'PDF' }))
  expect(screen.getByText('Für den offenen Link „Stelle A“')).toBeVisible()
  const file = new File(['%PDF'], 'stelle.pdf', { type: 'application/pdf' })
  await userEvent.upload(screen.getByLabelText('Anzeige als PDF'), file)
  await userEvent.click(screen.getByRole('button', { name: 'Hinzufügen' }))
  const body = calls.find((call) => call.method === 'POST')!.body as Record<string, unknown>
  expect(body.open_link).toBe(OPEN_A.url)
  expect(body.file).toBeInstanceOf(File)
})

test('„PDF hochladen“ of a named entry clears a file chosen before and focuses the file field', async () => {
  serveOpenLinks(entryResult({ removed: true, linked: true }))
  render(<App />)
  await openTextFor(0)
  await userEvent.click(sources().getByRole('button', { name: 'PDF' }))
  await userEvent.upload(screen.getByLabelText('Anzeige als PDF'), new File(['%PDF'], 'a.pdf', { type: 'application/pdf' }))
  await openTextFor(1)
  await userEvent.click(sources().getByRole('button', { name: 'PDF' }))
  expect((screen.getByLabelText('Anzeige als PDF') as HTMLInputElement).files).toHaveLength(0)
})

test('„Zuordnung lösen“ removes the note, keeps the text and adds it without the link', async () => {
  const calls = serveOpenLinks(stored())
  render(<App />)
  await openTextFor(0)
  await userEvent.type(screen.getByLabelText('Anzeigentext'), 'Text')
  await userEvent.click(screen.getByRole('button', { name: 'Zuordnung lösen' }))
  expect(screen.queryByText(/Für den offenen Link/)).toBeNull()
  expect(screen.getByLabelText('Anzeigentext')).toHaveValue('Text')
  await userEvent.click(screen.getByRole('button', { name: 'Hinzufügen' }))
  expect(calls.find((call) => call.method === 'POST')!.body).toEqual({ text: 'Text' })
  expect(await screen.findByRole('heading', { name: 'Anzeige hinzugefügt' })).toBeVisible()
  expect(screen.queryByText(/Offene Links“ verschwunden/)).toBeNull()
})

test('leaving the named form for „Link(s)“ and choosing „Text einfügen“ among the sources names no entry', async () => {
  serveOpenLinks(stored())
  render(<App />)
  await openTextFor(0)
  await userEvent.click(sources().getByRole('button', { name: 'Link(s)' }))
  await userEvent.click(sources().getByRole('button', { name: 'Text einfügen' }))
  expect(screen.queryByText(/Für den offenen Link/)).toBeNull()
})

test('a link on a tracking host: the result says the posting did not get it and shows it', async () => {
  serveOpenLinks(entryResult({ removed: true, linked: false }))
  render(<App />)
  await openTextFor(0)
  await pasteAndAdd()
  expect(await screen.findByText('Die Anzeige hat den Link nicht bekommen, weil er auf einem Tracking-Host liegt.')).toBeVisible()
  const result = screen.getByRole('heading', { name: 'Anzeige hinzugefügt' }).closest('section')!
  expect(within(result).getByRole('link', { name: /Stelle A/ })).toHaveAttribute('href', OPEN_A.url)
  expect(within(result).getByText('Der Eintrag ist aus „Offene Links“ verschwunden.')).toBeVisible()
})

test('a posting that had the link already: the result says so, shows the stored posting and no meter', async () => {
  serveOpenLinks(entryResult({ removed: true, linked: true }, { duplicate: true, duplicate_by: 'url' }))
  render(<App />)
  await openTextFor(0)
  await pasteAndAdd()
  expect(await screen.findByRole('heading', { name: 'Schon gespeichert' })).toBeVisible()
  expect(screen.getByText('Die Anzeige hat diesen Link schon.')).toBeVisible()
  expect(screen.getByText('Der Eintrag ist aus „Offene Links“ verschwunden.')).toBeVisible()
  expect(screen.queryByRole('meter')).toBeNull()
})

test('an entry still in the list: the result shows the posting as added and asks to remove the entry there', async () => {
  serveOpenLinks(entryResult({ removed: false, linked: true }))
  render(<App />)
  await openTextFor(0)
  await pasteAndAdd()
  expect(await screen.findByRole('heading', { name: 'Anzeige hinzugefügt' })).toBeVisible()
  expect(screen.getByText('Die Anzeige hat den Link bekommen.')).toBeVisible()
  expect(screen.getByText('Der Eintrag steht noch unter „Offene Links“. Entferne ihn dort.')).toBeVisible()
  expect(screen.getByRole('link', { name: 'In „Offene Links“ ansehen' })).toBeVisible()
})

test('a duplicate by similar text that got the open link says so, with the meter and without „Als eigene Anzeige speichern“', async () => {
  serveOpenLinks(entryResult({ removed: true, linked: true },
                             { posting_id: 'p-7', duplicate: true, duplicate_by: 'similar_text', similarity: 87 }))
  render(<App />)
  await openTextFor(0)
  await pasteAndAdd()
  expect(await screen.findByText('Der Link ist neu, aber der Anzeigentext ähnelt dieser gespeicherten Anzeige. '
    + 'Der Link wurde ihr hinzugefügt. Das sind die gespeicherten Felder.')).toBeVisible()
  expect(screen.getByRole('meter', { name: 'Textähnlichkeit' })).toHaveAttribute('aria-valuetext', '87 %')
  expect(screen.getByText('87 %', { selector: 'span.font-bold' })).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Als eigene Anzeige speichern' })).toBeNull()
  expect(screen.queryByText('Die Anzeige hat den Link bekommen.')).toBeNull()
  expect(screen.getByLabelText('Titel')).toHaveValue(POSTING.title)
  expect(screen.getByText('Der Eintrag ist aus „Offene Links“ verschwunden.')).toBeVisible()
})

test('a duplicate by text that did not get a tracking link says so, without the meter', async () => {
  serveOpenLinks(entryResult({ removed: true, linked: false },
                             { duplicate: true, duplicate_by: 'text', similarity: 100 }))
  render(<App />)
  await openTextFor(0)
  await pasteAndAdd()
  expect(await screen.findByText(/es wurde nichts Neues gespeichert/)).toBeVisible()
  expect(screen.getByText('Die Anzeige hat den Link nicht bekommen, weil er auf einem Tracking-Host liegt.')).toBeVisible()
  expect(screen.queryByRole('meter')).toBeNull()
})

test.each([
  [{ status: 409, body: { error: 'link in run', detail: 'x' } },
   'Ein Lauf ruft diesen Link gerade ab. Danach kannst du den Text hinzufügen.'],
  [{ status: 503, body: { error: 'policy pack unreadable', detail: 'ValueError' } },
   'Die Regeln (policy-pack.json) sind nicht lesbar. Es wurde nichts hinzugefügt.'],
  [{ status: 503, body: { error: 'unsettled links unreadable', detail: 'unsettled-links.json: x' } }, UNREADABLE_LIST],
])('a refused add says why and keeps the text and the named entry (%#)', async (answer, message) => {
  const calls = serveOpenLinks(answer)
  render(<App />)
  await openTextFor(0)
  await pasteAndAdd()
  expect(await screen.findByText(message)).toBeVisible()
  expect(screen.getByLabelText('Anzeigentext')).toHaveValue('Wir suchen eine Backend-Entwicklerin.')
  expect(screen.getByText('Für den offenen Link „Stelle A“')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Erneut versuchen' }))
  expect(calls.filter((call) => call.method === 'POST').map((call) => call.body)).toEqual([
    { text: 'Wir suchen eine Backend-Entwicklerin.', open_link: OPEN_A.url },
    { text: 'Wir suchen eine Backend-Entwicklerin.', open_link: OPEN_A.url }])
})
