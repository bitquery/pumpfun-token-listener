# Pump.fun token listener

Reports every new Pump.fun token, its first five buys, and the moment it graduates to a PumpSwap pool. One Python file, one Bitquery WebSocket subscription.

```mermaid
flowchart LR
  A[Bitquery stream: creates, migrates, curve buys] --> M[(In memory: coins, held buys, graduated mints)]
  M --> D[Printed lines: NEW, BUY, GRAD once per coin]
```

## Run

```bash
pip install -r requirements.txt
```

```bash
BITQUERY_TOKEN=your_token python listener.py 7
```

The argument is how many minutes to listen. Get a token at https://account.bitquery.io.

Bitquery bills a stream on stream count, stream-minutes and data. The listener asks for two feeds, and each feed counts as one stream, so 7 minutes is 14 stream-minutes, or 16 when each stream's partial minute rounds up. The free trial listed 17 on the [pricing page](https://bitquery.io/pricing) on 11 December 2026. Without an argument the listener runs for 7 minutes.

## Output

```
NEW  DNcqwPus7pfPSR1wirois1z9586Y59ZZWXjdLAcbpump trench (trench life) creator BRzHAAzn5NVeYR3uHztZcWzuUcVNZcxNYUf2h1RyuEkJ slot 480136690
BUY #1 DNcqwPus7pfPSR1wirois1z9586Y59ZZWXjdLAcbpump trench buyer BRzHAAzn5NVeYR3uHztZcWzuUcVNZcxNYUf2h1RyuEkJ paid 0.243324506 SOL, 0 slots after launch
BUY #2 DNcqwPus7pfPSR1wirois1z9586Y59ZZWXjdLAcbpump trench buyer H3858uyhd33iB5BqgN5CWHNZWyzG7xjqdJGNW5voT1dG paid 0.024691357 SOL, 1 slots after launch
BUY #3 DNcqwPus7pfPSR1wirois1z9586Y59ZZWXjdLAcbpump trench buyer Gygj9QQby4j2jryqyqBHvLP7ctv2SaANgh4sCb69BUpA paid 0.041312584 SOL, 4 slots after launch
BUY #4 DNcqwPus7pfPSR1wirois1z9586Y59ZZWXjdLAcbpump trench buyer B1G1iaVb94ciUd3nwVMV9fv2eUPNPWnWHKkR1t8mMDFK paid 0.048641975 SOL, 6 slots after launch
BUY #5 DNcqwPus7pfPSR1wirois1z9586Y59ZZWXjdLAcbpump trench buyer Gygj9QQby4j2jryqyqBHvLP7ctv2SaANgh4sCb69BUpA paid 0.082425710 SOL, 7 slots after launch
...
GRAD 7bSnUmQ9CqYbVy21KguPpEF4n33kRFpFmcQNnD7opump ? pool 8Uy1PJgg5HM8351oYTgEn2ojHJUVAzP96chTeSybMkMQ, created before this listener started
GRAD DNcqwPus7pfPSR1wirois1z9586Y59ZZWXjdLAcbpump trench pool o8uuUW5diJ5cyzj9DBqP8Eyv9VYpSBFk5nE15uFmvLG, 349 s and 1642 slots after launch
```

- `NEW`: mint, symbol, name, creator wallet, slot.
- `BUY`: number, mint, symbol, buyer wallet, what was paid, slots since launch.
- `GRAD`: mint, symbol, PumpSwap pool, time since launch.

A full 15-minute run from 11 December 2026 is in [sample-output.txt](sample-output.txt): 350 new tokens and 14 migrate records for 8 coins. The API returns the same mints for those slots. The last line of a run sums it up: tokens created, graduations, buys that arrived before their create record, repeat migrate records skipped and MB received.

## How it works

- `events` feed: Pump.fun `create`, `create_v2`, `migrate` and `migrate_v2` instructions.
- `buys` feed: bonding-curve trades whose method starts with `buy`. The bought mint is the coin, whatever the curve is quoted in.
- Accounts are read by IDL name (`mint`, `base_mint`, `pool`), because `migrate` and `migrate_v2` order them differently.
- Coins are kept in memory for a day. Buys for a mint the listener has not seen yet are held for 30 seconds.

## Four things that break a naive listener

1. A token's first buys can arrive before its create record. Buys for an unknown mint wait up to 30 seconds and are replayed in slot order.
2. More than half of graduated tokens get more than one migrate record. Graduation is reported once per mint.
3. Not every curve is quoted in SOL. Picking "the side that is not SOL" as the coin miscounts; the buy or sell method tells you which side is the coin.
4. The first buyer is usually the creator. In the sample run, 276 of 295 first buys came from the wallet that created the coin, so the creator is printed on the `NEW` line.

## Limits

- State is in memory only. A restart forgets every coin.
- A coin is forgotten a day after its launch. A later graduation prints with no launch details.
- If the connection drops, the listener reconnects after two seconds. Events during the gap are lost.
- Only buys whose method starts with `buy` are counted. A buy routed through another method, such as `multi_hop_curve_swap`, is skipped.
- The five `BUY` lines are buys. One wallet can fill several of them.
- Symbols repeat across coins and names are whatever the creator typed. The listener strips line breaks and other non-printing characters from them. Key your own code on the mint.
- The code reads data only. It places no orders.

## Measured

Coins created 26 November to 2 December 2026 (UTC), each followed for 7 days: 280,313 created, 5,485 graduated (1.96%, about 1 in 51). Median time from creation to graduation: 210 seconds. Successful transactions only.
