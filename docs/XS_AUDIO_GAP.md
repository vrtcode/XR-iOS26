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

This stage has no XS-specific audio runtime patches, AOP firmware packaging,
speaker/microphone routing proof, or device audio test. The XR runtime patch
offsets must be rederived and verified against this XS output before a boot
candidate can be considered.
