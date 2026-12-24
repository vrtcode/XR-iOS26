# iPhone XS D321AP signing status

The D321AP work currently produces three modified `23A355` raw Mach-O
kernelcaches. Their SHA-256 values match the reviewed offline build reports,
but no XS IMG4 or device-personalized IM4M was created for them. The XS
`22H390` DeviceTree, Multitouch, AOP and SEP inputs remain the unmodified
stock IM4P files. Their SHA-384 values match the D321AP `22H390` BuildManifest;
this comparison verifies file provenance within that IPSW, not an Apple
authorization for the modified `23A355` kernel.

Run the read-only inventory against the exact stage directory:

```sh
PYTHONPATH=src python3 -m xr26_inspector.xs_signing_audit \
  --artifacts-root /path/to/xr-xs-driver-comparison \
  --output /path/to/xs-signing-audit.json
```

It checks the seven stage reports, nine staged file hashes and formats, and the
four stock component digests against the XS manifest. The two unchanged
D321 timing plists are included as system data with
`signing_gate.ios26_system_seal_verified=false`. It also checks the
exact `23A355` iPad A12 and iPhone 11 Pro donor manifests. Their board classes
are `j210ap/j211ap/j217ap/j218ap` and `d421ap/d431ap`, respectively; neither
contains `d321ap` or `iPhone11,2`. This describes these two IPSWs only. The
auditor rejects an unexpected IMG4/IM4M in the stage directories and reports
`signing_gate.boot_candidate=false`. No ECID, nonce or ticket content is
written to the report.

The XR ticketing and USB boot path is hard-coded for N841AP / BDID `0x0C`.
The XS is D321AP / BDID `0x0E`. Reusing an XR IM4M or wrapping a modified
kernel with an existing ticket would not make that kernel Apple-authorized.
The XR `final_containers_offline_verified` flag checks that a container can be
read back with the supplied IM4M and payload. That round trip does not
cryptographically establish that the IM4M authorizes the payload digest.
Before a normal XS boot can be claimed, the exact boot payload, board identity,
device ticket and current nonce must be validated together; the installed
system seal and SEP compatibility are separate runtime gates. The added SEP
file check confirms the stock `22H390` manifest digest; it does not verify
the SEP firmware against an iOS 26 target ticket. The audit reports
`sep_runtime_verified=false` and `passcode_verified=false`.

The exact board-specific SEP inputs and the iOS 26 SEP KEXT inventory are
recorded in [XS SEP gap](XS_SEP_GAP.md).
