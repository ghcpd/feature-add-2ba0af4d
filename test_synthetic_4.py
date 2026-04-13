"""Tests for schema registry duplicate-module handling.

When a schema class is re-registered from the same module, the registry
should recognise the existing entry and avoid creating duplicates.  This
ensures consistent behaviour for both classname-based and fully-qualified
lookups.
"""

import marshmallow
from marshmallow import Schema, fields
from marshmallow.exceptions import RegistryError


# ---------------------------------------------------------------------------
# Helper: register two schemas with the *same* classname from *different*
# modules, then re-register from one of those modules.
# ---------------------------------------------------------------------------


def _make_schema(name, module):
    """Dynamically create a Schema subclass with a given __module__."""
    return type(name, (Schema,), {"__module__": module})


class TestSameModuleReRegistration:
    """Re-registering a schema from the same module must not create
    duplicate entries under the classname key."""

    def test_reregister_same_module_does_not_duplicate(self):
        """After registering Foo from modX and then registering Foo from
        modX again, the classname entry should still contain exactly one
        element for modX.
        """
        from marshmallow import class_registry

        name = "DedupTestSchema_A"
        _make_schema(name, "test_mod_X")
        _make_schema(name, "test_mod_X")

        entries = class_registry._registry.get(name)
        assert entries is not None, f"{name} should be in the registry"
        # Must still be exactly 1 entry, not 2
        assert len(entries) == 1, (
            f"Expected 1 entry for {name} after same-module re-registration, "
            f"got {len(entries)}"
        )

    def test_reregister_same_module_after_different_module(self):
        """Register from modA, then modB, then modB again.
        The classname entry should contain exactly 2 entries (modA + modB),
        not 3.
        """
        from marshmallow import class_registry

        name = "DedupTestSchema_B"
        _make_schema(name, "dedup_modA")
        _make_schema(name, "dedup_modB")
        _make_schema(name, "dedup_modB")

        entries = class_registry._registry.get(name)
        assert entries is not None
        assert len(entries) == 2, (
            f"Expected 2 entries for {name} (dedup_modA + dedup_modB) "
            f"after re-registration from dedup_modB, got {len(entries)}"
        )

    def test_override_same_module_registry_length_stable(self):
        """Total registry key count must not grow when re-registering from
        the same module path."""
        from marshmallow import class_registry

        name = "DedupTestSchema_C"
        _make_schema(name, "stable_mod")
        baseline = len(class_registry._registry)

        _make_schema(name, "stable_mod")
        assert len(class_registry._registry) == baseline, (
            "Registry key count should not change on same-module re-registration"
        )


class TestNestedSchemaResolution:
    """Nested field schema resolution should work correctly even when
    schemas have been re-registered from the same module."""

    def test_nested_lookup_after_reregistration(self):
        """A Nested field referencing a schema by full path should still
        resolve correctly after the schema class has been re-defined in the
        same module."""
        from marshmallow import class_registry

        name = "NestedReregTarget"
        _make_schema(name, "nested_retest_mod")
        # Re-register from the same module
        cls2 = _make_schema(name, "nested_retest_mod")

        # The lookup should return the class (not a wrapper or duplicate)
        resolved = class_registry.get_class(
            "nested_retest_mod." + name, all=False
        )
        assert isinstance(resolved, type), (
            f"Expected a class from get_class, got {type(resolved)}"
        )
        assert issubclass(resolved, Schema)

    def test_get_class_all_returns_classes(self):
        """get_class with all=True should return actual Schema classes,
        not internal wrapper objects."""
        from marshmallow import class_registry

        name = "AllReturnTypeTest"
        _make_schema(name, "return_mod_1")
        _make_schema(name, "return_mod_2")

        classes = class_registry.get_class(name, all=True)
        assert isinstance(classes, list)
        for item in classes:
            assert isinstance(item, type), (
                f"Expected all items to be classes, got {type(item)}"
            )
            assert issubclass(item, Schema)


class TestMultipleClassesSameNameError:
    """When multiple schemas share a classname across different modules,
    get_class (without all=True) should raise RegistryError — and
    doing so exactly once per distinct module, not more."""

    def test_exactly_two_entries_after_two_modules(self):
        """Two distinct modules registering the same classname should
        produce exactly 2 entries, enabling the 'Multiple classes' error."""
        from marshmallow import class_registry

        name = "AmbigTestSchema"
        _make_schema(name, "ambig_mod_1")
        _make_schema(name, "ambig_mod_2")

        entries = class_registry._registry.get(name)
        assert len(entries) == 2

        import pytest

        with pytest.raises(RegistryError, match="Multiple classes"):
            class_registry.get_class(name, all=False)
