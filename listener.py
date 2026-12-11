"""Pump.fun listener: new token -> first buyers -> graduation to a PumpSwap pool.

One Bitquery WebSocket subscription, two feeds:
  events: Pump.fun create and migrate instructions
  buys:   buys on the Pump.fun bonding curve
Run:  BITQUERY_TOKEN=... python listener.py [minutes]   (default 7)
"""
import asyncio, json, os, sys, time
from datetime import datetime

import websockets

PUMP = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
URL = "wss://streaming.bitquery.io/graphql?token=" + os.environ["BITQUERY_TOKEN"]
FIRST_BUYERS = 5          # buys to report per new token (one wallet can make several)
HOLD_SECONDS = 30         # how long a buy waits for its create record
KEEP_SECONDS = 24 * 3600  # 93% of graduations happen within a day of creation

SUBSCRIPTION = """
subscription {
  Solana {
    events: Instructions(where: {
      Instruction: {Program: {Address: {is: "%s"},
                              Method: {in: ["create", "create_v2", "migrate", "migrate_v2"]}}},
      Transaction: {Result: {Success: true}}}) {
      Block { Slot Time }
      Transaction { Signature Index }
      Instruction {
        Program { Method AccountNames
          Arguments { Name Value { ... on Solana_ABI_String_Value_Arg { string } } } }
        Accounts { Address }
      }
    }
    buys: DEXTrades(where: {
      Trade: {Dex: {ProtocolName: {is: "pump"}}},
      Instruction: {Program: {Method: {startsWith: "buy"}}},
      Transaction: {Result: {Success: true}}}) {
      Block { Slot Time }
      Transaction { Signature Index Signer }
      Trade { Buy { Currency { MintAddress } }
              Sell { Amount Currency { Symbol } } }
    }
  }
}
""" % PUMP

tokens, waiting, graduated = {}, {}, set()   # mint -> token, mint -> early buys, mints reported
stats = {"created": 0, "graduated": 0, "early_buys": 0, "repeat_migrates": 0, "bytes": 0}


def ts(block):
    return datetime.fromisoformat(block["Time"].replace("Z", "+00:00")).timestamp()


def account(ins, *names):
    """Read an account by its name in the program's IDL, not by position."""
    for name in names:
        if name in ins["Program"]["AccountNames"]:
            return ins["Accounts"][ins["Program"]["AccountNames"].index(name)]["Address"]


def clean(text):
    """Names and symbols are typed by the creator: drop line breaks and other non-printing characters."""
    return "".join(c for c in str(text) if c.isprintable())


def on_buy(row):
    mint = row["Trade"]["Buy"]["Currency"]["MintAddress"]
    token = tokens.get(mint)
    if token is None:                       # the create record may arrive after its first buys
        waiting.setdefault(mint, []).append((time.time(), row))
        return
    if len(token["buyers"]) < FIRST_BUYERS:
        sell = row["Trade"]["Sell"]
        token["buyers"].append(row["Transaction"]["Signer"])
        print("BUY #%d %s %s buyer %s paid %s %s, %d slots after launch" % (
            len(token["buyers"]), mint, token["symbol"], row["Transaction"]["Signer"], sell["Amount"],
            clean(sell["Currency"]["Symbol"]), int(row["Block"]["Slot"]) - token["slot"]), flush=True)   # symbols repeat, so print the mint


def on_event(row):
    ins, slot = row["Instruction"], int(row["Block"]["Slot"])
    if ins["Program"]["Method"].startswith("create"):
        mint = account(ins, "mint")
        args = {a["Name"]: a["Value"].get("string") for a in ins["Program"]["Arguments"]}
        tokens[mint] = {"symbol": clean(args.get("symbol")), "slot": slot, "time": ts(row["Block"]), "buyers": []}
        stats["created"] += 1
        print("NEW  %s %s (%s) creator %s slot %d" % (
            mint, tokens[mint]["symbol"], clean(args.get("name")), account(ins, "user"), slot), flush=True)
        early = sorted(waiting.pop(mint, []), key=lambda b: (int(b[1]["Block"]["Slot"]), b[1]["Transaction"]["Index"]))
        stats["early_buys"] += len(early)
        for _, buy in early:
            on_buy(buy)
    else:                                   # migrate or migrate_v2: the token graduated
        mint = account(ins, "base_mint", "mint")
        if mint in graduated:               # about half of graduated tokens get a second migrate record
            stats["repeat_migrates"] += 1
            return
        graduated.add(mint)
        stats["graduated"] += 1
        token = tokens.get(mint)
        age = "%d s and %d slots after launch" % (ts(row["Block"]) - token["time"], slot - token["slot"]) \
            if token else "created before this listener started"
        print("GRAD %s %s pool %s, %s" % (mint, token["symbol"] if token else "?", account(ins, "pool"), age), flush=True)


def prune():
    now = time.time()
    for mint in [m for m, buys in waiting.items() if now - buys[0][0] > HOLD_SECONDS]:
        del waiting[mint]
    for mint in [m for m, t in tokens.items() if now - t["time"] > KEEP_SECONDS]:
        del tokens[mint]


async def listen(stop_at):
    async with websockets.connect(URL, subprotocols=["graphql-ws"], max_size=None) as ws:
        await ws.send(json.dumps({"type": "connection_init"}))
        await ws.send(json.dumps({"id": "1", "type": "start", "payload": {"query": SUBSCRIPTION}}))
        while time.time() < stop_at:
            raw = await asyncio.wait_for(ws.recv(), timeout=30)
            stats["bytes"] += len(raw)
            msg = json.loads(raw)
            if msg.get("type") in ("error", "connection_error"):
                raise RuntimeError(json.dumps(msg)[:500])
            data = ((msg.get("payload") or {}).get("data") or {}).get("Solana") or {}
            for row in data.get("events") or []:      # creates first, so buys in the same message find their token
                on_event(row)
            for row in data.get("buys") or []:
                on_buy(row)
            prune()


async def main():
    minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 7
    stop_at = time.time() + minutes * 60
    while time.time() < stop_at:
        try:
            await listen(stop_at)
        except (OSError, asyncio.TimeoutError, websockets.ConnectionClosed) as err:
            print("stream dropped (%s), reconnecting" % type(err).__name__, flush=True)
            await asyncio.sleep(2)
    stats["mb"] = stats["bytes"] / 1e6
    print("done: %(created)d created, %(graduated)d graduated, %(early_buys)d buys arrived before their create record, "
          "%(repeat_migrates)d repeat migrate records skipped, %(mb).1f MB received" % stats)


if __name__ == "__main__":
    asyncio.run(main())
