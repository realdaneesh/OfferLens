import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router'
import { CompanyCheckPanel } from '../components/CompanyCheckPanel'
import type { CompanyCheckReport } from '../api/companyCheck'

export function CompanyCheckPage({ report, onReport }: { report: CompanyCheckReport | null; onReport: (report: CompanyCheckReport | null) => void }) {
  return (
    <div className="wrapper subpage">
      <Link to="/" className="back-link"><ArrowLeft size={18} aria-hidden="true" /> Back to home</Link>
      <header className="subpage-header">
        <h1>Company Check</h1>
        <p>Compare the recruiter’s email domain with the company’s website, review public domain records, and find the official registration checks.</p>
      </header>
      <CompanyCheckPanel currentReport={report} onReport={onReport} />
    </div>
  )
}
