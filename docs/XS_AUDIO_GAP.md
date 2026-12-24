# iPhone XS D321AP offline audio stage

The first section records the hardware dependency gap. The input
kernelcaches were the exact XS `22H390`, iPad A12 `23A355`, and iPhone 11 Pro
`23A355` files pinned in `xs_peripheral_build.py`. The D321AP paths below came
from the round-trip-parsed stock DeviceTree pinned in `xs_hardware_inputs.py`.

| D321AP hardware binding | Stock XS KEXT (`22H390`) | iPad A12 `23A355` | iPhone 11 Pro `23A355` |
| --- | --- | --- | --- |
| `/arm-io/spi3/audio-codec`: `audio-control,cs42l75` | `AppleCS42L75Audio` 840.26 | absent | absent |
| `/arm-io/i2c2/audio-speaker-top`: `audio-control,cs35l27` | `AppleCS35L27Amp` 840.26 | absent | `AppleCS35L27Amp` 900.87 |
| `/arm-io/audio-resource-manager`: `audio,embedded-resource-manager` | `AppleEmbeddedAudioResourceManager` 840.26 | absent | `AppleEmbeddedAudioResourceManager` 900.87 |

The original XR audio transplant is tied to XR's stock kernel and an iPhone 11
donor: `XR18_EXPLICIT_OVERRIDES`, the source symbol map and the victim slots in
`audio_kext_transplant.py` were built for that pairing. The XS stock
`AppleCS42L75Audio.__TEXT_EXEC` has the same 314,332-byte size as XR's stock
driver, but differs in 11,083 of 78,583 four-byte words (27,954 changed bytes).
The raw segment SHA-256 values are:

| Stock `AppleCS42L75Audio.__TEXT_EXEC` | SHA-256 |
| --- | --- |
| XR `22H390` | `6f3cfb19f10f40b3236052979d0ba7e62f1379bb0ec5e09c6b98b6f9eea4bce6` |
| XS `22H390` | `6dc422613ec064bef3ff0206dac7c2e6f164f2699655507946d80d6fcf37d2e3` |

## Built stage

`xs_audio_build.py` consumes the exact output from the XS peripheral stage,
the stock XS kernel and the iOS 26 iPhone 11 Pro kernel. It also checks the
stock D321AP DeviceTree before selecting six unused host KEXT slots:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_audio_build \
  --peripheral-kernel /path/to/XS-Peripherals.macho \
  --xs-native-kernel /path/to/XS-22H390-kernelcache \
  --iphone11pro-kernel /path/to/iPhone12,3-23A355-kernelcache \
  --hardware-stage /path/to/stock-hardware-stage \
  --output /path/to/xs-audio-stage
```

The 32 XS source override addresses were derived from the XR anchors by
comparing each owner, segment and segment-relative offset in the exact XR and
XS `22H390` kernelcaches. All 32 target addresses remain the same in the A12
host. The transplant uses the XS native `AppleCS42L75Audio` and iOS 26 iPhone
11 Pro `AppleCS35L27Amp` and `AppleEmbeddedAudioResourceManager`. The builder
pins every kernel input and its 61,997,056-byte output by SHA-256. It verifies
that none of the six removed KEXTs has an `IONameMatch` among D321AP DeviceTree
names, finds zero incoming chained fixups and direct `B/BL` branches from
retained code to those victim segments, checks the relocated Mach-O/fixup and
prelink readback, compares all
three audio KEXT metadata records with their exact donors, and confirms that
the previous panel/touch KEXT metadata is unchanged.

The observed output SHA-256 is
`da4ff6aefce7d76c995dacd3494a46044e3c9a3d8376e3e54830cd199e1f74ee`.
Independent `ipsw kernel kexts --json` parsing found all three audio KEXTs,
the six removed KEXTs absent, and no missing non-KPI bundle dependencies.
The builder reports `offline_verified=true` and `boot_candidate=false`.

## Audio instruction stage

Applying the XR ten-patch tuple to the exact XS audio output fails on its
fifth anchor at file offset `0x208e934`. The four earlier call sites have the
same bytes and call the same `AppleARMPlatform` address. Six subsequent XS
load/store instructions have different source bytes; all ten file offsets and
replacement bytes are shared with the XR stage. `xs_audio_runtime_build.py`
checks the exact XS input SHA-256, that all ten sites lie in the CS42L75
`__TEXT_EXEC` segment, and each before-byte sequence. It writes a
separate offline output, reads it back and verifies that the KEXT prelink
records and fileset entries remain unchanged:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_audio_runtime_build \
  --audio-kernel /path/to/XS-Peripherals-Audio.macho \
  --output /path/to/xs-audio-runtime-stage
```

The 61,997,056-byte result has SHA-256
`945fab508c337f90ddf5f5d2003d808aad5b4c3a0c9d04d984483cf4ec6264b3`.
Independent `ipsw kernel kexts --json` parsing returned the same 250 KEXT
metadata records before and after the instruction changes. The full ten
offsets, expected bytes and replacements are in `xs-audio-runtime-build.json`.

Both audio stages remain offline artifacts. AOP firmware packaging, actual
speaker/microphone routing and audio on the XS have not been tested. The
instruction matches establish byte-level reproducibility; they do not prove
that the changed calls and object offsets behave correctly on a booted device.

## Stock AOP input

The XS `22H390` D321AP Erase Install manifest selects
`Firmware/AOP/aopfw-iphone11aop.RELEASE.im4p`, while the XR manifest selects
`aopfw-iphone11baop.RELEASE.im4p`. The exact XS file was extracted from the
official IPSW and independently identified as IM4P type `aopf`. Its SHA-384
matches the D321AP manifest entry. Stage the unchanged XS input with:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_aop_inputs \
  --manifest /path/to/XS-22H390-BuildManifest.plist \
  --aop-im4p /path/to/aopfw-iphone11aop.RELEASE.im4p \
  --output /path/to/xs-aop-stage
```

The source SHA-256 is
`b2db1b944c45ace286393d4f093af92abf41f10893b8f70e09ca666736850fe9`.
This verifies the stock IPSW component only. No ticketed installed AOP image,
device packaging or audio runtime result is established by this stage.

The current signature and ticket boundary is recorded in
[XS signing status](XS_SIGNING_STATUS.md).
