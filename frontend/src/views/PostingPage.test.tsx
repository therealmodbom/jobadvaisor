import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { PostingPageData, RatingBody } from '@/api'
import { POLL_MS } from '@/lib/run'
import { axe } from '@/test-axe'
import { pending, stubApi } from '@/test-api'
import { label, POOL, ratingAnswer, row } from '@/test-fixtures'
import { PostingPage } from './PostingPage'

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const posting = { title: 'Data Analyst (m/w/d)', company: 'Grünwerk Solar', location_raw: 'Kiel',
  source_type: 'url' as const, urls: ['https://example.com/job', 'https://other.example/x'],
  text: 'Du wertest Daten aus.\nUnd baust Dashboards.' }

/** A page answer: a scored, rated posting with one example, unless `changes` says otherwise. */
const page = (changes: Partial<PostingPageData> = {}): PostingPageData => ({
  row: row('p1', 'Data Analyst (m/w/d)', { score: 8,
    label: { verdict: 'positive', chips: ['great-stack'], note: 'Passt zu meinem Profil.', rated_at: '2026-10-12T08:00:00+00:00' } }),
  posting,
  score: { score: 8, reasoning: 'Viel SQL, passt zu deinen Beispielen.', example_ids: ['ex1'], scored_at: '2026-10-13T08:00:00+00:00' },
  examples: [{ posting_id: 'ex1', title: 'Analyst Energie', company: 'Nordblatt' }],
  checkable: true, reason_chips: POOL.reason_chips, screening: true, delete_blocked: null, ...changes,
})

test('shows heading, text, original link, score with reasoning, examples, rating, status and no origin', async () => {
  stubApi({ 'GET /postings/p1': { body: page() } })
  render(<PostingPage postingId="p1" />)
  expect(await screen.findByRole('heading', { level: 1, name: 'Data Analyst (m/w/d)' })).toBeVisible()
  expect(screen.getByText('Grünwerk Solar, Kiel')).toBeVisible()
  expect(screen.getByRole('link', { name: 'Zurück zur Liste' })).toHaveAttribute('href', '#/pool')
  expect(screen.getByRole('link', { name: /Originalanzeige öffnen/ })).toHaveAttribute('href', 'https://example.com/job')
  expect(screen.getByText('8')).toBeVisible()
  expect(screen.getByText('Viel SQL, passt zu deinen Beispielen.')).toBeVisible()
  expect(screen.getByText('Verglichen mit:')).toBeVisible()
  expect(screen.getByRole('link', { name: /Analyst Energie/ })).toHaveAttribute('href', '#/anzeigen/ex1')
  expect(screen.getByText('Bewertet: Ja')).toBeVisible()
  expect(screen.getByText('great stack')).toBeVisible()
  expect(screen.getByDisplayValue('Passt zu meinem Profil.')).toBeVisible()
  expect(screen.getByRole('combobox', { name: /Bewerbungsstatus/ })).toHaveValue('open')
  expect(screen.getByText(/Du wertest Daten aus\./)).toBeVisible()
  expect(screen.queryByText(/Importiert aus/)).toBeNull()
  await waitFor(() => expect(document.title).toBe('Data Analyst (m/w/d) – JobAdvAIsor'))
})

test('shows when the posting was added, above the title, which stays the heading name', async () => {
  stubApi({ 'GET /postings/p1': { body: page() } })
  render(<PostingPage postingId="p1" />)
  const heading = await screen.findByRole('heading', { level: 1 })
  const line = screen.getByText('Hinzugefügt 10.10.2026, 09:12')
  expect(line).toBeVisible()
  expect(line.compareDocumentPosition(heading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(heading).toHaveAccessibleName('Data Analyst (m/w/d)')
  expect(line.closest('time')).toHaveAttribute('datetime', '2026-10-10T07:12:00.000Z')
})

test('shows "Noch keine Bewertung" without a rating, and origin when set', async () => {
  stubApi({ 'GET /postings/p1': { body: page({
    row: row('p1', 'Data Analyst (m/w/d)', { origin: { table: 'jobs_alt', fit: 'gut', status: 'beworben' } }) }) } })
  render(<PostingPage postingId="p1" />)
  expect(await screen.findByText('Noch keine Bewertung')).toBeVisible()
  expect(screen.getByText('Importiert aus jobs_alt, Einschätzung: gut, Status: beworben')).toBeVisible()
})

test('an unscored posting points to the pass', async () => {
  stubApi({ 'GET /postings/p1': { body: page({ row: row('p1', 'Data Analyst (m/w/d)', { state: 'unscored', score: null }),
    score: null, examples: [] }) } })
  render(<PostingPage postingId="p1" />)
  expect(await screen.findByText('Noch kein Score – starte in der Liste „Anzeigen ohne Score scoren“.')).toBeVisible()
  expect(screen.queryByText('noch kein Score')).toBeNull()
  expect(screen.queryByText('Verglichen mit:')).toBeNull()
})

test('a rated posting without a score keeps the hint and offers the score button', async () => {
  stubApi({ 'GET /postings/p1': { body: page({ row: row('p1', 'Data Analyst (m/w/d)', { state: 'unscored', score: null,
    label: label('positive') }), score: null, examples: [] }) } })
  render(<PostingPage postingId="p1" />)
  expect(await screen.findByText('Noch kein Score – starte in der Liste „Anzeigen ohne Score scoren“.')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Score berechnen' })).toBeEnabled()
})

test('a rated posting with an unreadable score keeps "Score unlesbar" beside the button', async () => {
  stubApi({ 'GET /postings/b': { body: page({ row: row('b', 'X', { state: 'unscored', score: null, label: label('negative'),
    score_problem: 'scores/b.json ist nicht lesbar' }), score: null, examples: [] }) } })
  render(<PostingPage postingId="b" />)
  expect(await screen.findByText(/Score unlesbar/)).toBeVisible()
  expect(screen.getByRole('button', { name: 'Score berechnen' })).toBeEnabled()
})

/** The answer of a single score for `p1`: the page with the score `value`. */
const scored = (value: number) => ({ ...page({ row: row('p1', 'Data Analyst (m/w/d)', { score: value }),
  score: { score: value, reasoning: `Neu: ${value} von 10.`, example_ids: [], scored_at: '2026-11-11T08:00:00+00:00' },
  examples: [] }), counter: POOL.counter, next_pass: POOL.next_pass })

test('a re-score keeps the old score marked as recomputing, then shows the new one', async () => {
  let answer: (value: unknown) => void = () => {}
  const calls = stubApi({ 'GET /postings/p1': { body: page() },
    'POST /postings/p1/score': () => new Promise<{ body: unknown }>((resolve) => { answer = (body) => resolve({ body }) }) as Promise<never> })
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Neu berechnen' }))
  const section = screen.getByRole('region', { name: 'Score' })
  expect(within(section).getByRole('button', { name: 'Wird berechnet …' })).toBeVisible()
  expect(within(section).getByText('8')).toBeVisible()
  expect(within(section).getByText(/wird neu berechnet/)).toBeVisible()
  expect(within(section).getByText('Viel SQL, passt zu deinen Beispielen.')).toBeVisible()
  expect(section).toHaveAttribute('aria-busy', 'true')
  answer(scored(9))
  expect(await within(section).findByText('Neu: 9 von 10.')).toBeVisible()
  expect(within(section).getByText('9')).toBeVisible()
  expect(within(section).queryByText(/wird neu berechnet/)).toBeNull()
  expect(within(section).queryByText('Verglichen mit:')).toBeNull()
  expect(within(section).getByRole('button', { name: 'Neu berechnen' })).toBeEnabled()
  expect(calls.filter((call) => call.method === 'POST').map((call) => call.path)).toEqual(['/postings/p1/score'])
})

test('a score on an unscored posting replaces the hint with score and reasoning', async () => {
  stubApi({ 'GET /postings/p1': { body: page({ row: row('p1', 'Data Analyst (m/w/d)', { state: 'unscored', score: null }),
    score: null, examples: [] }) }, 'POST /postings/p1/score': { body: scored(6) } })
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Score berechnen' }))
  expect(await screen.findByText('Neu: 6 von 10.')).toBeVisible()
  expect(screen.queryByText(/starte in der Liste/)).toBeNull()
})

test('a failed score shows the error and keeps the old score', async () => {
  stubApi({ 'GET /postings/p1': { body: page() },
    'POST /postings/p1/score': { status: 502, body: { error: 'scoring failed', detail: 'ConnectionError: down' } } })
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Neu berechnen' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Der Score konnte nicht berechnet werden. Versuch es noch einmal.')
  expect(screen.getByText('Viel SQL, passt zu deinen Beispielen.')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Erneut versuchen' })).toBeEnabled()
})

test('a held refusal on the click reloads the page and the button turns disabled with its reason', async () => {
  let loads = 0
  stubApi({ 'GET /postings/p1': () => ({ body: ++loads === 1 ? page({ row: row('p1', 'Data Analyst (m/w/d)', { state: 'unscored', score: null }), score: null, examples: [] })
    : page({ row: row('p1', 'Data Analyst (m/w/d)', { state: 'held', score: null, categories: ['instructions_for_ai'] }), score: null, examples: [] }) }),
  'POST /postings/p1/score': { status: 409, body: { error: 'held', detail: 'instructions_for_ai' } } })
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Score berechnen' }))
  const button = await screen.findByRole('button', { name: 'Score berechnen' })
  await waitFor(() => expect(button).toBeDisabled())
  expect(button).toHaveAccessibleDescription(/Der Inhaltsfilter hält diese Anzeige zurück/)
  expect(screen.queryByRole('alert')).toBeNull()
})

test('held and excluded postings say why, an unreadable score says so', async () => {
  stubApi({ 'GET /postings/h': { body: page({ row: row('h', 'X', { state: 'held', score: null, categories: ['instructions_for_ai'] }), score: null }) },
    'GET /postings/e': { body: page({ row: row('e', 'X', { state: 'excluded', score: null, rules: ['keine-vertriebsjobs'] }), score: null }) },
    'GET /postings/b': { body: page({ row: row('b', 'X', { state: 'unscored', score: null, score_problem: 'scores/b.json ist nicht lesbar' }), score: null }) } })
  const { rerender } = render(<PostingPage postingId="h" />)
  expect(await screen.findByText('zurückgehalten: Anweisungen an eine KI')).toBeVisible()
  rerender(<PostingPage postingId="e" />)
  expect(await screen.findByText('ausgeschlossen: keine-vertriebsjobs')).toBeVisible()
  rerender(<PostingPage postingId="b" />)
  expect(await screen.findByText(/Score unlesbar/)).toBeVisible()
  expect(screen.getByText(/scores\/b\.json ist nicht lesbar/)).toBeInTheDocument()
})

test('changing the status sends a PATCH and shows the new status', async () => {
  const calls = stubApi({ 'GET /postings/p1': { body: page() }, 'PATCH /postings/p1': { body: { posting_id: 'p1', posting } } })
  render(<PostingPage postingId="p1" />)
  await userEvent.selectOptions(await screen.findByRole('combobox', { name: /Bewerbungsstatus/ }), 'applied')
  expect(calls.find((call) => call.method === 'PATCH')?.body).toEqual({ status: 'applied' })
  expect(await screen.findByDisplayValue('wartet auf Antwort')).toBeVisible()
})

test('the status menu offers the six statuses in order and shows the stored one', async () => {
  stubApi({ 'GET /postings/p1': { body: page({ row: row('p1', 'Data Analyst (m/w/d)', { status: 'interview' }) }) } })
  render(<PostingPage postingId="p1" />)
  const select = await screen.findByRole('combobox', { name: /Bewerbungsstatus/ })
  expect(within(select).getAllByRole('option').map((option) => option.textContent)).toEqual(
    ['offen', 'in Arbeit', 'wartet auf Antwort', 'im Auswahlverfahren', 'abgelehnt', 'erledigt'])
  expect(select).toHaveDisplayValue('im Auswahlverfahren')
})

test('a failed status change shows an error, keeps the old status and retries', async () => {
  let fail = true
  stubApi({ 'GET /postings/p1': { body: page() },
    'PATCH /postings/p1': () => (fail ? { status: 500, body: { error: 'x', detail: '' } } : { body: {} }) })
  render(<PostingPage postingId="p1" />)
  await userEvent.selectOptions(await screen.findByRole('combobox', { name: /Bewerbungsstatus/ }), 'done')
  expect(await screen.findByText('Der Bewerbungsstatus wurde nicht gespeichert.')).toBeVisible()
  expect(screen.getByRole('combobox', { name: /Bewerbungsstatus/ })).toHaveValue('open')
  fail = false
  await userEvent.click(screen.getByRole('button', { name: 'Erneut versuchen' }))
  expect(await screen.findByDisplayValue('erledigt')).toBeVisible()
  expect(screen.queryByText('Der Bewerbungsstatus wurde nicht gespeichert.')).toBeNull()
})

/** Stubs the page and a PATCH that stores the sent fields; `fail` makes the PATCH answer 500. */
function stubCorrection(fail = false) {
  return stubApi({ 'GET /postings/p1': { body: page() },
    'PATCH /postings/p1': ({ body }) => (fail ? { status: 500, body: { error: 'x', detail: '' } }
      : { body: { posting_id: 'p1', posting: { ...posting, ...(body as object) } } }) })
}

test('"Bearbeiten" opens the fields; a corrected company is sent alone and shown', async () => {
  const calls = stubCorrection()
  render(<PostingPage postingId="p1" />)
  const toggle = await screen.findByRole('button', { name: 'Bearbeiten' })
  expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(toggle)
  expect(toggle).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByLabelText('Titel')).toHaveValue('Data Analyst (m/w/d)')
  expect(screen.getByLabelText('Ort')).toHaveValue('Kiel')
  await userEvent.clear(screen.getByLabelText('Firma'))
  await userEvent.type(screen.getByLabelText('Firma'), 'Sonnenwerk')
  await userEvent.click(screen.getByRole('button', { name: 'Korrekturen speichern' }))
  expect(await screen.findByText('Sonnenwerk, Kiel')).toBeVisible()
  expect(calls.filter((call) => call.method === 'PATCH').map((call) => call.body)).toEqual([{ company: 'Sonnenwerk' }])
  expect(screen.queryByLabelText('Firma')).toBeNull()
  expect(toggle).toHaveAttribute('aria-expanded', 'false')
  expect(toggle).toHaveFocus()
})

test('a corrected title reaches the heading, the tab title and the status control', async () => {
  stubCorrection()
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Bearbeiten' }))
  await userEvent.clear(screen.getByLabelText('Titel'))
  await userEvent.type(screen.getByLabelText('Titel'), 'Data Engineer')
  await userEvent.click(screen.getByRole('button', { name: 'Korrekturen speichern' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Data Engineer' })).toBeVisible()
  await waitFor(() => expect(document.title).toBe('Data Engineer – JobAdvAIsor'))
  expect(screen.getByRole('combobox', { name: 'Bewerbungsstatus: Data Engineer' })).toBeVisible()
})

test('an emptied field is not sent and says so', async () => {
  const calls = stubCorrection()
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Bearbeiten' }))
  await userEvent.clear(screen.getByLabelText('Ort'))
  await userEvent.click(screen.getByRole('button', { name: 'Korrekturen speichern' }))
  expect(await screen.findByText('Titel, Firma und Ort dürfen nicht leer sein.')).toBeVisible()
  expect(calls.filter((call) => call.method === 'PATCH')).toEqual([])
})

test('a failed correction shows the error and keeps the form with the typed value', async () => {
  stubCorrection(true)
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Bearbeiten' }))
  await userEvent.clear(screen.getByLabelText('Firma'))
  await userEvent.type(screen.getByLabelText('Firma'), 'Sonnenwerk')
  await userEvent.click(screen.getByRole('button', { name: 'Korrekturen speichern' }))
  expect(await screen.findByText('Speichern hat nicht geklappt. Versuch es noch einmal.')).toBeVisible()
  expect(screen.getByLabelText('Firma')).toHaveValue('Sonnenwerk')
  expect(screen.getByText('Grünwerk Solar, Kiel')).toBeVisible()
})

test('"Abbrechen" closes the form without a request and returns focus', async () => {
  const calls = stubCorrection()
  render(<PostingPage postingId="p1" />)
  const toggle = await screen.findByRole('button', { name: 'Bearbeiten' })
  await userEvent.click(toggle)
  await userEvent.type(screen.getByLabelText('Firma'), 'X')
  await userEvent.click(screen.getByRole('button', { name: 'Abbrechen' }))
  expect(screen.queryByLabelText('Firma')).toBeNull()
  expect(toggle).toHaveFocus()
  expect(calls.filter((call) => call.method === 'PATCH')).toEqual([])
  await userEvent.click(toggle)
  expect(screen.getByLabelText('Firma')).toHaveValue('Grünwerk Solar')
})

const unrated = () => page({ row: row('p1', 'Data Analyst (m/w/d)') })
const rateRoute = (call: { body: unknown }) => ratingAnswer(unrated().row, call.body as RatingBody)

test('a chip on an unrated posting sends no verdict and shows the one the server derives', async () => {
  const calls = stubApi({ 'GET /postings/p1': { body: unrated() }, 'PUT /postings/p1/rating': rateRoute })
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'too junior' }))
  expect(calls.find((call) => call.method === 'PUT')?.body).toEqual({ chips: ['too-junior'], note: null })
  expect(await screen.findByText('Bewertet: Nein')).toBeVisible()
  expect(screen.queryByText('Noch keine Bewertung')).toBeNull()
  expect(screen.getByRole('button', { name: 'great stack' })).toBeEnabled()
})

test('a verdict button and the note are stored at once', async () => {
  const calls = stubApi({ 'GET /postings/p1': { body: unrated() }, 'PUT /postings/p1/rating': rateRoute })
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Ja, auf jeden Fall: Data Analyst (m/w/d)' }))
  await userEvent.type(await screen.findByLabelText('Notiz'), 'Remote möglich')
  await userEvent.tab()
  await vi.waitFor(() => expect(calls.filter((call) => call.method === 'PUT')).toHaveLength(2))
  expect(calls.filter((call) => call.method === 'PUT').map((call) => call.body)).toEqual([
    { verdict: 'positive', strength: 'strong', chips: [], note: null },
    { verdict: 'positive', strength: 'strong', chips: [], note: 'Remote möglich' }])
})

test('a failed rating keeps the input and retries', async () => {
  let fail = true
  const calls = stubApi({ 'GET /postings/p1': { body: unrated() },
    'PUT /postings/p1/rating': (call) => (fail ? { status: 500, body: { error: 'x', detail: '' } } : rateRoute(call)) })
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'great stack' }))
  expect(await screen.findByText(/Die Bewertung wurde nicht gespeichert/)).toBeVisible()
  expect(screen.getByRole('button', { name: 'great stack' })).toHaveAttribute('aria-pressed', 'true')
  fail = false
  await userEvent.click(screen.getByRole('button', { name: 'Erneut versuchen' }))
  expect(await screen.findByText('Bewertet: Ja')).toBeVisible()
  expect(calls.filter((call) => call.method === 'PUT').map((call) => call.body)).toEqual(
    [{ chips: ['great-stack'], note: null }, { chips: ['great-stack'], note: null }])
})

const LEVELS = [
  ['Ja, auf jeden Fall', 'positive', 'strong'], ['Ja, vielleicht', 'positive', 'weak'],
  ['Nein, eher nicht', 'negative', 'weak'], ['Nein, auf keinen Fall', 'negative', 'strong'],
] as const

test.each(LEVELS)('the button "%s" stores its level and shows it as chosen alone', async (name, verdict, strength) => {
  const calls = stubApi({ 'GET /postings/p1': { body: unrated() }, 'PUT /postings/p1/rating': rateRoute })
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: `${name}: Data Analyst (m/w/d)` }))
  await vi.waitFor(() => expect(screen.getByRole('button', { name: `${name}: Data Analyst (m/w/d)` })).toHaveAttribute('aria-pressed', 'true'))
  expect(calls.find((call) => call.method === 'PUT')?.body).toEqual({ verdict, strength, chips: [], note: null })
  expect(screen.getAllByRole('button', { pressed: true }).filter((button) => LEVELS.some(([level]) => button.getAttribute('aria-label')?.startsWith(level)))).toHaveLength(1)
})

test.each(LEVELS)('a stored level "%s" is shown as chosen after the page loads', async (name, verdict, strength) => {
  stubApi({ 'GET /postings/p1': { body: page({ row: row('p1', 'Data Analyst (m/w/d)', { label: label(verdict, [], strength) }) }) } })
  render(<PostingPage postingId="p1" />)
  expect(await screen.findByRole('button', { name: `${name}: Data Analyst (m/w/d)` })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.queryByText(/^Bewertet:/)).toBeNull()
})

test('text pasted while no text field has focus lands in the note', async () => {
  stubApi({ 'GET /postings/p1': { body: unrated() }, 'PUT /postings/p1/rating': rateRoute })
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Ja, vielleicht: Data Analyst (m/w/d)' }))
  await vi.waitFor(() => expect(document.getElementById('reasons-p1')).toHaveFocus())
  fireEvent.paste(document.activeElement!, { clipboardData: { getData: () => 'Eingefügt' } })
  const note = await screen.findByLabelText('Notiz')
  await vi.waitFor(() => expect(note).toHaveFocus())
  expect(note).toHaveValue('Eingefügt')
})

test('a chip after a level resends its strength', async () => {
  const calls = stubApi({ 'GET /postings/p1': { body: unrated() }, 'PUT /postings/p1/rating': rateRoute })
  render(<PostingPage postingId="p1" />)
  await userEvent.click(await screen.findByRole('button', { name: 'Ja, vielleicht: Data Analyst (m/w/d)' }))
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Ja, vielleicht: Data Analyst (m/w/d)' })).toHaveAttribute('aria-pressed', 'true'))
  await userEvent.click(screen.getByRole('button', { name: 'too junior' }))
  await vi.waitFor(() => expect(calls.filter((call) => call.method === 'PUT')).toHaveLength(2))
  expect(calls.filter((call) => call.method === 'PUT')[1].body).toEqual({ verdict: 'positive', strength: 'weak', chips: ['too-junior'], note: null })
})

test('shows a loading state', () => {
  stubApi({ 'GET /postings/p1': pending() })
  render(<PostingPage postingId="p1" />)
  expect(screen.getByText('Anzeige wird geladen')).toBeVisible()
})

test('an unknown posting says so and links back', async () => {
  stubApi({ 'GET /postings/nope': { status: 404, body: { error: 'not found', detail: 'no posting nope' } } })
  render(<PostingPage postingId="nope" />)
  expect(await screen.findByText('Diese Anzeige gibt es nicht (mehr).')).toBeVisible()
  expect(screen.getByRole('link', { name: 'Zurück zur Liste' })).toHaveAttribute('href', '#/pool')
})

test('another error offers a retry that loads the page', async () => {
  let fail = true
  stubApi({ 'GET /postings/p1': () => (fail ? { status: 500, body: { error: 'x', detail: '' } } : { body: page() }) })
  render(<PostingPage postingId="p1" />)
  expect(await screen.findByText('Die Anzeige konnte nicht geladen werden')).toBeVisible()
  fail = false
  await userEvent.click(screen.getByRole('button', { name: 'Erneut versuchen' }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Data Analyst (m/w/d)' })).toBeVisible()
})

test('switching the ID loads the other posting', async () => {
  stubApi({ 'GET /postings/p1': { body: page() },
    'GET /postings/ex1': { body: page({ row: row('ex1', 'Analyst Energie'), posting: { ...posting, title: 'Analyst Energie' }, score: null, examples: [] }) } })
  const { rerender } = render(<PostingPage postingId="p1" />)
  await screen.findByRole('heading', { level: 1, name: 'Data Analyst (m/w/d)' })
  rerender(<PostingPage postingId="ex1" />)
  expect(await screen.findByRole('heading', { level: 1, name: 'Analyst Energie' })).toBeVisible()
  await waitFor(() => expect(document.title).toBe('Analyst Energie – JobAdvAIsor'))
})

test('has no axe violations', async () => {
  stubApi({ 'GET /postings/p1': { body: page() } })
  const { container } = render(<PostingPage postingId="p1" />)
  await screen.findByRole('heading', { level: 1 })
  expect(await axe(container)).toHaveNoViolations()
})

// --- availability (3.5) -----------------------------------------------------------------------

const availability = (state: 'available' | 'closed' | 'unknown', set_by: 'check' | 'user', set_at = '2026-11-20T13:05:00+00:00') =>
  ({ state, set_at, set_by })
const withAvailability = (value: ReturnType<typeof availability> | null, extra: Partial<PostingPageData['row']> = {}) =>
  page({ row: row('p1', 'Data Analyst (m/w/d)', { availability: value, ...extra }) })
const availabilitySelect = () => screen.getByRole('combobox', { name: 'Verfügbarkeit' })

test('one row under the title holds "Bearbeiten", "Bewerbungsstatus" and "Verfügbarkeit", and the old status row is gone', async () => {
  stubApi({ 'GET /postings/p1': { body: page() } })
  render(<PostingPage postingId="p1" />)
  const edit = await screen.findByRole('button', { name: 'Bearbeiten' })
  const status = screen.getByRole('combobox', { name: /Bewerbungsstatus/ })
  const available = availabilitySelect()
  const head = edit.parentElement!
  expect(head).toContainElement(status)
  expect(head).toContainElement(available)
  expect(head.compareDocumentPosition(screen.getByRole('heading', { level: 1 })) & Node.DOCUMENT_POSITION_PRECEDING).toBeTruthy()
  const order = [edit, status, available]
  expect(order.every((element, index) => index === 0 || (order[index - 1].compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true)
  expect(screen.getAllByRole('combobox', { name: /Bewerbungsstatus/ })).toHaveLength(1)
  expect(screen.getByText('Bewerbungsstatus')).toBeVisible()
})

test('a posting never checked shows "nicht geprüft", only shown, and says it was never checked', async () => {
  stubApi({ 'GET /postings/p1': { body: withAvailability(null) } })
  render(<PostingPage postingId="p1" />)
  const select = await screen.findByRole('combobox', { name: 'Verfügbarkeit' })
  expect(select).toHaveDisplayValue('nicht geprüft')
  expect(within(select).getByRole('option', { name: 'nicht geprüft' })).toBeDisabled()
  expect(within(select).getByRole('option', { name: 'verfügbar' })).toBeEnabled()
  expect(within(select).getByRole('option', { name: 'geschlossen' })).toBeEnabled()
  expect(screen.getByText('noch nie geprüft')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Wieder automatisch prüfen' })).toBeNull()
})

test.each([[null, 'kein prüfbarer Link, wird nicht geprüft'],
           [availability('closed', 'user', '2026-11-20T12:40:00+00:00'), 'von dir gesetzt am 20.11.2026, 13:40']])(
  'a posting no check can read (text, PDF, only login-walled links) never promises a check: %o', async (value, note) => {
    stubApi({ 'GET /postings/p1': { body: { ...withAvailability(value), checkable: false } } })
    render(<PostingPage postingId="p1" />)
    await screen.findByRole('combobox', { name: 'Verfügbarkeit' })
    expect(screen.getByText(note)).toBeVisible()
    expect(screen.queryByText(/Prüfung/)).toBeNull()
  })

test.each(['applied', 'interview', 'rejected', 'done'] as const)(
  'a hand setting on a posting with status %s promises no check, which covers open and in-progress postings only', async (status) => {
    stubApi({ 'GET /postings/p1': { body: withAvailability(availability('closed', 'user', '2026-11-20T12:40:00+00:00'), { status }) } })
    render(<PostingPage postingId="p1" />)
    expect(await screen.findByText('von dir gesetzt am 20.11.2026, 13:40')).toBeVisible()
    expect(screen.queryByText(/nächste Prüfung/)).toBeNull()
  })

test('a hand setting on a posting in progress says the next check replaces it', async () => {
  stubApi({ 'GET /postings/p1': { body: withAvailability(availability('closed', 'user', '2026-11-20T12:40:00+00:00'), { status: 'in_progress' }) } })
  render(<PostingPage postingId="p1" />)
  expect(await screen.findByText('von dir gesetzt am 20.11.2026, 13:40, die nächste Prüfung prüft neu')).toBeVisible()
})

test('a closed posting set by a check says when the check found it', async () => {
  stubApi({ 'GET /postings/p1': { body: withAvailability(availability('closed', 'check')) } })
  render(<PostingPage postingId="p1" />)
  expect(await screen.findByRole('combobox', { name: 'Verfügbarkeit' })).toHaveDisplayValue('geschlossen')
  expect(screen.getByText('laut Prüfung vom 20.11.2026, 14:05')).toBeVisible()
})

test('an unknown result of a check is shown, not choosable', async () => {
  stubApi({ 'GET /postings/p1': { body: withAvailability(availability('unknown', 'check')) } })
  render(<PostingPage postingId="p1" />)
  const select = await screen.findByRole('combobox', { name: 'Verfügbarkeit' })
  expect(select).toHaveDisplayValue('unbekannt')
  expect(within(select).getByRole('option', { name: 'unbekannt' })).toBeDisabled()
  expect(screen.getByText('laut Prüfung vom 20.11.2026, 14:05')).toBeVisible()
})

test('a hand setting says so and that the next check checks again, with no button to hand it back', async () => {
  stubApi({ 'GET /postings/p1': { body: withAvailability(availability('available', 'user', '2026-11-20T12:40:00+00:00')) } })
  render(<PostingPage postingId="p1" />)
  expect(await screen.findByRole('combobox', { name: 'Verfügbarkeit' })).toHaveDisplayValue('verfügbar')
  expect(screen.getByText('von dir gesetzt am 20.11.2026, 13:40, die nächste Prüfung prüft neu')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Wieder automatisch prüfen' })).toBeNull()
  expect(screen.queryByText(/Wieder automatisch prüfen/)).toBeNull()
})

test('closing by hand sends the PATCH and shows the posting closed, set by hand', async () => {
  const calls = stubApi({ 'GET /postings/p1': { body: withAvailability(null) },
    'PATCH /postings/p1': { body: { posting_id: 'p1', posting: { ...posting, availability: availability('closed', 'user', '2026-11-20T13:40:00+00:00') } } } })
  render(<PostingPage postingId="p1" />)
  await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'Verfügbarkeit' }), 'geschlossen')
  expect(calls.find((call) => call.method === 'PATCH')?.body).toEqual({ availability: 'closed' })
  expect(await screen.findByText('von dir gesetzt am 20.11.2026, 14:40, die nächste Prüfung prüft neu')).toBeVisible()
  expect(availabilitySelect()).toHaveDisplayValue('geschlossen')
})

test('reopening by hand sends available', async () => {
  const calls = stubApi({ 'GET /postings/p1': { body: withAvailability(availability('closed', 'check')) },
    'PATCH /postings/p1': { body: { posting_id: 'p1', posting: { ...posting, availability: availability('available', 'user') } } } })
  render(<PostingPage postingId="p1" />)
  await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'Verfügbarkeit' }), 'verfügbar')
  expect(calls.find((call) => call.method === 'PATCH')?.body).toEqual({ availability: 'available' })
  expect(await screen.findByText(/^von dir gesetzt am.*, die nächste Prüfung prüft neu$/)).toBeVisible()
  expect(availabilitySelect()).toHaveDisplayValue('verfügbar')
})

test('a failed availability change shows an error, keeps the old value and retries', async () => {
  let fail = true
  stubApi({ 'GET /postings/p1': { body: withAvailability(availability('available', 'check')) },
    'PATCH /postings/p1': () => (fail ? { status: 500, body: { error: 'x', detail: '' } }
      : { body: { posting_id: 'p1', posting: { ...posting, availability: availability('closed', 'user') } } }) })
  render(<PostingPage postingId="p1" />)
  await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'Verfügbarkeit' }), 'geschlossen')
  expect(await screen.findByText('Die Verfügbarkeit wurde nicht gespeichert.')).toBeVisible()
  expect(availabilitySelect()).toHaveDisplayValue('verfügbar')
  fail = false
  await userEvent.click(screen.getByRole('button', { name: 'Erneut versuchen' }))
  await waitFor(() => expect(availabilitySelect()).toHaveDisplayValue('geschlossen'))
  expect(screen.queryByText('Die Verfügbarkeit wurde nicht gespeichert.')).toBeNull()
})

test('the score button stays enabled for a closed posting, and a score keeps it closed', async () => {
  const closed = withAvailability(availability('closed', 'check'))
  const calls = stubApi({ 'GET /postings/p1': { body: closed },
    'POST /postings/p1/score': { body: { ...closed, counter: POOL.counter, next_pass: POOL.next_pass } } })
  render(<PostingPage postingId="p1" />)
  const button = await screen.findByRole('button', { name: 'Neu berechnen' })
  expect(button).toBeEnabled()
  expect(button).not.toHaveAttribute('aria-disabled')
  await userEvent.click(button)
  await waitFor(() => expect(calls.some((call) => call.path === '/postings/p1/score')).toBe(true))
  expect(await screen.findByRole('combobox', { name: 'Verfügbarkeit' })).toHaveDisplayValue('geschlossen')
})

test('the page with a hand-set availability has no axe violations', async () => {
  stubApi({ 'GET /postings/p1': { body: withAvailability(availability('closed', 'user')) } })
  const { container } = render(<PostingPage postingId="p1" />)
  await screen.findByRole('heading', { level: 1 })
  expect(await axe(container)).toHaveNoViolations()
})

// --- deleting the posting ----------------------------------------------------------------------

const REASON_SCORING = 'Gerade läuft ein Score-Durchlauf. Löschen geht wieder, wenn er fertig ist.'
const REASON_CHECK = 'Gerade läuft eine Verfügbarkeitsprüfung. Löschen geht wieder, wenn sie fertig ist.'
const trash = () => screen.getByRole('button', { name: 'Anzeige löschen' })

test('the trash button follows "Verfügbarkeit" in the head row', async () => {
  stubApi({ 'GET /postings/p1': { body: page() } })
  render(<PostingPage postingId="p1" />)
  const edit = await screen.findByRole('button', { name: 'Bearbeiten' })
  expect(edit.parentElement).toContainElement(trash())
  expect(availabilitySelect().compareDocumentPosition(trash()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(trash()).toBeEnabled()
})

test('"Bearbeiten", both selects and the trash button have the same height class', async () => {
  stubApi({ 'GET /postings/p1': { body: page() } })
  render(<PostingPage postingId="p1" />)
  const edit = await screen.findByRole('button', { name: 'Bearbeiten' })
  expect(edit).toHaveClass('h-11')
  expect(edit).not.toHaveClass('h-8')
  expect(screen.getByRole('combobox', { name: /Bewerbungsstatus/ })).toHaveClass('min-h-11')
  expect(availabilitySelect()).toHaveClass('min-h-11')
  expect(trash()).toHaveClass('size-11')
})

test('a confirmed delete sends one DELETE and returns to the pool', async () => {
  window.location.hash = '#/anzeigen/p1'
  const calls = stubApi({ 'GET /postings/p1': { body: page() }, 'DELETE /postings/p1': { status: 204 } })
  render(<PostingPage postingId="p1" />)
  await screen.findByRole('heading', { level: 1 })
  await userEvent.click(trash())
  const dialog = await screen.findByRole('alertdialog', { name: 'Anzeige löschen?' })
  expect(dialog).toHaveTextContent('Data Analyst (m/w/d) (Grünwerk Solar) wird endgültig gelöscht')
  expect(dialog).toHaveTextContent('Du hast sie mit „Ja“ bewertet.')
  await userEvent.click(within(dialog).getByRole('button', { name: 'Endgültig löschen' }))
  await waitFor(() => expect(window.location.hash).toBe('#/pool'))
  expect(calls.filter((call) => call.method === 'DELETE').map((call) => call.path)).toEqual(['/postings/p1'])
})

test('a refused delete keeps the page and the hash and says why', async () => {
  window.location.hash = '#/anzeigen/p1'
  stubApi({ 'GET /postings/p1': { body: page() },
            'DELETE /postings/p1': { status: 409, body: { error: 'scoring in progress', detail: 'ps1' } } })
  render(<PostingPage postingId="p1" />)
  await screen.findByRole('heading', { level: 1 })
  await userEvent.click(trash())
  await userEvent.click(await screen.findByRole('button', { name: 'Endgültig löschen' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(REASON_SCORING)
  expect(window.location.hash).toBe('#/anzeigen/p1')
})

test.each([['check', REASON_CHECK], ['scoring', REASON_SCORING]] as const)(
  'delete_blocked "%s" disables the trash button and the info icon gives the reason', async (blocked, reason) => {
    stubApi({ 'GET /postings/p1': { body: page({ delete_blocked: blocked }) } })
    render(<PostingPage postingId="p1" />)
    await screen.findByRole('heading', { level: 1 })
    expect(trash()).toBeDisabled()
    expect(trash()).toHaveAccessibleDescription(reason)
    expect(screen.getByRole('button', { name: 'Warum ist Löschen nicht möglich?' })).toHaveAccessibleDescription(reason)
  })

test('a score answer brings the page\'s delete_blocked along', async () => {
  const scored = page({ delete_blocked: null })
  stubApi({ 'GET /postings/p1': { body: page({ delete_blocked: 'scoring' }) },
            'POST /postings/p1/score': { body: { ...scored, counter: POOL.counter, next_pass: POOL.next_pass } } })
  render(<PostingPage postingId="p1" />)
  await screen.findByRole('heading', { level: 1 })
  expect(trash()).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Neu berechnen' }))
  await waitFor(() => expect(trash()).toBeEnabled())
})

test('a blocked trash button re-reads the page and enables itself once the run is over, then stops polling', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  let blocked: PostingPageData['delete_blocked'] = 'check'
  const calls = stubApi({ 'GET /postings/p1': () => ({ body: page({ delete_blocked: blocked }) }) })
  render(<PostingPage postingId="p1" />)
  await screen.findByRole('heading', { level: 1 })
  expect(trash()).toBeDisabled()
  expect(trash()).toHaveAccessibleDescription(REASON_CHECK)
  blocked = null
  await act(() => vi.advanceTimersByTimeAsync(POLL_MS))
  expect(trash()).toBeEnabled()
  const reads = calls.filter((call) => call.path === '/postings/p1').length
  await act(() => vi.advanceTimersByTimeAsync(POLL_MS * 5))
  expect(calls.filter((call) => call.path === '/postings/p1')).toHaveLength(reads)
})

test('the page with the trash button, disabled and with its dialog open, has no axe violations', async () => {
  stubApi({ 'GET /postings/p1': { body: page({ delete_blocked: 'check' }) } })
  const view = render(<PostingPage postingId="p1" />)
  await screen.findByRole('heading', { level: 1 })
  expect(await axe(view.container)).toHaveNoViolations()
  view.unmount()
  stubApi({ 'GET /postings/p1': { body: page() } })
  const open = render(<PostingPage postingId="p1" />)
  await screen.findByRole('heading', { level: 1 })
  expect(await axe(open.container)).toHaveNoViolations()
  await userEvent.click(trash())
  expect(await axe(await screen.findByRole('alertdialog'))).toHaveNoViolations()
})
