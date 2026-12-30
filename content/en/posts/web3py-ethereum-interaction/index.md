---
title: "Send Ethereum Transactions and Read Events with web3.py 8"
description: "web3.py 8.0.0 on Python 3.12: connect a provider, send an EIP-1559 transaction, read an ERC-20 and fetch logs, tested on a local Anvil chain."
date: 2024-05-30T12:00:00+03:00
lastmod: 2026-12-30T06:25:00+03:00
slug: "web3py-ethereum-interaction"
postType: guide
tags: ["web3", "ethereum", "python", "asyncio"]
categories: ["Web3"]
coverAlt: "Diagram of a Python program talking to an Ethereum node over JSON-RPC"
draft: false
---

Use web3.py 8 to talk to Ethereum: create a provider, sign EIP-1559 transactions with your own key, call ERC-20 view functions and read Transfer logs in block chunks. Every snippet below was run on 2026-12-30 with web3.py 8.0.0 on Python 3.12.3 against a local Anvil 1.11.0 chain with chain ID 31337. For a public network, test on Sepolia first.

```bash
pip install "web3==8.0.0"
```

web3.py 8.0.0 needs Python 3.10 or newer. Keep the key in an environment variable, add `.env` to `.gitignore`, and never use a test key in a real wallet. Read the [web3.py documentation](https://web3py.readthedocs.io/en/stable/) and the [v8.0.0 release notes](https://github.com/ethereum/web3.py/releases/tag/v8.0.0) before upgrading an older bot.

## Pick a provider before you write code

web3.py talks JSON-RPC to a node, and the provider picks HTTP, WebSocket or IPC. HTTP is enough for scripts that read balances, call view functions and send transactions. WebSocket fits subscriptions to new blocks. A local node over IPC has the lowest latency. Public endpoints are fine for tests but rate-limit heavy use; a long-running bot needs its own node or a provider key.

![web3.py, ethers, viem and web3j all reach Geth, Reth or a hosted provider through the same JSON-RPC interface over HTTP, WebSocket or IPC](img/json-rpc-clients.webp "Every client library speaks the same JSON-RPC to the node.")

```python {title="connect.py"}
import os
from web3 import Web3

w3 = Web3(Web3.HTTPProvider(
    os.environ["RPC_URL"],
    request_kwargs={"timeout": 15},
))

print("connect:", w3.is_connected(), w3.eth.chain_id, w3.eth.block_number)

account = "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266"
print("balance:", account, w3.from_wei(w3.eth.get_balance(account), "ether"))
```

Against the local Anvil chain, with `RPC_URL=http://127.0.0.1:18545`:

```text
connect: True 31337 0
balance: 0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266 10000
```

The mainnet screenshot below shows the same fields from a web3.py 7.16 run; the output shape is unchanged in 8.0.0.

![Output of a mainnet run with web3.py 7.16: connection status, chain ID 1 and block number 26257984, then the ETH balance](img/connect-py-output.webp "A mainnet run with web3.py 7.16 printed connection status, chain ID, block number and balance.")

## Send ETH with an EIP-1559 transaction

EIP-1559 replaced `gasPrice` with two fields: `maxPriorityFeePerGas` is the tip, and `maxFeePerGas` is your cap. You pay the base fee plus the tip, and the unused cap stays with you. Sign locally with your own key, read the key from an environment variable, and use a wallet that holds only what the bot needs.

```python {title="send_eth.py"}
import os
from eth_account import Account
from web3 import Web3

w3 = Web3(Web3.HTTPProvider(os.environ["RPC_URL"], request_kwargs={"timeout": 15}))
account = Account.from_key(os.environ["PRIVATE_KEY"])


def build_transfer(w3: Web3, account, to: str, amount_eth: float) -> dict:
    latest = w3.eth.get_block("latest")
    priority = w3.eth.max_priority_fee
    tx = {
        "type": 2,
        "chainId": w3.eth.chain_id,
        "nonce": w3.eth.get_transaction_count(account.address, "pending"),
        "to": Web3.to_checksum_address(to),
        "value": Web3.to_wei(amount_eth, "ether"),
        "maxPriorityFeePerGas": priority,
        "maxFeePerGas": 2 * latest["baseFeePerGas"] + priority,
    }
    tx["gas"] = w3.eth.estimate_gas({**tx, "from": account.address})
    return tx


tx = build_transfer(w3, account, "0x70997970C51812dc3A010C7d01b50e0d17dc79C8", 0.001)
signed = account.sign_transaction(tx)
tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
print("tx:", receipt["status"], receipt["blockNumber"], "gasUsed", receipt["gasUsed"])
```

The local run printed:

```text
tx: 1 1 gasUsed 21000
```

`2 * baseFee + priority` is a common cap that survives a few full blocks. Ask `estimate_gas` instead of hardcoding 21000. Read the nonce with `"pending"` so your own queued transactions count; a bot sending transactions in parallel from one wallet must track nonces itself. In v8 the signed payload is still `signed.raw_transaction`. A receipt with `status` 0 was mined but reverted, and its gas is still spent. The Anvil key in the test is a public test key; never send real funds to it.

## Read many balances with AsyncWeb3

Most bots read dozens of addresses or pools at once. Synchronous requests run one after another. `AsyncWeb3` sends them together, and `asyncio.gather` collects the results:

```python {title="async_balances.py"}
import asyncio
from web3 import AsyncWeb3

RPC = "http://127.0.0.1:18545"
ADDRESSES = [
    "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266",
    "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
]


async def main() -> None:
    w3 = AsyncWeb3(AsyncWeb3.AsyncHTTPProvider(RPC))
    balances = await asyncio.gather(*(w3.eth.get_balance(a) for a in ADDRESSES))
    for address, wei in zip(ADDRESSES, balances):
        print("async:", address, w3.from_wei(wei, "ether"))


asyncio.run(main())
```

On a fresh chain, both addresses printed `10000` in the test run. The speedup comes from overlapping network waits. Cap concurrency with an `asyncio.Semaphore` so you stay under your provider's requests-per-second limit. I cover the asyncio side in the [asyncio concurrency post](/en/posts/python-asyncio-concurrent-processing/).

## Listen for new blocks over WebSocket

HTTP covers scripts that send and read. A live bot usually needs new blocks as they arrive, and `WebSocketProvider` pushes them. In v8 the provider is async only and built around `subscribe`:

```python {title="new_heads.py"}
import asyncio
from web3 import AsyncWeb3, WebSocketProvider

async def main() -> None:
    async with AsyncWeb3(WebSocketProvider("wss://ethereum-rpc.publicnode.com")) as w3:
        subscription_id = await w3.eth.subscribe("newHeads")
        async for message in w3.socket.process_subscriptions():
            header = message["result"]
            print("new block:", header["number"])

asyncio.run(main())
```

`async with` closes the connection when the block exits. Long-lived WebSocket connections drop; web3.py has a reconnect pattern, `async for w3 in AsyncWeb3(WebSocketProvider(url)):`, which opens a fresh connection every time. It does not backfill blocks missed while disconnected. In a live bot, store the last processed block and read the gap over HTTP after reconnecting.

## Read an ERC-20 contract

A contract call needs its address and only the ABI entries you use: `balanceOf`, `decimals`, `symbol` and the `Transfer` event. `.call()` reads state and costs nothing.

```python {title="erc20.py"}
from web3 import Web3

ERC20_ABI = [
    {"name": "balanceOf", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "owner", "type": "address"}],
     "outputs": [{"name": "", "type": "uint256"}]},
    {"name": "decimals", "type": "function", "stateMutability": "view",
     "inputs": [], "outputs": [{"name": "", "type": "uint8"}]},
    {"name": "symbol", "type": "function", "stateMutability": "view",
     "inputs": [], "outputs": [{"name": "", "type": "string"}]},
    {"name": "Transfer", "type": "event", "anonymous": False, "inputs": [
        {"name": "from", "type": "address", "indexed": True},
        {"name": "to", "type": "address", "indexed": True},
        {"name": "value", "type": "uint256", "indexed": False}]},
]

w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:18545"))
TOKEN = Web3.to_checksum_address("0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512")
OWNER = Web3.to_checksum_address("0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266")
token = w3.eth.contract(address=TOKEN, abi=ERC20_ABI)

decimals = token.functions.decimals().call()
raw = token.functions.balanceOf(OWNER).call()
print("token:", token.functions.symbol().call(), decimals, raw / 10**decimals)
```

Right after deployment, the deployer held the supply, so it printed:

```text
token: USDC 6 1000000.0
```

Normalize every address with `to_checksum_address`; web3.py rejects a bad checksum, which catches copy-paste errors. Read `decimals` from the contract, because USDC uses 6 and most ERC-20s use 18. To change state, call `.build_transaction({...})` and sign it like the transfer above. The [contracts documentation](https://web3py.readthedocs.io/en/stable/web3.contract.html) lists the rest.

## Read Transfer logs in block chunks

Logs are the cheapest way to read history. In v8 the range arguments are snake_case: `from_block` and `to_block`. Providers cap the block range and the number of returned logs, so read in chunks.

```python
def get_logs_chunked(event, start: int, end: int, step: int = 2_000):
    for frm in range(start, end + 1, step):
        to = min(frm + step - 1, end)
        yield from event.get_logs(from_block=frm, to_block=to)


latest = w3.eth.block_number
logs = list(get_logs_chunked(token.events.Transfer(), 0, latest))
print("logs:", len(logs), [(log["args"]["from"][:6], log["args"]["to"][:6], log["args"]["value"]) for log in logs])
```

The local run returned two events: the deploy mint and a 25 USDC transfer:

```text
logs: 2 [('0x0000', '0xf39F', 1000000000000), ('0xf39F', '0x7099', 25000000)]
```

For millions of blocks, write logs to a database in a small indexer. I show that setup in the [blockchain data analysis post](/en/posts/blockchain-data-analysis-python-tools/).

## PoA chains and errors

Some chains, such as Polygon PoS and BNB Smart Chain, put more than 32 bytes in a block's `extraData`. web3.py raises `ExtraDataLengthError` unless you inject `ExtraDataToPOAMiddleware` from `web3.middleware`; the old v6 `geth_poa_middleware` name is gone. Check the [middleware documentation](https://web3py.readthedocs.io/en/stable/middleware.html) before connecting to a PoA chain.

To let the middleware sign for you, inject `SignAndSendRawMiddlewareBuilder.build(account)` at layer 0 and call `send_transaction`:

```python
from web3.middleware import SignAndSendRawMiddlewareBuilder

w3.middleware_onion.inject(SignAndSendRawMiddlewareBuilder.build(account), layer=0)
w3.eth.default_account = account.address
tx_hash = w3.eth.send_transaction(
    {
        "from": account.address,
        "to": "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
        "value": Web3.to_wei(0.001, "ether"),
    }
)
```

The explicit form above is easier to follow for a single transfer and for tracking nonces yourself. For send errors, catch `ContractLogicError`, `Web3RPCError` and `TimeExhausted` from `web3.exceptions`. `TimeExhausted` means you stopped waiting, not that the transaction failed; it may still be mined. See the [exceptions documentation](https://github.com/ethereum/web3.py/blob/v8.0.0/web3/exceptions.py).

```python
from web3.exceptions import ContractLogicError, TimeExhausted, Web3RPCError

try:
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
except ContractLogicError as e:
    print("contract reverted:", e)
except Web3RPCError as e:
    print("RPC error:", e)
except TimeExhausted:
    print("not mined within 3 minutes")
```

## A local chain for practice

These runs used Anvil 1.11.0. It starts a funded local chain with no real funds at risk:

```bash
anvil --port 18545 --chain-id 31337
```

Point `RPC_URL` at `http://127.0.0.1:18545`, then stop Anvil with Ctrl-C when you finish. See the [Anvil documentation](https://getfoundry.sh/anvil/) for forking mainnet or changing accounts. To build a real bot from these pieces, read the [flash loan arbitrage post](/en/posts/flash-loan-arbitrage-bot-python/).
