# Architecture diagrams

How the app is put together, what each button calls, and how data moves through one scan.

| Colour | Meaning |
|---|---|
| Blue | You, your browser, or the scheduler |
| Purple | The dashboard (`dashboard/server.js`) |
| Green | The Python engine (`engine/`) |
| Pink | Safety gates and order placement |
| Orange | Outside services: Kite, Yahoo Finance, niftyindices.com, api.ipify.org |
| Yellow | Files on your computer |

## Architecture

![Architecture: browser and scheduler, dashboard, Python engine, outside services and local files](architecture.png)

## API calls

![API calls: each dashboard action, its local route, the engine command and what that calls](api-calls.png)

**Exit all trades except Protected** (`engine/exit_today.py`; the top button and the Positions sub-tab, which differ only in their confirm word) switches Pause on before it sells. It shares an order lock (`data/order.lock`) with the engine, so the two never send orders at the same time.

**Protected stocks** (`engine/protected.py`, Positions sub-tab) only reads: `kite.holdings()` filtered to `protected_symbols`. Each read is saved to `data/protected_holdings.json`, with one value per day in `data/protected_history.json`, so the tab still shows the last read when Kite isn't logged in. Held-since dates are in `data/protected_since.json`.

## Data flow

![Data flow of one scan: sell check, buy check, then saving the results](data-flow.png)

Back to the [project README](../../README.md).
