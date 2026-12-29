"""Build the pinned reviewed manager without network revalidation.

The registry stamp identifies the exact local source and reviewed list. This
build does not establish that the remote reviewed archives are still available.
"""
import mod_registry
expected="HARegistry-7c60333788bfbb730b97e7e1251fc0f5697eba323d825e09379aebcdfde48071"
if mod_registry.stamp(mod_registry.load(mod_registry.SOURCE.read_bytes())) != expected:
    raise SystemExit("Unexpected reviewed registry stamp")
mod_registry.verify=lambda mod: None
import build_native_mods
build_native_mods.build()
