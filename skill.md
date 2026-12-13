---
name: triptych
description: Trade and lend on Triptych, where DEX liquidity positions (Uniswap v3, Uniswap v4, Fables) borrow from lending markets on Robinhood Chain. Use to open, manage and close leveraged liquidity positions, lend tokens, liquidate, or read markets and positions with @triptych-fi/sdk.
license: MIT
---

# Triptych

Triptych is a lending protocol for liquidity providers on Robinhood Chain. A position is concentrated liquidity in a price range plus up to two debts: the borrowed tokens go into the same position, so it earns more fees. Lenders supply the tokens and earn interest. Health above 1 is safe; under 1, anyone can liquidate the position.

## What you can do

- **Trade**: open a leveraged position, add or remove margin, set leverage, switch a debt to the other token, repay, close.
- **Earn**: collect or compound swap fees, claim FABLES on a Fables position.
- **Lend**: supply and withdraw tokens.
- **Liquidate**: repay an unhealthy position's debt for part of its liquidity, with no capital.
- **Read**: markets and rates, pair prices and risk settings, live positions, an account's deposits, history from the indexer.

## Setup

```ts
import { createPublicClient, http } from "viem";
import { robinhood } from "viem/chains";
import { createTriptychClient } from "@triptych-fi/sdk";

const publicClient = createPublicClient({ chain: robinhood, transport: http(process.env.RPC_URL) });
const triptych = createTriptychClient({ publicClient }); // add `wallet` to send
```

Install with `npm install @triptych-fi/sdk viem`. Until the package is on npm, build it from https://github.com/triptych-fi/sdk.

## How an action works

Each action is an **intent**, a method of the client: `openPosition`, `closePosition`, `addMargin`, `removeMargin`, `repay`, `setLeverage`, `switchDebt`, `collectFees`, `compound`, `claimRewards`, `collectLeftoverFees`, `liquidate`, `supply`, `withdraw`. Preparing one reads the chain and signs nothing. It returns:

- `preview`: what will happen (size, debt, health, liquidation prices), computed with the contracts' own math.
- `warnings`: `{ code, message }[]`. The intent is still prepared.
- `approvals`: approvals still missing.
- `execute()`: sends the approvals, then the action, and returns the receipt. `send()` sends the action alone.

As model tools: `intentTools` (name, description, JSON schema for each intent), `prepareIntent(triptych, name, input)` and `preparedToJson(prepared)`. Sending stays with the code that holds the key.

## Trading a user's account

Never ask for a private key. The user creates an agent key in the Triptych app (**Settings**, then **Agents**) and gives you one line starting with `trp1:`. Store it as a secret and never log it.

```ts
import { createSessionWallet } from "@triptych-fi/sdk/session"; // needs @zerodev/sdk, @zerodev/permissions, tslib

const wallet = await createSessionWallet({ publicClient, session: process.env.TRIPTYCH_SESSION! });
const triptych = createTriptychClient({ publicClient, wallet });
```

The key trades the user's smart account and can't send funds out. It pays its own gas from `wallet.gasAddress`: on `INSUFFICIENT_GAS`, ask the user to send a little ETH there. Swaps must pass `via: "router"`.

## Rules

1. Read `warnings` before sending. Never send with `WOULD_REVERT`.
2. Before a leveraged open or a leverage change, show the user the preview's health and liquidation prices.
3. Amounts are bigints in the token's smallest units. Read `decimals` from `triptych.markets()` before converting.
4. A prepared intent is a snapshot: prepare again if a minute passed or the price moved.
5. Match errors on `TriptychError.code`. Stop on `SESSION_EXPIRED` or `SESSION_REVOKED`, and don't retry `SESSION_REFUSED`.
6. Stock tokens have no fresh price outside market hours (`UNPRICED`): only closing works then.
7. Leverage can lose the whole deposit. Never present rates or APRs as promises.

## Reference

- The SDK on one page, with every argument, unit and error code: https://github.com/triptych-fi/sdk/blob/main/ts-sdk/client/llms.txt
- These docs: https://docs.triptych.fi/llms.txt
