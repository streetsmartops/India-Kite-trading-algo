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

## Data flow

![Data flow of one scan: sell check, buy check, then saving the results](data-flow.png)

Back to the [project README](../../README.md).
