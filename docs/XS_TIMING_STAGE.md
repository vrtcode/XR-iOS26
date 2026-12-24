# iPhone XS D321AP timing inputs

The exact `D321.Touch.plist` and `D321.Default.plist` files were extracted by
HTTP range reads from the XS `22H390` SystemOS image on Apple's CDN. The
corresponding `D421` files came from the iPhone 11 Pro `23A355` SystemOS image.
The full IPSWs and OS images were not downloaded or checked against their
whole-image manifest digests, so this is file-level evidence pinned by the
SHA-256 values in `xs_timing_inputs.py`.
An independent second ranged extraction of the XS files returned
`complete=true`; both D321 files matched the first extraction byte for byte.

| Board and build | Touch SHA-256 | Latency | ReceiveDeadline | TimestampConfidence |
| --- | --- | ---: | ---: | ---: |
| D321AP `22H390` | `a40f1454354d2697d701616b68a50db25948dd49d72b975b8a49470ed283ae1a` | 0.001030914643525904 | 0.0031209146435259042 | 0.004168802083333334 |
| D421AP `23A355` | `18f23ddc6731e98c8f7304b00c2e1abea04eec82b4c3aec0165599fca4fd6d7d` | 0.005663886528829591 | 0.0016738865288295907 | 0.004145833333333333 |

Both `Default` files are identical 42-byte empty binary plists with SHA-256
`9261ecceda608ef174256e5fdc774c1e6e3dcf533409c1bc393d490d01c713f1`.
The two `Touch` files have the same dictionary keys but different values.

From the repository root, stage the unchanged native XS inputs and produce a
comparison report:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_timing_inputs \
  --xs-touch /path/to/22H390/D321.Touch.plist \
  --xs-default /path/to/22H390/D321.Default.plist \
  --donor-touch /path/to/23A355/D421.Touch.plist \
  --donor-default /path/to/23A355/D421.Default.plist \
  --output /path/to/xs-timing-stage
```

The stage copies only the two exact D321 files into their original
`System/Library/EventTimingProfiles/` paths. It reports
`offline_verified=true` and `boot_candidate=false`. It is not connected to the
XR `timing_assets.py` deploy path, which selects N841AP and an XR-specific
System volume. A matching plist schema does not establish that the iOS 26
touch stack will interpret the D321 values correctly on an XS.
