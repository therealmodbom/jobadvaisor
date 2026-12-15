import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { AlertRunState } from '@/api'
import { stubApi } from '@/test-api'
import { runStore, useAlertRun } from '@/lib/alert-run'
import { POLL_MS } from '@/lib/run'
import { countOf, daysInList, isLongFailing, LIST_POLL_MS, notifyUnsettledLinks, useUnsettledLinks, type UnsettledLink } from '@/lib/unsettled-links'

const link = (n: number, over: Partial<UnsettledLink> = {}): UnsettledLink => ({
  url: `https://jobs.example.com/${n}`, title: `Stelle ${n}`, source: 'mailbox', state: 'unread', tries: 1,
  added_at: '2026-11-27T08:00:00Z', last_tried_at: '2026-11-27T08:05:00Z', attempts: [], reason: null,
  settled: null, in_run: false, ...over,
})

const settledAt = (outcome: 'closed' | 'unreachable' = 'closed') => ({ outcome, at: '2026-11-29T10:00:00Z' })

const run = (done: number, status: AlertRunState['status'] = 'running'): AlertRunState => ({
  run_id: 'r1', status, error: null, cancel_requested: false, total: 3, done,
  entries: [1, 2, 3].map((n) => ({ url: `https://jobs.example.com/${n}`, title: `Stelle ${n}`,
                                    state: n <= done ? 'stored' as const : 'waiting' as const })),
})

const heard = vi.fn()
const store = runStore('jobadvaisor.test-run', 'jobadvaisor.test-run-base')

beforeEach(() => {
  sessionStorage.clear()
  heard.mockClear()
  window.addEventListener('unsettled-links-changed', heard)
})

afterEach(() => {
  window.removeEventListener('unsettled-links-changed', heard)
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

const reads = (calls: { method: string; path: string }[]) =>
  calls.filter((call) => call.method === 'GET' && call.path === '/unsettled-links').length

// ---- useUnsettledLinks ----

test('the list is read on mount, with the computing run, and the badge counts the rows not in a run', async () => {
  stubApi({ 'GET /unsettled-links': { body: { links: [link(1), link(2, { state: 'waiting', in_run: true })], run_id: 'r1' } } })
  const { result } = renderHook(() => useUnsettledLinks())
  expect(result.current).toEqual({ kind: 'loading' })
  await waitFor(() => expect(result.current.kind).toBe('ready'))
  expect(result.current).toMatchObject({ runId: 'r1' })
  expect(countOf(result.current)).toBe(1)
})

test('the badge leaves out the links settled by hand: five rows, two of them settled, count three', async () => {
  stubApi({ 'GET /unsettled-links': { body: {
    links: [link(1), link(2, { settled: settledAt() }), link(3), link(4, { settled: settledAt('unreachable') }), link(5)],
    run_id: null } } })
  const { result } = renderHook(() => useUnsettledLinks())
  await waitFor(() => expect(result.current.kind).toBe('ready'))
  expect(countOf(result.current)).toBe(3)
})

test('the badge counts each locked entry too: one open link and two without a link, count three', async () => {
  const locked = (n: number) => ({ title: `Ohne ${n}`, reason: 'timeout', added_at: '2026-12-01T00:00:00Z' })
  stubApi({ 'GET /unsettled-links': { body: { links: [link(1)], run_id: null, locked: [locked(1), locked(2)] } } })
  const { result } = renderHook(() => useUnsettledLinks())
  await waitFor(() => expect(result.current.kind).toBe('ready'))
  expect(result.current).toMatchObject({ locked: [locked(1), locked(2)] })
  expect(countOf(result.current)).toBe(3)
})

test('an unreadable file gives the unreadable state with the problem, and no count', async () => {
  stubApi({ 'GET /unsettled-links': { status: 503, body: { error: 'unsettled links unreadable', detail: 'unsettled-links.json: bad' } } })
  const { result } = renderHook(() => useUnsettledLinks())
  await waitFor(() => expect(result.current).toEqual({ kind: 'unreadable', detail: 'unsettled-links.json: bad' }))
  expect(countOf(result.current)).toBe(0)
})

test('any other failure is its own state, and a list already read stays when a re-read fails', async () => {
  let fail = true
  stubApi({ 'GET /unsettled-links': () => fail ? { status: 500, body: { error: 'boom' } } : { body: { links: [link(1)], run_id: null } } })
  const { result } = renderHook(() => useUnsettledLinks())
  await waitFor(() => expect(result.current).toEqual({ kind: 'failed' }))
  fail = false
  act(() => notifyUnsettledLinks())
  await waitFor(() => expect(result.current.kind).toBe('ready'))
  fail = true
  act(() => notifyUnsettledLinks())
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)) })
  expect(result.current.kind).toBe('ready')
})

test('the list is read again on the window event', async () => {
  const calls = stubApi({})
  renderHook(() => useUnsettledLinks())
  await waitFor(() => expect(reads(calls)).toBe(1))
  act(() => notifyUnsettledLinks())
  await waitFor(() => expect(reads(calls)).toBe(2))
})

test('while a run computes the list is read again every few seconds, so a run of another device ending frees the buttons; without a run it is not', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  let runId: string | null = 'other'
  const calls = stubApi({ 'GET /unsettled-links': () => ({
    body: { links: [link(1, runId ? { state: 'waiting', in_run: true } : {})], run_id: runId } }) })
  const { result } = renderHook(() => useUnsettledLinks())
  await act(async () => { await vi.advanceTimersByTimeAsync(0) })
  expect(result.current).toMatchObject({ runId: 'other' })
  expect(countOf(result.current)).toBe(0)
  await act(async () => { await vi.advanceTimersByTimeAsync(LIST_POLL_MS) })
  expect(reads(calls)).toBe(2)
  runId = null
  await act(async () => { await vi.advanceTimersByTimeAsync(LIST_POLL_MS) })
  expect(result.current).toMatchObject({ runId: null })
  expect(countOf(result.current)).toBe(1)
  await act(async () => { await vi.advanceTimersByTimeAsync(LIST_POLL_MS * 3) })
  expect(reads(calls)).toBe(3)
  expect(heard).not.toHaveBeenCalled()
})

test('a poll answer slower than the poll interval is not discarded: no new poll starts while one is open', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  let answer: ((reply: { body: unknown }) => void) | null = null
  const calls = stubApi({ 'GET /unsettled-links': () => reads(calls) === 1
    ? { body: { links: [link(1, { state: 'waiting', in_run: true })], run_id: 'other' } }
    : new Promise((resolve) => { answer = resolve }) })
  const { result } = renderHook(() => useUnsettledLinks())
  await act(async () => { await vi.advanceTimersByTimeAsync(0) })
  expect(result.current).toMatchObject({ runId: 'other' })
  await act(async () => { await vi.advanceTimersByTimeAsync(LIST_POLL_MS * 3) }) // the poll hangs for three intervals
  expect(reads(calls)).toBe(2)
  await act(async () => { answer!({ body: { links: [link(1)], run_id: null } }) })
  expect(result.current).toMatchObject({ runId: null })
  expect(countOf(result.current)).toBe(1)
})

test('the list is read again when the tab becomes the shown source, not while it stays shown', async () => {
  const calls = stubApi({})
  const { rerender } = renderHook(({ active }) => useUnsettledLinks(active), { initialProps: { active: false } })
  await waitFor(() => expect(reads(calls)).toBe(1))
  rerender({ active: true })
  await waitFor(() => expect(reads(calls)).toBe(2))
  rerender({ active: true })
  rerender({ active: false })
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)) })
  expect(reads(calls)).toBe(2)
})

test('a tab shown from the start reads once, not twice', async () => {
  const calls = stubApi({})
  renderHook(() => useUnsettledLinks(true))
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)) })
  expect(reads(calls)).toBe(1)
})

// ---- useAlertRun notifies ----

test('a view without a run says nothing at mount', () => {
  stubApi({})
  renderHook(() => useAlertRun(store))
  expect(heard).not.toHaveBeenCalled()
})

test('a run notifies when it starts and when it attaches, and a refused start attaches to the computing run', async () => {
  stubApi({
    'POST /alert-mails/runs': { status: 202, body: { run_id: 'r1' } },
    'GET /alert-mails/runs/r1': { body: run(0) },
  })
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const { result } = renderHook(() => useAlertRun(store))
  await act(async () => { await result.current.start([{ url: 'https://jobs.example.com/1', title: 'Stelle 1', force: false }]) })
  expect(heard).toHaveBeenCalledTimes(1)
  act(() => result.current.attach('r2'))
  expect(heard).toHaveBeenCalledTimes(2)
})

test('a start refused with 409 shows the computing run and notifies', async () => {
  stubApi({
    'POST /alert-mails/runs': { status: 409, body: { error: 'alert run in progress', detail: '', run_id: 'r9' } },
    'GET /alert-mails/runs/r9': { body: { ...run(0), run_id: 'r9' } },
  })
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const { result } = renderHook(() => useAlertRun(store))
  await act(async () => { await result.current.start([{ url: 'https://jobs.example.com/1', title: 'Stelle 1', force: false }]) })
  expect(result.current.runId).toBe('r9')
  expect(heard).toHaveBeenCalledTimes(1)
})

test('a run notifies after each poll that shows more ended entries and once when it is no longer running', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const answers = [run(0), run(1), run(1), run(3, 'done')]
  let polled = 0
  stubApi({ 'GET /alert-mails/runs/r1': () => ({ body: answers[Math.min(polled++, answers.length - 1)] }) })
  const { result } = renderHook(() => useAlertRun(store))
  act(() => result.current.attach('r1', [{ url: 'https://jobs.example.com/1', title: 'Stelle 1' }]))
  await act(async () => { await vi.advanceTimersByTimeAsync(0) }) // the poll at once: done 0
  expect(heard).toHaveBeenCalledTimes(1) // the attach only
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS) }) // done 1
  expect(heard).toHaveBeenCalledTimes(2)
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS) }) // done 1 again
  expect(heard).toHaveBeenCalledTimes(2)
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS) }) // done 3, ended: one notice for both reasons
  expect(heard).toHaveBeenCalledTimes(3)
  await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS * 3) })
  expect(heard).toHaveBeenCalledTimes(3)
})

test('a run kept across a reload notifies at its first poll', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  sessionStorage.setItem('jobadvaisor.test-run', 'r1')
  stubApi({ 'GET /alert-mails/runs/r1': { body: run(2) } })
  renderHook(() => useAlertRun(store))
  await act(async () => { await vi.advanceTimersByTimeAsync(0) })
  expect(heard).toHaveBeenCalledTimes(1)
})

test('a run the server forgot notifies, as the list then reads its links as not reached', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  sessionStorage.setItem('jobadvaisor.test-run', 'r1')
  stubApi({ 'GET /alert-mails/runs/r1': { status: 404, body: { error: 'not found' } } })
  const { result } = renderHook(() => useAlertRun(store))
  await act(async () => { await vi.advanceTimersByTimeAsync(0) })
  expect(result.current.gone).toBe(true)
  expect(heard).toHaveBeenCalledTimes(1)
})

test('a stored-anyway run of a mailbox run sends the source, any other start sends none', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const calls = stubApi({
    'POST /alert-mails/runs': { status: 202, body: { run_id: 'r1' } },
    'GET /alert-mails/runs/r1': { body: run(0) },
  })
  const entries = [{ url: 'https://jobs.example.com/1', title: 'Stelle 1', force: true }]
  const mailbox = renderHook(() => useAlertRun(store, 'mailbox'))
  await act(async () => { await mailbox.result.current.start(entries, { index: 0, base: run(1).entries }) })
  expect(calls.find((call) => call.method === 'POST')!.body).toEqual({ entries, source: 'mailbox' })
  mailbox.unmount()
  sessionStorage.clear()
  calls.length = 0
  const paste = renderHook(() => useAlertRun(store))
  await act(async () => { await paste.result.current.start(entries) })
  expect(calls.find((call) => call.method === 'POST')!.body).toEqual({ entries })
})

// ---- long-failing links ----

/** A row entered at `added` with `tries` failed tries, the last at `last`. */
const failing = (added: string, last: string | null, tries: number, over: Partial<UnsettledLink> = {}) =>
  link(1, { added_at: added, last_tried_at: last, tries, ...over })

test('two tries two years apart: long-failing', () => {
  expect(isLongFailing(failing('2024-12-03T09:00:00Z', '2026-12-03T09:00:00Z', 2))).toBe(true)
})

test('daily tries: not long-failing after 2 days, 71 hours, long-failing from 72 hours', () => {
  const added = '2026-12-01T10:00:00Z'
  expect(isLongFailing(failing(added, '2026-12-03T10:00:00Z', 3))).toBe(false)
  expect(isLongFailing(failing(added, '2026-12-04T09:00:00Z', 4))).toBe(false)
  expect(daysInList(failing(added, '2026-12-04T09:00:00Z', 4))).toBe(2)
  expect(isLongFailing(failing(added, '2026-12-04T10:00:00Z', 4))).toBe(true)
})

test('one old failure is not long-failing, and neither are two tries on one day', () => {
  expect(isLongFailing(failing('2026-11-05T08:00:00Z', '2026-11-05T08:05:00Z', 1))).toBe(false)
  expect(isLongFailing(failing('2026-12-03T08:00:00Z', '2026-12-03T18:00:00Z', 2))).toBe(false)
})

test('a row without a try or with a single try is not long-failing, whatever its age', () => {
  expect(isLongFailing(failing('2026-11-05T08:00:00Z', null, 0, { state: 'not_reached' }))).toBe(false)
  expect(isLongFailing(failing('2026-11-05T08:00:00Z', '2026-12-03T08:00:00Z', 1))).toBe(false)
})

test('a row settled by hand is not long-failing', () => {
  const row = failing('2026-11-28T08:00:00Z', '2026-12-03T08:00:00Z', 2)
  expect(isLongFailing(row)).toBe(true)
  expect(isLongFailing({ ...row, settled: settledAt() })).toBe(false)
})

test('daysInList counts the whole days from entry to the last try, 0 without a try', () => {
  expect(daysInList(failing('2026-11-24T09:00:00Z', '2026-12-03T14:00:00Z', 2))).toBe(9)
  expect(daysInList(failing('2026-11-24T09:00:00Z', null, 0))).toBe(0)
})
