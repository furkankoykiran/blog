---
title: "Solidity Güvenliği ve Gas Optimizasyonu Kontrol Listesi"
description: "Solidity 0.8.39 güvenlik kontrol listesi: reentrancy, erişim kontrolü, proxy, oracle ve gas maliyeti; Foundry 1.11 ile çalıştırdığım testler."
date: 2024-03-15T12:00:00+03:00
lastmod: 2026-12-30T06:10:00+03:00
slug: "ethereum-smart-contract-security-best-practices"
postType: guide
tags: ["web3", "ethereum", "security", "testing", "performance"]
categories: ["Web3"]
aliases: ["/posts/gas-optimization-techniques-solidity/"]
coverAlt: "Solidity akıllı kontrat güvenliği ve gas maliyetlerini gösteren EVM yürütme şeması"
draft: false
---

Önce kontratı güvenli hale getir, sonra gas optimizasyonuna bak. Dış çağrıdan önce durumu güncelle, rolleri ayrı anahtarlara ver, dışarıdan gelen fiyat ve imzalara saldırgan gözüyle bak, gas'ı da tahmin etmek yerine ölç. Ben deploy öncesi bu kontrolleri yapıyorum. Aşağıdaki örneklerin hepsini 2026-12-30'da Solidity 0.8.39, OpenZeppelin Contracts 5.6.1, Foundry 1.11.0 ve forge-std 1.18.0 ile derleyip test ettim.

## Reentrancy: dış çağrıdan önce durumu güncelle

Kontrat ETH gönderirken duraklar ve alıcıya kod çalıştırma şansı verir. Alıcı bir kontratsa ilk çağrı bitmeden `withdraw()` fonksiyonunu yeniden çağırabilir. Bakiye hâlâ duruyorsa kasa aynı parayı ikinci kez öder.

```solidity {title="src/Vaults.sol"}
contract VulnerableVault {
    mapping(address => uint256) public balances;

    function deposit() external payable {
        balances[msg.sender] += msg.value;
    }

    function withdraw() external {
        uint256 amount = balances[msg.sender];
        require(amount > 0, "nothing to withdraw");

        // Hata: bakiye sıfırlanmadan ETH gidiyor
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "transfer failed");

        balances[msg.sender] = 0;
    }
}
```

Çözüm Checks-Effects-Interactions sırası: kontrol et, bakiyeyi güncelle, sonra ETH gönder. OpenZeppelin'in `ReentrancyGuard` sınıfı `nonReentrant` ile ikinci bir kilit ekler.

```solidity
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

contract SafeVault is ReentrancyGuard {
    mapping(address => uint256) public balances;

    error NothingToWithdraw();
    error TransferFailed();

    function deposit() external payable {
        balances[msg.sender] += msg.value;
    }

    function withdraw() external nonReentrant {
        uint256 amount = balances[msg.sender];
        if (amount == 0) revert NothingToWithdraw();   // Checks

        balances[msg.sender] = 0;                       // Effects

        (bool ok, ) = msg.sender.call{value: amount}(""); // Interactions
        if (!ok) revert TransferFailed();
    }
}
```

![Solidity dokümantasyonunun Reentrancy bölümü: bakiyeyi transferden önce sıfırlayan Checks-Effects-Interactions örneği ve açıklaması](img/solidity-docs-checks-effects-interactions.webp "Solidity 0.8.28 dokümantasyonu da aynı Checks-Effects-Interactions sırasını kullanıyor.")

Cancun sonrası ağlarda `ReentrancyGuardTransient` kilidi transient storage'da (EIP-1153) tutar ve daha az gas harcar. Kullanmadan önce hedef ağın bunu desteklediğini kontrol et. [Solidity güvenlik dokümanı](https://docs.soliditylang.org/en/stable/security-considerations.html#reentrancy) ve [OpenZeppelin guard'ları](https://docs.openzeppelin.com/contracts/5.x/api/utils#ReentrancyGuard) iki yaklaşımı da anlatıyor.

Foundry testi saldırgan bir kontratla iki tarafı da kanıtlar. Saldırgan 1 ETH yatırır, kasa hâlâ para tutarken yeniden girer:

```solidity {title="test/Reentrancy.t.sol"}
import {Test} from "forge-std/Test.sol";
import {VulnerableVault, SafeVault} from "../src/Vaults.sol";

interface IVault {
    function deposit() external payable;
    function withdraw() external;
}

contract Attacker {
    IVault public immutable vault;

    constructor(IVault vault_) {
        vault = vault_;
    }

    function attack() external payable {
        vault.deposit{value: msg.value}();
        vault.withdraw();
    }

    receive() external payable {
        if (address(vault).balance >= 1 ether) {
            vault.withdraw();
        }
    }
}

contract ReentrancyTest is Test {
    function _fund(IVault vault) internal {
        address victim = makeAddr("victim");
        vm.deal(victim, 10 ether);
        vm.prank(victim);
        vault.deposit{value: 10 ether}();
    }

    function test_VulnerableVaultGetsDrained() public {
        VulnerableVault vault = new VulnerableVault();
        _fund(IVault(address(vault)));

        Attacker attacker = new Attacker(IVault(address(vault)));
        attacker.attack{value: 1 ether}();

        assertEq(address(vault).balance, 0);
        assertEq(address(attacker).balance, 11 ether);
    }

    function test_SafeVaultBlocksReentrancy() public {
        SafeVault vault = new SafeVault();
        _fund(IVault(address(vault)));

        Attacker attacker = new Attacker(IVault(address(vault)));
        vm.expectRevert(SafeVault.TransferFailed.selector);
        attacker.attack{value: 1 ether}();

        assertEq(address(vault).balance, 10 ether);
    }
}
```

`forge test` çıktısı şöyleydi:

```text
Ran 2 test suites in 1.29s (2.56s CPU time): 6 tests passed, 0 failed, 0 skipped
```

İlk test savunmasız kasayı boşaltıyor. İkincisi revert ediyor ve 10 ETH içeride kalıyor. Fuzz testi de 256 rastgele yatırma ve çekme tutarını geçiriyor.

## Erişim kontrolü: her işe ayrı rol ver

`onlyOwner` oyuncak bir kontrat için yeterli olabilir ama tek anahtar çalınırsa her şey onun olur. Yetkileri ayır: minting sıcak cüzdanda, pause hızlı tepki veren bir adreste, admin de Safe gibi bir multisig'te olsun.

```solidity {title="src/Checklist.sol"}
import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";

contract GameToken is ERC20, AccessControl, Pausable {
    bytes32 public constant MINTER_ROLE = keccak256("MINTER_ROLE");
    bytes32 public constant PAUSER_ROLE = keccak256("PAUSER_ROLE");

    constructor(address admin, address minter, address pauser) ERC20("Game", "GAME") {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(MINTER_ROLE, minter);
        _grantRole(PAUSER_ROLE, pauser);
    }

    function mint(address to, uint256 amount) external onlyRole(MINTER_ROLE) {
        _mint(to, amount);
    }

    function pause() external onlyRole(PAUSER_ROLE) {
        _pause();
    }

    function _update(address from, address to, uint256 value) internal override whenNotPaused {
        super._update(from, to, value);
    }
}
```

OpenZeppelin 5'te iki değişiklik eski rehberleri bozuyor: `Pausable` artık `security/` değil `utils/` altında, ERC-20 bakiyeleri de `_beforeTokenTransfer` yerine `_update` üzerinden değişiyor. Rol ve pause testim aynı çalıştırmada geçti.

## Aritmetik, rastgelelik, imza ve proxy

Solidity 0.8 taşma ve alt taşmada revert eder. `unchecked` bloğunu sadece taşma imkânsızsa kullan, tip daraltırken `SafeCast` tercih et. `block.timestamp` ile `blockhash` güvenli rastgelelik değildir; ödeme için Chainlink VRF ya da commit-reveal kullan.

Zincir dışı imza kabul eden kontratta imzalı verinin içinde nonce, chain ID ve kontrat adresi olmalı. EIP-712 ile OpenZeppelin'in `EIP712` ve `Nonces` yardımcıları standart kısmı çözer. Yükseltme için UUPS ya da Transparent proxy kullan, implementation constructor'ında `_disableInitializers()` çağır ve her yükseltmeden önce storage düzenini doğrula. Ronin köprüsü saldırısı hâlâ hatırlatıyor: 9 anahtardan 5'i çalınırsa imza kodu doğru olsa bile sistem düşer.

## Dış fiyatlar: havuzun oynayabileceğini varsay

Teminatı asla bir havuzun anlık rezervinden fiyatlama. Flash loan, kontratın okumasından önce o fiyatı tek işlem içinde hareket ettirebilir. Chainlink feed'lerini `updatedAt` bayatlık kontrolüyle, Uniswap v3 TWAP'ını ve tutar önemliyse birden fazla kaynağı kullan. Saldırı tarafını [flash loan yazısında](/posts/building-flash-loan-arbitrage-bot/) anlattım; [Chainlink data feed'leri](https://docs.chain.link/data-feeds) arayüzü listeliyor.

## Gas: önce ölç, sonra storage işini azalt

Her EVM opcode'unun bir gas maliyeti var. Kullanıcı harcanan gas ile gas fiyatının çarpımını öder; kodun sadece ilkini etkiler. Opcode maliyetleri [evm.codes](https://www.evm.codes/) üzerinde. İşe `forge test --gas-report` ile başla; benim çalıştırmamda `SafeVault.withdraw` ortalama 39.047 gas, `Fees.FEE_BPS()` ise 325 gas çıktı.

![Out of gas durumu geri alır ve tüm gas'ı harcar; REVERT geri alır ve kalanı iade eder; başarılı işlem durumu korur, kalanı iade eder](img/out-of-gas-vs-revert.webp "Out of gas bütün gas'ı yakar; REVERT kalanı iade eder.")

```solidity
contract Fees {
    uint256 public constant FEE_BPS = 30;   // bytecode'a gömülür
    address public immutable treasury;      // constructor'da bir kez yazılır

    constructor(address treasury_) {
        treasury = treasury_;
    }
}
```

Küçük struct alanlarını sadece birlikte okunuyorsa paketle. Değiştirmediğin dizi ve struct parametrelerini `calldata` al. Uzun `require` metinleri yerine custom error kullan; [Solidity 0.8.27'den beri](https://docs.soliditylang.org/en/stable/control-structures.html#revert-statement) `require(cond, CustomError())` de çalışıyor. 0.8.22'den beri derleyici basit döngü sayaçlarında taşma kontrolünü zaten atlıyor. Storage okumalarını yerel değişkende topla ve bir kere yaz:

```solidity
function grant(address[] calldata users, uint256[] calldata amounts) external {
    uint256 len = users.length;
    if (len != amounts.length) revert LengthMismatch();

    uint256 sum;
    for (uint256 i; i < len; ++i) {
        credits[users[i]] += amounts[i];
        sum += amounts[i];
    }
    totalCredits += sum;
}
```

Testimde iki kişiye kredi yazdı, `totalCredits = 12` döndü; gas raporu bu küçük çağrı için 91.900 gas gösterdi. Sınırsız büyüyebilen bir dizi üzerinde asla döngü kurma; Merkle claim ya da pull çekim daha iyi ölçeklenir. Snapshot ve farklar için [Foundry gas takip dokümanına](https://book.getfoundry.sh/forge/gas-tracking) bak.

## Mainnet öncesi kontrol listesi

1. Çekirdek özellikler için Foundry birim, fuzz ve invariant testleri çalıştır; örneğin "bakiyelerin toplamı kasa bakiyesine eşit".
2. [Slither](https://github.com/crytic/slither) çalıştır, bütün yüksek ve orta bulguları düzelt ya da gerekçesini yaz.
3. Uniswap, Aave ya da başka canlı protokol çağıran kontratları mainnet fork'unda test et.
4. Sepolia ya da Hoodi'ye deploy et. Goerli kapandı. `pause` yetkisi olan multisig'i ve yazılı olay planını hazır tut.
5. Kullanıcı parası tutmadan önce bağımsız denetim al. Denetim riski azaltır, güvenliği kanıtlamaz.

Bu desenlerin bir NFT kontratındaki halini [ERC721A allowlist yazısında](/posts/nft-minting-ethereum-complete-tutorial/) gör, Python'dan çağırmak için [web3.py rehberine](/posts/web3py-ethereum-blockchain-etkilesimi/) bak. Test kurulumu için [Hardhat ve ethers yazısını](/posts/smart-contract-testing-hardhat-ethers/) oku. Resmi kaynaklar: [Solidity dokümanları](https://docs.soliditylang.org/en/stable/), [OpenZeppelin Contracts 5](https://docs.openzeppelin.com/contracts/5.x/), [Foundry kitabı](https://book.getfoundry.sh/).
