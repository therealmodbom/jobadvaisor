import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { axe } from '@/test-axe'
import { Similarity } from './similarity'

test('the meter says its label and value, marks both ends and explains the scale', async () => {
  const { container } = render(<Similarity percent={87} />)
  const meter = screen.getByRole('meter', { name: 'Textähnlichkeit' })
  expect(meter).toHaveAttribute('aria-valuemin', '80')
  expect(meter).toHaveAttribute('aria-valuemax', '100')
  expect(meter).toHaveAttribute('aria-valuenow', '87')
  expect(meter).toHaveAttribute('aria-valuetext', '87 %')
  expect(screen.getByText('80 %').closest('[aria-hidden="true"]')).not.toBeNull()
  expect(screen.getByText('100 %').closest('[aria-hidden="true"]')).not.toBeNull()
  expect(screen.getByText('87 %')).toBeVisible()
  expect(screen.getByText('Ab 80 % gilt ein Text als ähnlich, 100 % ist derselbe Text.')).toBeVisible()
  expect(await axe(container)).toHaveNoViolations()
})

test.each([[87, '35%'], [80, '0%'], [100, '100%'], [75, '0%']])('the marker of %i sits at %s of the bar', (percent, left) => {
  render(<Similarity percent={percent} />)
  const marker = screen.getByRole('meter').firstElementChild as HTMLElement
  expect(marker.style.left).toBe(left)
})
