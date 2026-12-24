# iPhone XS D321AP peripheral stage

This stage targets an iPhone XS `iPhone11,2` / `D321AP` on stock iOS 18.7.12
(`22H390`). It builds an offline iOS 26.0.1 (`23A355`) A12 kernelcache with
three KEXTs whose IOKit identities match both the stock XS and the iOS 26
iPhone 11 Pro donor:

| KEXT | XS matching name | Provider |
| --- | --- | --- |
| `AppleSummitLCD` | `lcd,summit` | `AppleARMMIPIDSIDevice` |
| `AppleAcornDisplayPMU` | `display-pmu,acorn` | `AppleARMIICDevice` |
| `AppleEmbeddedTouchEEPROM` | `display-generic-data,rw` | `AppleARMNORFlashDevice` |

The host is the stock iPad mini 5 (`iPad11,1`) 23A355 kernelcache. The donor
is the stock iPhone 11 Pro (`iPhone12,3`) 23A355 kernelcache. The builder also
requires the stock XS 22H390 kernelcache to verify driver versions,
dependencies and IOKit personalities before it writes output. Input and output
SHA-256 values are pinned in `xs_peripheral_build.py`.

From the repository root, with the three *extracted Mach-O kernelcaches*:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_peripheral_build \
  --xs-native-kernel /path/to/XS-22H390-kernelcache \
  --ipad26-kernel /path/to/iPad11,1-23A355-kernelcache \
  --iphone11pro26-kernel /path/to/iPhone12,3-23A355-kernelcache \
  --output /path/to/output-directory
```

The output is `XS-Peripherals.macho` and `xs-peripheral-build.json`. The
transplant code checks external references, relocations, chained fixups,
fileset entries and the prelink plist before saving. The build report marks
`offline_verified=true` and `boot_candidate=false`.

This stage has not been merged into the XR `make-custom` or `flash` workflow.
Those commands retain XR identity, ticket, DeviceTree, audio and fixed APFS
volume assumptions. The XS native touch firmware and timing/calibration data
have not yet been staged. No XS boot, display output, touch or passcode test
has been performed, so the raw artifact cannot establish runtime compatibility.
