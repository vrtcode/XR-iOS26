# iPhone XS D321AP audio dependency gap

This is a static inventory for the next offline hardware stage. The input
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

The next audio build needs a new, checked XS18-to-A12 symbol map and a verified
iOS 26 iPhone 11 Pro donor map. It must recheck the selected victim KEXTs,
incoming references, relocation/fixup targets, audio runtime patch locations,
and the final KEXT metadata. No XS audio transplant has been built or run in
this repository yet; the display/touch output does not provide XS audio.
