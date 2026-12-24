"""Exact stock target identities and peripheral requirements.

An identity in this registry does not imply a compatible boot or volume plan.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TargetProfile:
    name: str
    product_type: str
    board: str
    cpid: int
    bdid: int
    native_version: str
    native_build: str
    display_kexts: tuple[str, ...]
    touch_eeprom_kext: str | None = None

    def lockdown_expected(self) -> dict[str, str]:
        return {"ProductType": self.product_type,
                "ProductVersion": self.native_version,
                "BuildVersion": self.native_build}


XR = TargetProfile(
    name="xr", product_type="iPhone11,8", board="n841ap", cpid=0x8020, bdid=0x0C,
    native_version="18.7.12", native_build="22H390",
    display_kexts=("com.apple.driver.AppleChestnutDisplayPMU",
                   "com.apple.driver.ApplePinotLCD"),
)

XS = TargetProfile(
    name="xs", product_type="iPhone11,2", board="d321ap", cpid=0x8020, bdid=0x0E,
    native_version="18.7.12", native_build="22H390",
    display_kexts=("com.apple.driver.AppleSummitLCD",
                   "com.apple.driver.AppleAcornDisplayPMU"),
    touch_eeprom_kext="com.apple.driver.AppleEmbeddedTouchEEPROM",
)

PROFILES = {profile.name: profile for profile in (XR, XS)}
