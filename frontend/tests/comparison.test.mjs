import assert from 'node:assert/strict'
import test from 'node:test'
import { annualRateText, compareOffer, priorityNotes } from '../src/data/comparison.ts'

const evidence = (text, start = 0) => ({ text, start, end: start + Array.from(text).length })
const cell = (...observations) => ({ observations })
const stated = (value) => ({ value, state: 'stated', evidence: evidence(value) })
const paid = (amount, currency = 'USD', basis = 'Salary', period = 'year') => ({
  ...stated(`${currency} stated salary`),
  pay: { amount, annual_equivalent: amount, currency, basis, period },
})

test('rates compare by currency and basis and keep equivalent months and years tied', () => {
  assert.equal(priorityNotes('compensation', [cell(paid('120000', 'USD', 'Salary', 'month')), cell(paid('120000'))]), null)
  assert.deepEqual(priorityNotes('compensation', [cell(paid('120000')), cell(paid('60000'))]), { message: 'Annualized rates differ' })
  assert.deepEqual(priorityNotes('compensation', [cell(paid('120000')), cell(paid('120000', 'EUR'))]), { message: 'Different currencies' })
  assert.deepEqual(priorityNotes('compensation', [cell(paid('120000')), cell(paid('120000', 'USD', 'CTC'))]), { message: 'Different pay bases' })
  assert.equal(priorityNotes('compensation', [cell(paid(null)), cell(paid('120000'))]), null)
  assert.equal(annualRateText(paid('120000', 'USD', 'Salary', 'month').pay), 'USD 120,000 annualized rate')
})

test('notice comparison uses like units and distinguishes absence from unknown', () => {
  assert.deepEqual(priorityNotes('notice_period', [cell(stated('30 calendar days')), cell(stated('14 calendar days'))]), {
    message: 'Stated notice periods differ', shorter: [1],
  })
  assert.deepEqual(priorityNotes('notice_period', [cell(stated('30 calendar days')), cell(stated('14 working days'))]), {
    message: 'Different notice units',
  })
  assert.equal(priorityNotes('notice_period', [cell({ value: 'TBD', state: 'unknown' }), cell(stated('30 days'))]), null)
  assert.deepEqual(priorityNotes('notice_period', [cell({ value: 'No notice required', state: 'absent' }), cell(stated('30 days'))]), {
    message: 'Stated notice periods differ', shorter: [0],
  })
})

test('incompatible rates within an offer remain visible without choosing one', () => {
  const first = paid('96000', 'USD', 'Salary', 'month')
  const second = { ...paid('105000'), evidence: evidence('Annual salary: USD 105,000', 25) }
  const offer = {
    sourceText: '', sourceName: '', pageSpans: [], pages: [],
    result: { details: {}, concerns: [], comparison_terms: {
      compensation: [first, second], probation_period: [{ state: 'absent', value: 'No probation', evidence: evidence('No probation') }],
    } },
  }
  const compared = compareOffer(offer)
  assert.equal(compared.compensation.conflict, true)
  assert.equal(compared.compensation.observations.length, 2)
  assert.equal(compared.compensation.observations[1].evidence.start, 25)
  assert.ok(compared.missing.observations.some(({ value }) => value === 'Benefits'))
  assert.ok(!compared.missing.observations.some(({ value }) => value === 'Probation'))
  assert.deepEqual(priorityNotes('compensation', [compared.compensation, cell(paid('100000'))]), { message: 'Conflicting terms need review' })
  offer.result.comparison_terms.compensation[1].pay.annual_equivalent = '96000'
  assert.equal(compareOffer(offer).compensation.conflict, false)
});
