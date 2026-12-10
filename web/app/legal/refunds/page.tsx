export default function RefundsPage() {
  return (
    <article className="max-w-3xl space-y-3 text-sm leading-6 text-slate-300">
      <h1 className="font-display text-3xl text-fg">Cancellation and refunds</h1>
      <p className="rounded-lg border border-warn/50 bg-warn/10 p-3">Draft template. It has not been reviewed by a lawyer. Replace the bracketed items and have it reviewed before selling access.</p>
      <p>Stripe subscriptions: cancel renewal from the subscription page. Access continues to the end of the paid period.</p>
      <p>Razorpay payments are one-time and give 30 days of access. Nothing renews automatically.</p>
      <p>A full refund ends the paid access bought with that payment and cancels a Stripe subscription. A partial refund does not.</p>
      <p>Deleting your account cancels a Stripe subscription immediately.</p>
      <p>[State who may ask for a refund, within how many days, and how.] Contact: [support email].</p>
    </article>
  );
}
