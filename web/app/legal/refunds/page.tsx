export default function RefundsPage() {
  return (
    <article className="max-w-3xl space-y-3 text-sm leading-6 text-slate-300">
      <h1 className="font-display text-3xl text-fg">Cancellation and refunds</h1>
      <p className="rounded-lg border border-tide/50 bg-tide/10 p-3 text-fg">Early access. OncoTarget AI is a free research tool while we collect feedback. These pages describe how it works today. They are a plain-language draft that has not been reviewed by a lawyer, and they will be updated before any paid plan or public launch.</p>
      <h2 className="pt-3 font-display text-lg text-fg">Early access: nothing to pay</h2>
      <p>During early access OncoTarget AI is free, no payment is taken, and there is nothing to cancel or refund.</p>
      <h2 className="pt-3 font-display text-lg text-fg">When paid plans start</h2>
      <p>This page will be updated before any plan can be bought. The intended approach is below, and it may change.</p>
      <p>Stripe subscriptions: cancel renewal from the subscription page. Access continues to the end of the paid period.</p>
      <p>Razorpay payments are one-time and give 30 days of access. Nothing renews automatically.</p>
      <p>A full refund ends the paid access bought with that payment and cancels a Stripe subscription. A partial refund does not.</p>
      <p>Deleting your account cancels a Stripe subscription immediately.</p>
      <p>[Who may ask for a refund, within how many days and how: to be decided before paid plans open.] Contact: sik971689@gmail.com.</p>
    </article>
  );
}
