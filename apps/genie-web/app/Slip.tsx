"use client";
import { Bill, Preview, rupees } from "./api";

type Props = {
  cart: Bill | null;
  preview: Preview | null;
  busy: boolean;
  onConfirm: () => void;
  onBack: () => void;
};

export default function Slip({ cart, preview, busy, onConfirm, onBack }: Props) {
  const bill = preview ?? cart;
  return (
    <aside className="slip h-fit bg-slip p-5 tabular-nums">
      <h2 className="text-xl font-extrabold">{preview ? "Check your order" : "Your cart"}</h2>
      {!bill?.items.length ? (
        <p className="mt-2">Nothing yet. Ask Genie for a dish.</p>
      ) : (
        <>
          {bill.restaurant_name && (
            <p>{bill.restaurant_name}, about {bill.eta_minutes} min</p>
          )}
          <ul className="mt-3 space-y-2 border-b border-dashed border-ink/30 pb-3">
            {bill.items.map((i) => (
              <li key={i.dish_id} className="flex justify-between gap-3">
                <span>{i.quantity} × {i.name}</span>
                <span>{rupees(i.quantity * i.unit_price_paise)}</span>
              </li>
            ))}
          </ul>
          <dl className="mt-3 grid grid-cols-[1fr_auto] gap-y-1">
            <dt>Subtotal</dt><dd>{rupees(bill.subtotal_paise)}</dd>
            <dt>Delivery</dt><dd>{rupees(bill.delivery_fee_paise)}</dd>
            <dt>Tax</dt><dd>{rupees(bill.tax_paise)}</dd>
            <dt className="text-lg font-extrabold">Total</dt>
            <dd className="text-lg font-extrabold">{rupees(bill.total_paise)}</dd>
          </dl>
        </>
      )}
      {preview && (
        <div className="mt-4 space-y-2">
          <p className="text-sm">
            {preview.high_value
              ? "Over ₹2,000, so you will be asked to confirm twice."
              : "Nothing is ordered until you confirm."}
          </p>
          <button className="w-full bg-haldi" disabled={busy} onClick={onConfirm}>
            Confirm order
          </button>
          <button className="w-full" disabled={busy} onClick={onBack}>Back to cart</button>
        </div>
      )}
      <p className="mt-3 text-sm text-ink/70">
        Allergen details come from restaurant data and do not rule out cross-contact. Check with the
        restaurant if your allergy is serious.
      </p>
    </aside>
  );
}
