const feeAmount = '₹2,500'

export const sampleOffer = {
  company: 'Aperture Studio',
  role: 'Product Design Intern',
  fileName: 'Internship_offer.pdf',
  clauses: [
    {
      id: 'compensation',
      heading: 'Compensation',
      value: '₹28,000 / month',
      text: 'You will receive a monthly stipend of ₹28,000.',
      explanation: 'The offer states a monthly stipend. Ask whether any deductions apply and when the stipend is paid.',
      question: 'What amount will I receive after deductions, and when will I be paid?',
    },
    {
      id: 'payment',
      heading: 'Upfront payment',
      value: `${feeAmount} onboarding fee`,
      text: `A ${feeAmount} onboarding fee is payable before your start date.`,
      explanation: 'The offer asks for payment before you start. Verify the request through an independently sourced company contact before sending money.',
      question: 'Why is there an onboarding fee, and can the company confirm it through an official channel?',
    },
    {
      id: 'notice',
      heading: 'Notice period',
      value: '30 calendar days',
      text: 'Either party may end the internship with 30 calendar days’ written notice.',
      explanation: 'The clause requires 30 days of written notice. Ask whether the period can be shortened by mutual agreement.',
      question: 'Can the notice period be shortened if we both agree?',
    },
  ],
} as const

export type ClauseId = (typeof sampleOffer.clauses)[number]['id']
