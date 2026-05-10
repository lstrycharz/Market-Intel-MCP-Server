# US Sweepstakes Casino Regulatory Status

> Reference snapshot maintained as part of the Market Intelligence MCP server.
> Always verify with `check_state_availability` for the latest status — the
> regulatory landscape is changing rapidly through 2025–2026.

## How sweepstakes casinos operate legally

Sweepstakes casinos operate under federal sweepstakes law rather than
state gambling law. The dual-currency model (Gold Coins for play-only
fun, Sweeps Coins for prize redemption with a free Alternative Method
of Entry) is the structural device that keeps them outside the
definition of "gambling" in most state statutes.

State legislatures and Attorneys General have increasingly challenged
this distinction since 2024. The categories below reflect the situation
as of the snapshot date and should be cross-checked with current news
via `get_recent_news`.

## Sweepstakes prohibited or actively restricted

Operators in these states either decline to offer Sweeps Coins
redemption, geo-block entirely, or face active enforcement. Players in
these states often see "Not available in your state" messaging.

- **Washington** — long-standing strict gambling law; sweepstakes
  excluded from operator availability lists historically.
- **Idaho** — explicit AG guidance that dual-currency sweepstakes
  qualify as illegal gambling.
- **Michigan** — Michigan Gaming Control Board issued cease-and-desist
  letters to multiple operators starting 2023.
- **New York** — sweepstakes-casino ban legislation passed; enforcement
  ramped up through 2025.
- **Nevada** — protects licensed real-money operators; sweepstakes
  generally not offered.
- **Connecticut** — limited operator availability, AG scrutiny.
- **Louisiana, Maryland, Tennessee, West Virginia** — most major
  operators exclude these states from Sweeps Coins eligibility.
- **California** — passed sweepstakes-prohibition legislation in 2026.
- **Iowa** — gave the Racing and Gaming Commission expanded authority
  in 2026 to issue cease-and-desist orders against unlicensed operators.

## Active legislation pending

These states have introduced bills affecting sweepstakes operations
that have not yet become law as of the snapshot date.

- **Oklahoma** — Senate Bill 1589 advanced to the governor (proposed
  effective date Nov 1, 2026).
- **New Jersey** — multiple competing bills, mixed outcomes.
- **Mississippi, Florida, Arizona** — periodic legislative attempts.

## Operating with limited friction

Most other US states do not have sweepstakes-specific prohibitions and
permit dual-currency operation, though local law may still apply.
Operators typically include these states in their service area unless
specifically named by an operator's terms.

## What operators consider when choosing service area

- State gambling law definitions
- AG opinions and enforcement history
- Banking partner policies (some processors decline specific states)
- Licensing requirements for AMOE administration

## Player implications

A player in a "prohibited" state typically cannot redeem Sweeps Coins
for cash even if they can technically access the platform. Many
operators detect via geolocation at redemption time, not signup. This
is why `list_sweeps_casinos(state="...")` filters do not always reflect
a yes/no answer for that state — the casino may be reachable but not
fully usable.
