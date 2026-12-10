export default function PrivacyPage() {
  return (
    <article className="max-w-3xl space-y-3 text-sm leading-6 text-slate-300">
      <h1 className="font-display text-3xl text-fg">Privacy</h1>
      <p className="rounded-lg border border-tide/50 bg-tide/10 p-3 text-fg">Early access. OncoTarget AI is a free research tool while we collect feedback. These pages describe how it works today. They are a plain-language draft that has not been reviewed by a lawyer, and they will be updated before any paid plan or public launch.</p>
      <h2 className="pt-3 font-display text-lg text-fg">Who is responsible</h2>
      <p>The person responsible for your data is Shubhakeerthi K, India. Privacy requests: sik971689@gmail.com.</p>
      <h2 className="pt-3 font-display text-lg text-fg">What we store</h2>
      <p>Your email address, a salted PBKDF2 password hash (never your password), your saved projects, monthly usage counts, team invites you send, when you accepted the terms, whether your email is confirmed, and short audit records of account actions such as sign-up, sign-in and password changes. Card numbers are never accepted or stored, and no payments can be made during early access.</p>
      <h2 className="pt-3 font-display text-lg text-fg">What leaves the service</h2>
      <p>Your research question is sent to PubMed. Gene symbols and drug names are sent to the databases you choose to query, such as UniProt, PDBe, Reactome, CIViC, SIGNOR, ChEMBL or DGIdb. Those requests do not include your email address.</p>
      <h2 className="pt-3 font-display text-lg text-fg">Services we use</h2>
      <p>Vercel hosts the website and the API. Neon hosts the database. Gmail sends confirmation, reset and invitation emails, so those messages pass through Google. When you invite someone, we send their address one email saying you invited them. Hosting providers may keep short technical logs, such as request times and network addresses. We use your network address only to limit abuse and do not store it with your account.</p>
      <h2 className="pt-3 font-display text-lg text-fg">Your choices</h2>
      <p>You can download your data, sign out everywhere, change your password or delete your account from the account page. Deleting removes the account, saved projects and invites. Audit records that carry only an internal identifier remain. Provider backups follow their own retention periods.</p>
      <p>Do not submit patient-identifiable information.</p>
      <p>[Legal basis, retention periods, international transfers and your rights under the laws that apply, such as India's DPDP Act or the GDPR: to be written when this draft is reviewed by a lawyer.]</p>
    </article>
  );
}
