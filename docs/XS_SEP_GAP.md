# iPhone XS D321AP SEP input boundary

The exact SEP IM4P files were extracted by matching their manifest paths in
three Apple IPSWs. Each file has IM4P type `sepi`. In all three Erase Install
identities, `SEP` and `RestoreSEP` name the same file, but only the `SEP`
SHA-384 digest matches the extracted IM4P bytes. The two manifest digests
must not be treated as interchangeable.

| Source | Chip / board ID | SEP IM4P SHA-256 | Bytes |
| --- | --- | --- | ---: |
| XS D321AP `22H390` | `0x8020` / `0x0E` | `c4af4b21ce1c3e58b9e3ce71a4cec227c396306f16ba9568be1c3be1c19295ee` | 6,308,100 |
| iPad J210AP `23A355` | `0x8020` / `0x14` | `8eeb7b6626e8d413fdd6150d661d7d87bb5502b577d9598d8bba1d6d67992ca2` | 4,899,076 |
| iPhone 11 Pro D421AP `23A355` | `0x8030` / `0x06` | `de8ecc5c37607d07e0e3833d895234c8c3a7615230238fbfd9161225c9db7593` | 6,964,590 |

The iOS 26 A12 iPad kernel contains `AppleSEPManager`, `AppleSEPKeyStore`,
`AppleSEPCredentialManager` and `AppleSEPGenericTransfer`. It lacks
`ApplePearlSEPDriver`, which is present in the stock XS and iOS 26 iPhone 11
Pro kernels. The common KEXTs have matching bundle versions and dependencies
between the two iOS 26 donors, but their raw `__TEXT_EXEC` bytes differ.
Those observations do not establish an iOS 26 SEP protocol match or working
Face ID and passcode on the XS.

Stage the unchanged XS input and write a comparison report:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_sep_inputs \
  --xs-manifest /path/to/XS-22H390-BuildManifest.plist \
  --xs-sep /path/to/sep-firmware.d321.RELEASE.im4p \
  --ipad-manifest /path/to/iPad-23A355-BuildManifest.plist \
  --ipad-sep /path/to/sep-firmware.j210.RELEASE.im4p \
  --iphone11pro-manifest /path/to/iPhone11Pro-23A355-BuildManifest.plist \
  --iphone11pro-sep /path/to/sep-firmware.d421.RELEASE.im4p \
  --output /path/to/xs-sep-stage
```

The stage copies only the native D321AP IM4P. It reports
`offline_verified=true`, `sep_runtime_verified=false`,
`passcode_verified=false` and `boot_candidate=false`. No device ticket, SEP
update or passcode operation is performed.
