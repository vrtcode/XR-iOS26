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

## Stock D321AP DeviceTree and touch firmware

The second offline stage checks the exact XS 22H390 `BuildManifest.plist`,
its D321AP Erase Install identity, component SHA-384 digests and raw DeviceTree
bindings. It preserves the original `DeviceTree.d321ap.im4p` and
`D321_Multitouch.im4p` byte for byte:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_hardware_inputs \
  --manifest /path/to/XS-22H390-BuildManifest.plist \
  --dtree-im4p /path/to/DeviceTree.d321ap.im4p \
  --dtree-raw /path/to/extracted-DeviceTree.d321ap.dtb \
  --multitouch-im4p /path/to/D321_Multitouch.im4p \
  --output /path/to/stock-hardware-stage
```

The checked bindings are `lcd,summit`, `display-pmu,acorn`,
`display-generic-data,rw` and `hid-transport,k1`. The touch source is a stock
IPSW IM4P; it is not the same container as an installed device's ticketed
Preboot `Multitouch.img4`. The stage does not prepare a device write.

Neither XS stage has been merged into the XR `make-custom` or `flash` workflow.
Those commands retain XR identity, ticket, DeviceTree, audio and fixed APFS
volume assumptions. The staged XS touch firmware has not been tested on iOS 26;
the XS timing and calibration data have not been staged. No XS boot, display
output, touch or passcode test has been performed, so these offline artifacts
cannot establish runtime compatibility.
