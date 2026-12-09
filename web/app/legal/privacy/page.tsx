export default function PrivacyPage() {
  return (
    <article className="max-w-3xl space-y-3 text-sm leading-6 text-slate-300">
      <h1 className="font-display text-3xl text-white">Privacy</h1>
      <p className="rounded-lg border border-amber-400/50 bg-amber-950/30 p-3">Draft template. It has not been reviewed by a lawyer. Replace the bracketed items and have it reviewed before selling access.</p>
      <p>The controller of your data is [legal business name]. Contact for privacy requests: [privacy email].</p>
      <p>Stored: your email address, a PBKDF2 password hash, plan and payment references, projects you save, monthly usage counts, team invites, terms acceptance, and short audit records. Card numbers are never accepted or stored.</p>
      <p>Research questions are sent to PubMed. Gene symbols and drug names are sent to the databases you query, such as UniProt, PDBe, Reactome, CIViC, ChEMBL or DGIdb.</p>
      <p>Stripe or Razorpay, when configured, handle payment details. An email provider delivers confirmation and reset messages. [List your hosting, database and email providers and their locations.]</p>
      <p>You can download your data or delete your account on the account page. Deletion removes the account, projects and invites; audit records with an internal identifier remain. Backups and payment-provider records follow their own retention periods: [state them].</p>
      <p>Do not submit patient-identifiable information.</p>
      <p>[Legal basis, retention periods, international transfers and your rights under the laws that apply, such as India's DPDP Act or the GDPR, to be written by your lawyer.]</p>
    </article>
  );
}
