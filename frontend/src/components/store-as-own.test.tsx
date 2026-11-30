import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { StoreAsOwn } from './store-as-own'

const NAME = '„Data Analyst“ bei Beispiel GmbH'

test('opening the question by keyboard puts the focus on its yes button', async () => {
  render(<StoreAsOwn name={NAME} onConfirm={vi.fn()} />)
  await userEvent.tab()
  await userEvent.keyboard('{Enter}')
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Ja, als eigene Anzeige speichern' }))
})

test('cancelling by keyboard puts the focus back on the button that opened the question', async () => {
  render(<StoreAsOwn name={NAME} onConfirm={vi.fn()} />)
  await userEvent.tab()
  await userEvent.keyboard('{Enter}')
  await userEvent.tab()
  await userEvent.keyboard('{Enter}')  // „Abbrechen“
  expect(screen.queryByRole('group')).toBeNull()
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Als eigene Anzeige speichern' }))
})

test('the button takes no focus when it first appears', () => {
  render(<StoreAsOwn name={NAME} onConfirm={vi.fn()} />)
  expect(document.activeElement).toBe(document.body)
})
