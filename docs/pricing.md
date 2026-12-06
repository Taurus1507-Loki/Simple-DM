# Pricing & unit economics

> Competitor figures below come from the blueprint's snapshot (checked 06 Dec 2026 by the blueprint author). They were **not independently re-verified** in this build session. Re-check the official pricing pages before publishing comparisons.

## Plans (seeded; editable in Admin → Plans, stored in paise)
| Plan | ₹/month | ₹/year (seed) | DMs/month | IG accounts | Active automations | History |
|---|---:|---:|---:|---:|---:|---:|
| Free | 0 | — | 300 | 1 | 2 | 7 days |
| Starter | 79 | 790 | 3,000 | 1 | 15 | 30 days |
| Creator | 199 | 1,990 | 15,000 | 2 | 50 | 90 days + CSV |
| Agency | 399 | 3,990 | 40,000 | 5 | 150 | 90 days |

Credits: one accepted private reply = 1 credit; a public reply paired with a DM is free; a public-only reply costs 1 credit (prevents unmetered reply spam). No overage charges.

## Competitor snapshot (unverified, from the blueprint)
| Tool | Entry pricing | Note |
|---|---|---|
| Manychat | Free 25 contacts; Essential $17/mo ($14 annual), 250 contacts | Contact-based, not DM-based |
| SuperProfile | ₹99 first month, then ₹499; free tier | Bundles commerce |
| LinkDM | Free 1,000 DMs/mo; paid from $19/mo | Larger free quota than ours |
| ReplyKaro | From ₹99/mo; free tier | INR, narrow workflow |
| Others | ₹49 entry tiers reported (unverified) | Do not claim "cheapest" |

## Unit economics (blueprint model, rechecked arithmetic)
- Mix 60% Starter / 30% Creator / 10% Agency → ARPA = 0.6×79 + 0.3×199 + 0.1×399 = **₹147.00**.
- Payment cost: the blueprint assumes 2.5%. Razorpay's standard rate is commonly ~2% + 18% GST on the fee ≈ 2.36%, and UPI Autopay/subscriptions may differ. **Verify**. At 2.5% → ₹3.68.
- Support reserve ₹10 → contribution ≈ **₹133.3/paid account**.
- Fixed infra ₹3,000/mo → break-even ≈ **23 paid accounts**. At ₹10,000/mo fixed → 76.
- Taxes: GST registration becomes mandatory above ₹20 lakh/yr turnover for services (verify with a CA). Displayed prices currently say "+ applicable taxes".

## Flags & recommendations
1. **Free plan is below competitors' free quotas** (300 vs LinkDM's 1,000). It's financially safe but may hurt acquisition. Consider 500 DMs and keeping the 2-automation cap.
2. **Annual plans** are seeded at 10× monthly but the blueprint advises waiting for retention evidence. Set `price_yearly_paise` to null in Admin to hide annual until then.
3. **₹79 Starter** is sustainable on variable cost (DMs are free API calls) but support time dominates at that price. Keep self-serve onboarding strong.
4. Per-message cost is ~₹0 (Meta API is free), so DM limits are about **abuse and support control**, not infrastructure cost. Agency 40k DMs at 300/hour/account is reachable.
5. Track actual cost per 1,000 sends and per active account monthly (Admin → Expenses).
