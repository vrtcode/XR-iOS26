# iPhone XS D321AP test readiness

Run the read-only preflight from the repository root while the XS is booted
normally and paired over USB:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_test_preflight \
  --artifacts-root /path/to/xr-xs-driver-comparison \
  --output /path/to/xr-xs-driver-comparison/xs-test-preflight.json
```

It reads the live `iPhone11,2` / `18.7.12` / `22H390` identity, recomputes the
exact-file signing audit, verifies ten stock boot and peripheral IM4P inputs,
and reruns the panel/touch and SEP KEXT contracts.
Only local JSON reports are written. It never changes device mode, enters DFU,
requests a ticket, uploads a payload, or writes phone storage.

## Observed on the connected XS

The 2026-12-24 USB check identified `iPhone11,2`, board `D321AP`, iOS
`18.7.12 (22H390)`. The four offline checks passed on the pinned artifacts.
The signing audit covers seven stage reports, three modified Mach-O files,
four unchanged stock IM4P files and two unchanged D321 timing plists. The
native SEP IM4P matches the `SEP` digest in the stock XS manifest. Six more
stock D321AP files (`iBSS`, `iBEC`, `ISP`, `GFX`, `ANE`, `SIO`) were extracted
from the official `22H390` IPSW and independently matched to that manifest.
Together with DeviceTree, Multitouch, AOP and SEP, the stock boot input report
now covers ten IM4P files. The manifest marks `Multitouch` as
`Trusted=false`; its digest still matches the extracted file. None of these
checks validates an iOS 26 runtime or produces a boot candidate.

Recheck those ten files alone:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_boot_inputs \
  --artifacts-root /path/to/xr-xs-driver-comparison \
  --output /path/to/xr-xs-driver-comparison/xs-boot-inputs.json
```

The preflight reports `boot_test_ready=false` for these specific reasons:

| Gate | Current evidence |
| --- | --- |
| iOS 26 D321AP manifest | Neither inspected `23A355` donor manifest contains `iPhone11,2` or `d321ap`. |
| XS ticket and kernel authorization | No current XS IM4M or authorization for the modified Mach-O kernel was verified. |
| XS boot bundle and transport | An offline XS raw iBoot stage exists, but no personalized XS boot bundle exists; `boot_transport.py`, `ticket_fetch.py` and the installation CLI still select XR N841AP / BDID `0x0C`. |
| SEP, passcode and system seal | File hashes and metadata passed; device execution, passcode behavior and the installed system seal remain untested. |

The host has `idevice_id`, `ideviceinfo` and `irecovery` in `PATH`.
`usbliter8ctl` was not found in `PATH` or the searched local application and
workspace directories. This is a tooling observation; supplying the loader
alone does not remove the firmware and authorization gates.

## Offline XS iBoot stage

The official XS `22H390` iBSS and iBEC IM4P files have different wrappers but
extract to identical 2,192,904-byte raw payloads (SHA-256
`b87bc04a5568b76cb43bf0d2de5455bd3d296814920bfd339473fbb9cd674f17`).
The XR raw payload is a different file, so XR's patch offsets and bytes cannot
be applied directly. Static alignment and disassembly found these D321AP
sites in the XS raw payload:

| XS offset | Observed instruction or region | Offline replacement |
| --- | --- | --- |
| `0x2a170` | `cbz w0, 0x2a1a8` | Branch to `0x2a1a8` |
| `0x2c850` | `mov x0, x20` | `mov x0, 0` |
| `0x30034` | `adrp x2, 0xff000; add x2, x2, 0x3cb` | `adrp x2, 0x14d000; add x2, x2, 0x810` |
| `0x14d810` | 96 zero bytes | The XR stage's 83-byte boot argument string and 13 zero bytes |

The `0x30034` original target contains the same format string and adjacent
strings as the XR site. The proposed replacement points at the checked zero
region at `0x14d810`; the XR boot argument string is inherited, not validated
on a running XS. The builder checks the full source hash and all four original
byte ranges, then pins the output SHA-256
`85e0d244195306f8586ed6ccf7f737abe67eb61baafc5679a9269f902820396f`.
It emits two raw payloads and `xs-iboot-build.json` only:

```sh
PYTHONPATH=src /opt/homebrew/bin/python3 -m xr26_inspector.xs_iboot_build \
  --stock-dir /path/to/xs-iboot-inspection \
  --output /path/to/xs-iboot-stage
```

This is a static patch candidate, not an IM4P/IMG4 boot bundle. The stage has
no D321AP personalization, modified-kernel authorization, device execution
result or SEP/passcode observation. The preflight's `boot_test_ready=false`
remains correct.

The separate packer checks both original D321AP IM4P hashes and their iBoot
version, wraps the pinned raw stage with the original `ibss`/`ibec` types and
LZFSE compression, and extracts both results again to verify their payloads:

```sh
PYTHONPATH=src /opt/homebrew/bin/python3 -m xr26_inspector.xs_iboot_pack \
  --stage-dir /path/to/xs-iboot-stage \
  --stock-dir /path/to/xs-stock-boot-source/22H390__iPhone11,2_4_6/Firmware/dfu \
  --output /path/to/xs-iboot-packed \
  --ipsw-tool /opt/homebrew/bin/ipsw
```

With `ipsw` 3.1.703 the packed SHA-256 values are
`d645b157aa629973057e25999e2f5d6216aed2d3b6ac1a3a67e5f1817a2c208a`
for `iBSS.im4p` and
`1b1a689525d3e863c15328f1eecc8d31e43f8abb91b343cd064aed96570719fb`
for `iBEC.im4p`. These IM4P files are unsigned intermediates. Re-extraction
proves container fidelity; it does not prove that the phone will authorize or
execute them.

## Stock D321AP ticket identity

The reviewed XS `22H390` BuildManifest has one D321AP `Customer Erase Install`
identity (`CPID 0x8020`, `BDID 0x0E`) and a separate upgrade identity. The
offline selector keeps the erase identity and all 77 component records, checks
the stock and selected plist hashes, and emits no nonce or device identifier:

```sh
PYTHONPATH=src /opt/homebrew/bin/python3 -m xr26_inspector.xs_ticket_manifest \
  --source /path/to/xr-xs-driver-comparison/xs-BuildManifest.plist \
  --output /path/to/xr-xs-driver-comparison/xs-ticket-manifest
```

The selected plist SHA-256 is
`a5f46445b6fdeeeeb1407f38df433dd149c3522ea90853c25067fe246d5f21c9`.
It describes Apple's **stock iOS 18.7.12** component digests. It is an input
for a possible future TSS request, not a ticket for the modified iBoot, kernel
or iOS 26 userland. No `tsschecker` was found in the current Mac `PATH`.
The repository does include a bundled macOS `bin/tsschecker` wrapper.

`xs_ticket_fetch.py` is the separate D321AP TSS path. It checks the pinned
selected plist, requires the same XS in `usbliter8` DFU, and compares the
returned IM4M's `CHIP`, `BORD`, `ECID` and `BNCH` with that device query. It
does not use `tsschecker -s`: [upstream's save code](https://github.com/1Conan/tsschecker/blob/4d9a7875bb6c175e841fc0c16b6d0bcd040324f0/tsschecker/tsschecker.c#L1675-L1703)
puts the raw APNonce in the SHSH filename. The XS path requests a printed TSS
response without a saved blob, parses it in memory, and writes a ticket only
after validation. Its report contains a nonce hash, never the raw value.

```sh
PYTHONPATH=src /opt/homebrew/bin/python3 -m xr26_inspector.xs_ticket_fetch \
  --selected-manifest /path/to/xs-ticket-manifest/BuildManifest.selected.plist \
  --irecovery /opt/homebrew/bin/irecovery \
  --tsschecker ./bin/tsschecker \
  --output /private/path/to/xs-ticket
```

This command makes a network request to Apple and has **not** been run on the
connected XS. The current phone is in normal mode and the required
`usbliter8ctl` loader is not present. The bundled `tsschecker` 0.439.0 help
confirms `--print-tss-response`; its network and response behavior remain
untested here. A returned stock ticket would still not prove authorization of
the modified iBoot or iOS 26 runtime.

## Order of the first device boot experiment

1. Establish a board-correct XS boot-chain and signing route. Verify the
   D321AP identity, payload digests, device ticket and current nonce together.
   A stock iOS 26 XS IPSW is not among the inspected inputs; the official
   iOS 26 compatibility list starts at iPhone 11.
2. Produce an XS-specific, hash-pinned boot bundle and an XS-specific transport
   path. Keep the installation path separate until a RAM-only boot has been
   observed. Do not pass an XS to the current XR `flash --execute`, ticket fetch
   or boot commands.
3. Before any device write, verify a restorable backup and a recovery route,
   identify the serial/USB log capture path, and record the exact input hashes.
   The present preflight has not checked a backup or captured a boot log.
4. On the first RAM-only attempt, record the loader result, iBoot/kernel/SEP
   messages and whether the same device returns to stock iOS. Only then test
   panel, touch, audio and later the user-session and passcode behavior.

The machine-readable result is `xs-test-preflight.json`; the related reports
are `xs-boot-inputs.json`, `xs-signing-audit.json`,
`xs-touch-contract/xs-touch-contract.json` and `xs-sep-kext-contract.json` in
the same artifact root.

Apple's [iOS 26 compatibility list](https://support.apple.com/en-us/123705)
does not include XS. The [iPhone secure boot description](https://support.apple.com/en-afri/guide/security/secb3000f149/web)
states that iBoot verifies the kernel. The [Secure Enclave description](https://support.apple.com/en-gb/guide/security/sec59b0b31ff/web)
describes the separate sepOS signature check.
