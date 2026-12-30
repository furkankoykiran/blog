---
title: "web3.py 8 ile Ethereum İşlemi Gönderme ve Event Okuma"
description: "Python 3.12 üzerinde web3.py 8.0.0: provider bağlantısı, EIP-1559 işlem gönderme, ERC-20 okuma ve logları parça parça çekme; yerel Anvil ile çalıştırıldı."
date: 2024-05-30T12:00:00+03:00
lastmod: 2026-12-30T06:25:00+03:00
slug: "web3py-ethereum-blockchain-etkilesimi"
postType: guide
tags: ["web3", "ethereum", "python", "asyncio"]
categories: ["Web3"]
coverAlt: "Python programının JSON-RPC üzerinden Ethereum düğümüyle konuştuğu şema"
draft: false
---

Ethereum ile web3.py 8 kullanmak için bir provider oluştur, EIP-1559 işlemini kendi anahtarınla imzala, ERC-20 view fonksiyonlarını çağır ve Transfer loglarını blok aralıklarına bölerek oku. Aşağıdaki kodların hepsini 2026-12-30'da web3.py 8.0.0 ve Python 3.12.3 ile, zincir kimliği 31337 olan yerel Anvil 1.11.0 zincirinde çalıştırdım. Halka açık bir ağ için önce Sepolia'da dene.

```bash
pip install "web3==8.0.0"
```

web3.py 8.0.0, Python 3.10 ve üstünü istiyor. Anahtarı ortam değişkeninden oku, `.env` dosyasını `.gitignore` içine ekle ve gerçek cüzdanda test anahtarı kullanma. Eski bir botu yükseltmeden önce [web3.py dokümanlarına](https://web3py.readthedocs.io/en/stable/) ve [v8.0.0 sürüm notlarına](https://github.com/ethereum/web3.py/releases/tag/v8.0.0) bak.

## Kod yazmadan önce provider seç

web3.py bir düğümle JSON-RPC konuşur; HTTP, WebSocket ya da IPC taşımasını provider belirler. Bakiye okumak, view fonksiyonu çağırmak ve işlem göndermek için HTTP yeterli. Yeni blok abonelikleri için WebSocket uygun. Aynı makinedeki düğümü IPC ile kullanmak en düşük gecikmeyi verir. Halka açık adresler denemeye yarar ama yoğun kullanımda hız sınırına takılır; uzun süre çalışan bot için kendi düğümün ya da sağlayıcı anahtarı gerekir.

![web3.py, ethers, viem ve web3j aynı JSON-RPC arayüzüyle (HTTP, WebSocket ya da IPC) Geth, Reth ya da bir sağlayıcıya bağlanıyor](img/json-rpc-clients.webp "Bütün istemci kütüphaneleri düğümle aynı JSON-RPC dilini konuşur.")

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

Yerel Anvil zincirimde `RPC_URL=http://127.0.0.1:18545` ile çıktı şöyle oldu:

```text
connect: True 31337 0
balance: 0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266 10000
```

Aşağıdaki mainnet ekran görüntüsü aynı alanları web3.py 7.16 çalıştırmasında gösteriyor; çıktı biçimi 8.0.0'da değişmedi.

![web3.py 7.16 ile mainnet çalıştırmasının çıktısı: bağlantı durumu, zincir kimliği 1 ve 26257984 blok numarası, ardından ETH bakiyesi](img/connect-py-output.webp "web3.py 7.16 ile mainnet çalıştırması bağlantı durumu, zincir kimliği, blok numarası ve bakiyeyi yazdırdı.")

## EIP-1559 işlemiyle ETH gönder

EIP-1559, `gasPrice` yerine iki alan getirdi: `maxPriorityFeePerGas` bahşiştir, `maxFeePerGas` ise üst sınırdır. Base fee artı bahşiş ödenir, üst sınırın kullanılmayan kısmı sende kalır. İşlemi kendi anahtarınla yerelde imzala, anahtarı ortam değişkeninden oku ve botun cüzdanında sadece ihtiyacı kadar bakiye tut.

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

Yerel çalıştırmam şunu yazdırdı:

```text
tx: 1 1 gasUsed 21000
```

`2 * baseFee + priority` birkaç dolu blokta bile takılmayan yaygın bir üst sınırdır. Gas'ı sabit 21000 yazmak yerine `estimate_gas` ile sor. Nonce'u `"pending"` ile oku ki kuyruktaki kendi işlemlerin de sayılsın; tek cüzdandan paralel işlem gönderen bot nonce'u kendisi takip etmeli. v8'de imzalı yük yine `signed.raw_transaction`. `status` değeri 0 olan receipt işlemin bloğa girdiğini ama revert ettiğini gösterir, gas yine harcanır. Kullandığım Anvil anahtarı herkese açık bir test anahtarı; ona asla gerçek para gönderme.

## AsyncWeb3 ile çok sayıda bakiye oku

Botların çoğu aynı anda onlarca adresin ya da havuzun durumunu okur. Senkron istekler sırayla gider. `AsyncWeb3` hepsini birlikte gönderir, `asyncio.gather` sonuçları toplar:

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

Temiz zincirde iki adres de benim çalıştırmamda `10000` yazdırdı. Kazanç tamamen ağ beklemesinin örtüşmesinden gelir. Sağlayıcının saniye başına istek sınırını aşmamak için eşzamanlılığı bir `asyncio.Semaphore` ile sınırla. asyncio tarafını [asyncio ile paralel işlem yazısında](/posts/python-asyncio-paralel-islem/) anlattım.

## Bir ERC-20 kontratını oku

Kontrat çağrısı için adres ve kullandığın ABI girdileri yeterli: `balanceOf`, `decimals`, `symbol` ve `Transfer` event'i. `.call()` durumu okur ve ücretsizdir.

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

Deploy'dan hemen sonra arz deploy eden hesaptaydı ve çıktı şöyleydi:

```text
token: USDC 6 1000000.0
```

Her adresi `to_checksum_address` ile normalize et; web3.py yanlış checksum'ı reddeder ve bu kopyala-yapıştır hatasını yakalar. `decimals` değerini kontrattan oku, çünkü USDC 6, çoğu ERC-20 ise 18 ondalık kullanır. Durum değiştirmek için `.build_transaction({...})` çağırıp yukarıdaki transfer gibi imzala. Gerisini [kontrat dokümanları](https://web3py.readthedocs.io/en/stable/web3.contract.html) listeliyor.

## Transfer loglarını blok aralıklarına bölerek oku

Geçmişi okumanın en ucuz yolu loglardır. v8'de aralık argümanları snake_case: `from_block` ve `to_block`. Sağlayıcılar blok aralığını ve dönen log sayısını sınırlar, bu yüzden parça parça oku.

```python
def get_logs_chunked(event, start: int, end: int, step: int = 2_000):
    for frm in range(start, end + 1, step):
        to = min(frm + step - 1, end)
        yield from event.get_logs(from_block=frm, to_block=to)


latest = w3.eth.block_number
logs = list(get_logs_chunked(token.events.Transfer(), 0, latest))
print("logs:", len(logs), [(log["args"]["from"][:6], log["args"]["to"][:6], log["args"]["value"]) for log in logs])
```

Yerel çalıştırmam iki event döndürdü: deploy sırasındaki mint ve 25 USDC'lik transfer.

```text
logs: 2 [('0x0000', '0xf39F', 1000000000000), ('0xf39F', '0x7099', 25000000)]
```

Milyonlarca blok için logları veritabanına yazan küçük bir indexer kur. Bu kurulumu [blockchain veri analizi yazısında](/posts/blockchain-veri-analizi-python-araclari/) gösterdim.

## PoA ağları ve hatalar

Polygon PoS, BNB Smart Chain gibi zincirler blok başlığındaki `extraData` alanına 32 byte'tan fazla veri koyar. web3.py, `web3.middleware` içinden `ExtraDataToPOAMiddleware` eklemezsen `ExtraDataLengthError` fırlatır; v6'daki `geth_poa_middleware` adı artık yok. PoA zincirine bağlanmadan önce [middleware dokümanına](https://web3py.readthedocs.io/en/stable/middleware.html) bak.

Gönderme hatalarında `web3.exceptions` içinden `ContractLogicError`, `Web3RPCError` ve `TimeExhausted` yakala. `TimeExhausted` işlemin başarısız olduğu anlamına gelmez, sadece beklemeyi bıraktığını gösterir; işlem hâlâ madenciliğe alınabilir. [İstisna dokümanlarına](https://github.com/ethereum/web3.py/blob/v8.0.0/web3/exceptions.py) bak.

## Denemek için yerel zincir

Bu çalıştırmalarda Anvil 1.11.0 kullandım. Gerçek para riski olmadan, bakiyeli bir yerel zincir başlatır:

```bash
anvil --port 18545 --chain-id 31337
```

`RPC_URL` değerini `http://127.0.0.1:18545` yap, işin bitince Anvil'i Ctrl-C ile durdur. Mainnet fork'u ya da hesapları değiştirmek için [Anvil dokümanına](https://getfoundry.sh/anvil/) bak. Bu parçalardan gerçek bir bot kurmak için [flash loan arbitraj yazısını](/posts/building-flash-loan-arbitrage-bot/) oku.
