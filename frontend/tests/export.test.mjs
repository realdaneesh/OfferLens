import assert from 'node:assert/strict'
import test from 'node:test'
import { snapshotComparison, snapshotReport } from '../src/data/exportSnapshot.ts'
import { buildExportPayload } from '../src/data/exportPayload.ts'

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

test('exported report excludes document text and passages unless the user opts in', () => {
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

test('account-free export payload keeps documents out and labels each report type', () => {
  const timestamp = '2027-01-01T00:00:00.000Z'
  const analysis = buildExportPayload({ kind: 'analysis', offer }, false, timestamp)
  assert.equal(analysis.kind, 'analysis')
  assert.equal(analysis.exported_at, timestamp)
  assert.ok(!JSON.stringify(analysis).includes('Private applicant'))
  assert.ok(!JSON.stringify(analysis).includes('sourceText'))

  const comparison = buildExportPayload({ kind: 'comparison', offers: [offer, null, null], priorities: ['compensation'] }, false, timestamp)
  assert.equal(comparison.data.offers.length, 3)
  assert.ok(!JSON.stringify(comparison).includes('This full document'))

  const company = buildExportPayload({ kind: 'company_check', report: {
    company_name: 'Aperture Studio', company_domain: 'example.com', recruiter_domain: null, checks: [],
  } }, false, timestamp)
  assert.equal(company.data.company_domain, 'example.com')
})
