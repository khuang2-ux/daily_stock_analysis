# Personal fund dashboard

This folder contains the initial fund positions and a static dashboard for the public repository owner.

## Dashboard

- `index.html` displays portfolio value, invested cost, unrealized P/L, fund-level NAV, allocation, and a 60-point NAV trend chart with period return and maximum drawdown.
- `refresh_fund_data.py` queries Eastmoney's confirmed NAV history endpoint, then writes `fund_positions_live.json` with up to 60 confirmed NAV observations per fund.
- `.github/workflows/fund-dashboard-pages.yml` builds and deploys the page after portfolio changes, on demand, and on weekdays at 23:30 China Standard Time.
- The checked-in JSON is the screenshot-based starting view; the workflow refreshes it before publishing.

The dashboard uses confirmed NAV, not an intraday estimate. QDII funds can publish NAV later than domestic funds. If a fetch fails, the output marks that position as a screenshot reference instead of presenting it as current. The screenshots' headline asset totals do not fully reconcile with units × displayed NAV, so the snapshot view intentionally recalculates value and P/L from units, NAV, and cost basis; the dashboard calls this out until a fresh NAV refresh succeeds.

## One-time GitHub Pages setup

After these files are on the repository's default branch, open **Settings → Pages** and set **Build and deployment → Source** to **GitHub Actions**. Then run **Actions → Fund portfolio dashboard → Run workflow** once. The scheduled workflow republishes the page after that.

GitHub Actions must be enabled for this repository. The page is public because this repository is public.

## Data scope

The CSV is a starting snapshot transcribed from screenshots. It contains units and cost basis, but not the transaction history, fees, or dividend events. The JSON displayed before the first refresh uses the screenshot NAVs; it is not a live quote. The generated JSON is not automatically imported into the main DSA app's database.
