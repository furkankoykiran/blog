---
title: "Solidity Security and Gas Optimization: A Practical Guide"
description: "Reentrancy, access control, proxy pitfalls, oracle manipulation and gas optimization in Solidity 0.8 with OpenZeppelin 5, plus Foundry tests and a checklist."
date: 2024-03-15T12:00:00+03:00
lastmod: 2026-12-30T06:10:00+03:00
slug: "solidity-security-gas-optimization"
postType: guide
tags: ["web3", "ethereum", "security", "testing", "performance"]
categories: ["Web3"]
coverAlt: "EVM execution diagram illustrating Solidity smart contract security and gas costs"
draft: false
---

Secure a contract before you optimize it. Put state updates before external calls, give roles to separate keys, treat outside prices and signatures as hostile, then measure gas instead of guessing. These are the checks I run before deploying a contract. Every example below was compiled and tested on 2026-12-30 with Solidity 0.8.39, OpenZeppelin Contracts 5.6.1, Foundry 1.11.0 and forge-std 1.18.0.

## Reentrancy: update state before the call

When a contract sends ETH, it pauses and lets the receiver run code. A receiver contract can call `withdraw()` again before the first call finishes. If the balance is still set, the vault pays twice.

```solidity {title="src/Vaults.sol"}
contract VulnerableVault {
    mapping(address => uint256) public balances;

    function deposit() external payable {
        balances[msg.sender] += msg.value;
    }

    function withdraw() external {
        uint256 amount = balances[msg.sender];
        require(amount > 0, "nothing to withdraw");

        // Bug: ETH goes out before the balance is cleared
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "transfer failed");

        balances[msg.sender] = 0;
    }
}
```

The fix is Checks-Effects-Interactions: check, update the balance, then send ETH. OpenZeppelin's `ReentrancyGuard` adds a lock with `nonReentrant` as a second layer.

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

![The Reentrancy section of the Solidity docs: a Checks-Effects-Interactions example that zeroes the balance before transferring, with its explanation](img/solidity-docs-checks-effects-interactions.webp "The Solidity 0.8.28 docs use the same Checks-Effects-Interactions order.")

On Cancun chains, `ReentrancyGuardTransient` keeps the lock in transient storage (EIP-1153) and costs less. Check that your target chain supports it. The [Solidity security docs](https://docs.soliditylang.org/en/stable/security-considerations.html#reentrancy) and [OpenZeppelin guards](https://docs.openzeppelin.com/contracts/5.x/api/utils#ReentrancyGuard) explain both.

A Foundry test with an attacker contract proves both sides. The attacker deposits 1 ETH, then re-enters while the vault still holds money:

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

    function testFuzz_DepositThenWithdraw(uint96 amount) public {
        vm.assume(amount > 0);
        SafeVault vault = new SafeVault();
        address user = makeAddr("user");
        vm.deal(user, amount);

        vm.startPrank(user);
        vault.deposit{value: amount}();
        vault.withdraw();
        vm.stopPrank();

        assertEq(user.balance, amount);
        assertEq(vault.balances(user), 0);
    }
}
```

In the test, `forge test` printed:

```text
Ran 2 test suites in 1.29s (2.56s CPU time): 6 tests passed, 0 failed, 0 skipped
```

The first test drains the vulnerable vault. The second reverts and leaves its 10 ETH inside. The fuzz test also passes on 256 random deposit and withdraw amounts.

ETH transfers are not the only entry point. ERC-777 hooks, `onERC721Received` triggered by `safeTransferFrom`, and read-only reentrancy (another contract reading your view functions while your state is half updated) belong to the same family.


## Access control: give each action its own role

`onlyOwner` is fine for a toy contract, but one stolen key then owns everything. Split permissions instead. Give minting to a hot wallet, pausing to a fast responder, and admin to a multisig such as Safe.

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

Two OpenZeppelin 5 changes break old tutorials: `Pausable` moved from `security/` to `utils/`, and ERC-20 balances change through `_update`, not `_beforeTokenTransfer`. The role and pause test passed in the same run.

## Arithmetic, randomness, signatures and proxies

Solidity 0.8 reverts on overflow and underflow. Use `unchecked` only where overflow is impossible, and use `SafeCast` when narrowing types. `block.timestamp` and `blockhash` are not safe randomness; use Chainlink VRF or commit-reveal for payouts.

Contracts that accept off-chain signatures need a nonce, chain ID and contract address inside the signed payload. EIP-712 and OpenZeppelin's `EIP712` and `Nonces` helpers cover the standard parts. For upgrades, use UUPS or Transparent proxies, call `_disableInitializers()` in the implementation constructor, and validate storage layout before every upgrade. The Ronin bridge hack still reminds us that sound signature code fails when 5 of 9 keys are stolen.

## Outside prices: assume the pool can move

Never value collateral from a pool's spot reserves. A flash loan can move that price inside one transaction before your contract reads it. Use Chainlink feeds with an `updatedAt` staleness check, a Uniswap v3 TWAP, and more than one source when the amount matters. The [flash loan post](/en/posts/flash-loan-arbitrage-bot-python/) shows the attack side; [Chainlink data feeds](https://docs.chain.link/data-feeds) list the feed interface.

## Gas: measure, then remove storage work

Every EVM opcode costs gas. The user pays gas used multiplied by gas price, so your code controls only the first part. [evm.codes](https://www.evm.codes/) lists opcode costs. The ones that matter most here:

| Opcode | What it does | Gas |
|---|---|---|
| `ADD`, `SUB` | Arithmetic | 3 |
| `MUL`, `DIV` | Arithmetic | 5 |
| `MLOAD`, `MSTORE` | Memory read and write | 3, plus memory expansion |
| `KECCAK256` | Hash | 30 + 6 per 32-byte word |
| `SLOAD` | Storage read | 2,100 cold, 100 warm |
| `SSTORE` | Storage write | 20,000 zero to non-zero, 2,900 non-zero to another value, +2,100 if cold |
| `LOG1` | Event with one topic | 750 + 8 per data byte |

Arithmetic is cheap, memory is cheap until it grows, and storage is by far the most expensive part. Measure before optimizing: `forge test --gas-report` gives per-function numbers, `forge snapshot` records per-test gas, and `forge snapshot --diff` shows what a change saved. The test gas report showed `SafeVault.withdraw` at 39,047 gas on average and `Fees.FEE_BPS()` at 325 gas.

![Out of gas rolls back state and spends all gas; REVERT rolls back and refunds unused gas; success keeps state and refunds the rest](img/out-of-gas-vs-revert.webp "Out of gas burns everything; REVERT refunds what is left.")

```solidity
contract Fees {
    uint256 public constant FEE_BPS = 30;   // baked into bytecode
    address public immutable treasury;      // written once in the constructor

    constructor(address treasury_) {
        treasury = treasury_;
    }
}
```

Pack small struct fields only when they are read together. Take unchanged arrays and structs as `calldata`. Replace long `require` strings with custom errors; [since Solidity 0.8.27](https://docs.soliditylang.org/en/stable/control-structures.html#revert-statement), `require(cond, CustomError())` also works. Since 0.8.22 the compiler already skips overflow checks on simple loop counters. Cache storage reads in a local variable and write once:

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

In the test, `grant` wrote two credits and returned `totalCredits = 12`; the gas report showed 91,900 gas for that call. Never loop over an array that can grow without limit; a Merkle claim or pull withdrawal scales better. See the [Foundry gas tracking docs](https://book.getfoundry.sh/forge/gas-tracking) for more.

### Leave assembly for last

Inline assembly (Yul) skips checks the compiler would add, and nothing puts them back. The `extcodesize` "is this a contract?" check is the classic case: during a constructor it returns zero, so the check can be bypassed. That is why OpenZeppelin removed `Address.isContract` in version 5. Only reach for assembly on a measured hot path, with tests already in place.

## Checklist before mainnet

1. Run Foundry unit, fuzz and invariant tests for core properties, such as "sum of balances equals the vault balance".
2. Run [Slither](https://github.com/crytic/slither) and fix or document every high and medium finding.
3. Test on a mainnet fork for contracts that call Uniswap, Aave or another live protocol.
4. Deploy to Sepolia or Hoodi. Goerli is gone. Keep a multisig with `pause` power and a written incident plan.
5. Get an independent audit before holding user funds. An audit lowers risk, it does not prove safety.

Next, see these patterns in an [ERC721A allowlist contract](/en/posts/nft-minting-ethereum-guide/) and call them from Python with [web3.py](/en/posts/web3py-ethereum-interaction/). For a test setup, read the [Hardhat and ethers guide](/en/posts/smart-contract-testing-hardhat-ethers/). Official references: [Solidity docs](https://docs.soliditylang.org/en/stable/), [OpenZeppelin Contracts 5](https://docs.openzeppelin.com/contracts/5.x/), [Foundry book](https://book.getfoundry.sh/).
