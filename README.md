# Pump.fun token listener

Reports every new Pump.fun token, its first five buyers, and the moment it graduates to a PumpSwap pool. One Python file, one Bitquery WebSocket subscription.

```mermaid
flowchart LR
  A[Bitquery stream] --> B[New token: create record]
  B --> C[First buyers: curve buys by slot]
  C --> D[Graduation: migrate record, once per coin]
```

## Run

```bash
pip install -r requirements.txt
```

```bash
BITQUERY_TOKEN=your_token python listener.py 15
```

The argument is how many minutes to listen (default 15). Get a token at https://account.bitquery.io. Streams are billed by the minute; check the [pricing page](https://bitquery.io/pricing) for the plan that covers them.

## Output

```
NEW  DtDLLF…gpump WISH (christmas) creator 2cCAZ5…pR2p slot 480124602
BUY #1 WISH 2cCAZ5…pR2p paid 0.985371984 SOL, 0 slots after launch
BUY #2 WISH Gygj9Q…BUpA paid 0.119919770 SOL, 3 slots after launch
GRAD 88EBLC…Hpump ? pool DF5tgq…7UzB, created before this listener started
```

A full two-minute run is in [sample-output.txt](sample-output.txt): 48 new tokens, the same count the API returns for those slots.

## How it works

- `events` feed: Pump.fun `create`, `create_v2`, `migrate` and `migrate_v2` instructions.
- `buys` feed: bonding-curve trades whose method starts with `buy`. The bought mint is the coin, whatever the curve is quoted in.
- Accounts are read by IDL name (`mint`, `base_mint`, `pool`), not by position, because `migrate` and `migrate_v2` order them differently.

## Three things that break a naive listener

1. A token's first buys can arrive before its create record. Buys for an unknown mint wait up to 30 seconds and are replayed in slot order.
2. About half of graduated tokens get more than one migrate record. Graduation is reported once per mint.
3. Not every curve is quoted in SOL. Picking "the side that is not SOL" as the coin miscounts; the buy or sell method tells you which side is the coin.

## Measured

Coins created 26 November to 2 December 2026 (UTC), each followed for 7 days: 289,484 created, 5,517 graduated (1.91%, about 1 in 52). Median time from creation to graduation: 207 seconds.
