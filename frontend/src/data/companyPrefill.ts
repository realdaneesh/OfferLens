import type { CompanyCheckInput } from '../api/companyCheck'

// Only labelled or clearly attributed contact information is suggested.
// Conflicting candidates leave the field empty so the user can choose.
const websiteLabel = /^[ \t]*(?:(?:official|company|employer|organisation|organization|career|careers)[ \t]+)?(?:website(?: address)?|domain)[ \t]*[:–—][ \t]*([^\s,;]+)/gim
const websiteMention = /\b(?:visit|see|check) (?:our|the company['’]s) (?:official )?(?:website|careers site)(?:\s+at|\s*:)\s*(https?:\/\/[^\s<>]+|www\.[^\s<>]+)/gi
const recruiterLine = /^[ \t]*(?:(?:recruiter|recruitment|hiring|talent acquisition|human resources|hr)(?:['’]s)?(?:[ \t]+(?:contact|email|e-mail|team)){0,2}|(?:company|contact)[ \t]+(?:email|e-mail)|from)[ \t]*[:–—][ \t]*([^\r\n]{1,260})/gim
const email = /[a-z0-9!#$%&'*+/=?^_`{|}~.-]+@[\p{L}\p{N}-]+(?:\.[\p{L}\p{N}-]+)+/giu
const companyId = /\b(?:[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}|[A-Z]{3}-\d{4}(?=[\s,.;)]|$))/gi
const udyam = /\bUDYAM-[A-Z]{2}-\d{2}-\d{7}\b/gi

function one(values: Iterable<string>): string {
  const unique = new Set([...values].map((value) => value.trim()).filter(Boolean))
  return unique.size === 1 ? [...unique][0] : ''
}

function hostname(candidate: string): string {
  const value = candidate.replace(/^[<(]+|[>).]+$/g, '')
  try {
    const url = new URL(value.includes('://') ? value : `https://${value}`)
    if ((url.protocol === 'https:' || url.protocol === 'http:') && !url.port && !url.username && !url.password && url.hostname.includes('.')) {
      return url.hostname
    }
  } catch {
    // A malformed document hint is left empty.
  }
  return ''
}

export function companyPrefill(text: string, companyName?: string): CompanyCheckInput {
  const sites = [
    ...Array.from(text.matchAll(websiteLabel), (match) => hostname(match[1])),
    ...Array.from(text.matchAll(websiteMention), (match) => hostname(match[1])),
  ]
  const contacts = Array.from(text.matchAll(recruiterLine))
    .flatMap((line) => Array.from(line[1].matchAll(email), (match) => {
      const [name, host] = match[0].split('@')
      return `${name}@${host.toLowerCase()}`
    }))
  const ids = Array.from(text.matchAll(companyId))
    .filter((match) => match[0].length === 21 || /\bLLPIN\s*[:–—]?\s*$/i.test(text.slice(Math.max(0, match.index - 20), match.index)))
    .map((match) => match[0].toUpperCase())
  return {
    company_name: companyName?.slice(0, 160) ?? '',
    company_website: one(sites),
    recruiter_email: one(contacts),
    company_id: one(ids),
    udyam_number: one(Array.from(text.matchAll(udyam), (match) => match[0].toUpperCase())),
  }
}
