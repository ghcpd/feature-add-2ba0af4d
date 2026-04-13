"""A registry of :class:`Schema <marshmallow.Schema>` classes. This allows for string
lookup of schemas, which may be used with
class:`fields.Nested <marshmallow.fields.Nested>`.

.. warning::

    This module is treated as private API.
    Users should not need to use this module directly.
"""
# ruff: noqa: ERA001

from __future__ import annotations

import dataclasses
import time
import typing

from marshmallow.exceptions import RegistryError

if typing.TYPE_CHECKING:
    from marshmallow import Schema

    SchemaType = type[Schema]


@dataclasses.dataclass
class RegistryEntry:
    """Wraps a registered schema class with metadata for introspection.

    :param schema_class: The actual schema class.
    :param module: The module from which the class was registered.
    :param registered_at: Timestamp (seconds since epoch) of first registration.
    :param registration_count: How many times the class has been (re-)registered.
    """

    schema_class: SchemaType
    module: str
    registered_at: float = dataclasses.field(default_factory=time.monotonic)
    registration_count: int = 1

# {
#   <class_name>: <list of RegistryEntry objects>
#   <module_path_to_class>: <list of RegistryEntry objects>
# }
_registry: dict[str, list[RegistryEntry]] = {}

# Hook callbacks fired on registration and lookup events.
# Each callback receives the classname and the schema class (for register hooks)
# or the classname and resolved class (for lookup hooks).
_hooks: dict[str, list[typing.Callable]] = {
    "on_register": [],
    "on_lookup": [],
}


def add_hook(
    event: str,
    callback: typing.Callable,
) -> None:
    """Register a callback for a registry lifecycle event.

    Supported events:

    * ``"on_register"`` – called with ``(classname, cls)`` whenever a new
      schema class is registered.
    * ``"on_lookup"`` – called with ``(classname, resolved_cls)`` whenever
      a schema class is successfully looked up via :func:`get_class`.

    :param event: One of the supported event names.
    :param callback: A callable that accepts the event-specific arguments.
    :raises ValueError: If *event* is not a recognised event name.
    """
    if event not in _hooks:
        raise ValueError(
            f"Unknown hook event {event!r}. "
            f"Supported events: {sorted(_hooks)}"
        )
    _hooks[event].append(callback)


def remove_hook(event: str, callback: typing.Callable) -> None:
    """Remove a previously registered callback.

    :param event: The event the callback was registered for.
    :param callback: The callback to remove.
    :raises ValueError: If *event* is not recognised or *callback* was not
        registered for *event*.
    """
    if event not in _hooks:
        raise ValueError(
            f"Unknown hook event {event!r}. "
            f"Supported events: {sorted(_hooks)}"
        )
    try:
        _hooks[event].remove(callback)
    except ValueError:
        raise ValueError(
            f"Callback {callback!r} is not registered for event {event!r}."
        ) from None


def _fire_hooks(event: str, *args: typing.Any) -> None:
    """Fire all callbacks registered for *event*."""
    for callback in _hooks.get(event, []):
        callback(*args)


def register(classname: str, cls: SchemaType) -> None:
    """Add a class to the registry of serializer classes. When a class is
    registered, an entry for both its classname and its full, module-qualified
    path are added to the registry.

    Example: ::

        class MyClass:
            pass


        register("MyClass", MyClass)
        # Registry:
        # {
        #   'MyClass': [RegistryEntry(path.to.MyClass, ...)],
        #   'path.to.MyClass': [RegistryEntry(path.to.MyClass, ...)],
        # }

    """
    # Module where the class is located
    module = cls.__module__
    # Full module path to the class
    # e.g. user.schemas.UserSchema
    fullpath = f"{module}.{classname}"
    entry = RegistryEntry(schema_class=cls, module=module)
    entries = _registry.setdefault(classname, [])
    # Replace the existing entry for the same module so repeated definitions
    # do not create duplicates under the short class name.
    for index, existing_entry in enumerate(entries):
        if existing_entry.module == module:
            entry = RegistryEntry(
                schema_class=cls,
                module=module,
                registered_at=existing_entry.registered_at,
                registration_count=existing_entry.registration_count + 1,
            )
            entries[index] = entry
            break
    else:
        entries.append(entry)

    # Also register the full path
    if fullpath not in _registry:
        _registry.setdefault(fullpath, []).append(entry)
    else:
        # If fullpath does exist, replace existing entry
        _registry[fullpath] = [entry]

    _fire_hooks("on_register", classname, cls)


@typing.overload
def get_class(classname: str, *, all: typing.Literal[False] = ...) -> SchemaType: ...


@typing.overload
def get_class(
    classname: str, *, all: typing.Literal[True] = ...
) -> list[SchemaType]: ...


def get_class(classname: str, *, all: bool = False) -> list[SchemaType] | SchemaType:  # noqa: A002
    """Retrieve a class from the registry.

    :raises: `marshmallow.exceptions.RegistryError` if the class cannot be found
        or if there are multiple entries for the given class name.
    """
    try:
        classes = _registry[classname]
    except KeyError as error:
        raise RegistryError(
            f"Class with name {classname!r} was not found. You may need "
            "to import the class."
        ) from error
    if len(classes) > 1:
        if all:
            return [entry.schema_class for entry in _registry[classname]]
        raise RegistryError(
            f"Multiple classes with name {classname!r} "
            "were found. Please use the full, "
            "module-qualified path."
        )
    result = _registry[classname][0].schema_class
    _fire_hooks("on_lookup", classname, result)
    return result


def is_registered(classname: str) -> bool:
    """Check whether a class with the given name is registered.

    :param classname: The class name or full module-qualified path to check.
    :returns: ``True`` if the class is found in the registry.
    """
    return classname in _registry


def get_all_schemas() -> dict[str, list[RegistryEntry]]:
    """Return a shallow copy of the entire registry.

    :returns: A dictionary mapping class names / full paths to lists of
        registered schema classes.
    """
    return dict(_registry)


def get_schema_count() -> int:
    """Return the number of unique schema classes in the registry.

    This counts distinct class objects rather than the number of registry
    keys (a single class may appear under both its short name and its
    fully-qualified module path).
    """
    seen: set[int] = set()
    for entries in _registry.values():
        for entry in entries:
            seen.add(id(entry.schema_class))
    return len(seen)


def get_entry(classname: str) -> RegistryEntry | None:
    """Return the :class:`RegistryEntry` for the given class name.

    Returns ``None`` if *classname* is not registered, or if there are
    multiple entries (ambiguous).
    """
    entries = _registry.get(classname)
    if entries is None or len(entries) != 1:
        return None
    return entries[0]
