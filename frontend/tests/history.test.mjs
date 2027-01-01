import assert from 'node:assert/strict'
import test from 'node:test'
import { snapshotComparison, snapshotReport } from '../src/data/historySnapshot.ts'

const phrase = 'Please pay the onboarding fee before joining.'
const passage = { text: phrase, start: 30, end: 30 + phrase.length }
const offer = {
  sourceText: `Private applicant details. ${phrase} This full document must stay in memory.`,
  sourceName: 'private-offer.pdf',
  pageSpans: [{ page_number: 1, start: 0, end: 100 }],
  pages: [{ page_number: 1, method: 'ocr', edited: false }],
  result: {
    details: { company_name: { value: 'Aperture Studio', evidence: passage }, job_title: null, employment_conditions: [passage] },
    concerns: [{ category: 'Upfront payment', explanation: 'Review this condition.', question: 'Why is a payment required?', evidence: passage }],
    financial_obligations: [],
    classification_status: 'rules_only', fallback_reason: 'model_busy',
    comparison_terms: { financial_obligations: [{ value: 'Fee before joining', state: 'stated', evidence: passage }] },
  },
}

test('saved report excludes document text and passages unless the user opts in', () => {
  const saved = snapshotReport(offer, false)
  const json = JSON.stringify(saved)
  assert.ok(!json.includes(phrase))
  assert.ok(!json.includes('Private applicant'))
  assert.ok(!json.includes('private-offer.pdf'))
  assert.ok(!json.includes('sourceText'))
  assert.equal(saved.details.job_title, null)
  assert.equal(saved.ocr_warning, true)
  assert.equal(saved.fallback_reason, 'model_busy')
  assert.deepEqual(saved.missing, ['job title'])
})

test('evidence choice retains bounded excerpts and comparison keeps only snapshots', () => {
  const saved = snapshotReport(offer, true)
  assert.equal(saved.concerns[0].excerpt, phrase)
  assert.equal(saved.details.company_name.excerpt, phrase)
  const comparison = snapshotComparison([offer, null, null], ['compensation'], true)
  assert.equal(comparison.offers.length, 3)
  assert.equal(comparison.offers[0].concerns[0].excerpt, phrase)
  assert.ok(!JSON.stringify(comparison).includes('sourceText'))
  assert.ok(!JSON.stringify(comparison).includes('This full document'))
  const longOffer = globalThis.structuredClone(offer)
  longOffer.result.concerns[0].evidence.text = 'x'.repeat(700)
  assert.equal(Array.from(snapshotReport(longOffer, true).concerns[0].excerpt).length, 600)
})
