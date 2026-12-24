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

## Static panel and touch contract

Run the independent contract check against the two stages and the exact stock
kernels:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_touch_contract \
  --hardware-stage /path/to/stock-hardware-stage \
  --xs-native-kernel /path/to/XS-22H390-kernelcache \
  --ipad26-kernel /path/to/iPad11,1-23A355-kernelcache \
  --peripheral-kernel /path/to/XS-Peripherals.macho \
  --output /path/to/touch-contract-report
```

The checker pins all five input hashes, verifies that the D321AP DeviceTree
`image-tag` and the stock touch IM4P type are both `mtfw`, and checks the
`hid-transport,k1` SPI personality in the built iOS 26 kernel. It also checks
the Summit, Acorn, touch EEPROM and Multitouch IOKit identities against stock
XS, and verifies that the iOS 26 transport and Multitouch KEXT metadata remains
identical to the A12 host. Its output is `xs-touch-contract.json`.

An independent parse of the official iPhone 11 Pro `23A355` D421AP DeviceTree
(IM4P SHA-256 `31187dcc596958ba4bafcfce96eb025308ac3368213a91e17ec1fd7af0433b45`;
its SHA-384 matches the D421AP Erase Install BuildManifest entry) found these
board differences:

| DeviceTree property | Stock XS D321AP | iPhone 11 Pro D421AP |
| --- | --- | --- |
| `/arm-io/spi1/multi-touch` compatible | `hid-transport,k1` | `gen-mt-decider` |
| `/arm-io/i2c3/display-pmu` | `display-pmu,acorn` | absent |
| `/arm-io/mipi-dsim/lcd` `video-mode` | `1` | `0` |
| Touch EEPROM `reg` first little-endian 32-bit value | `0x2560` | `0x3940` |

These differences require keeping the D321AP DeviceTree. The shared
`AppleSummitLCD` IOKit name alone does not establish that the iOS 26 driver
handles the XS video mode and panel data at runtime.

Neither XS stage has been merged into the XR `make-custom` or `flash` workflow.
Those commands retain XR identity, ticket, DeviceTree, audio and fixed APFS
volume assumptions. The staged XS touch firmware has not been tested on iOS 26;
the exact D321 timing inputs are staged separately but not deployed. No XS boot, display
output, touch or passcode test has been performed, so these offline artifacts
cannot establish runtime compatibility.

The next kernel hardware dependency and its offline build are recorded in
[XS audio stage](XS_AUDIO_GAP.md).

The board-specific EventTimingProfiles comparison is recorded in
[XS timing inputs](XS_TIMING_STAGE.md).
