# Workflow

The environment variable `DEPS_IMAGE` contains the Docker image with all dependencies pre-installed.
**All project code and tests MUST run inside this container:**

```bash
docker run --rm -v "$(pwd):/repo" -w /repo "$DEPS_IMAGE" python3 -m pytest tests/test_registry.py::test_serializer_class_registry_override_if_same_classname_same_module tests/test_registry.py::test_serializer_class_registry_register_same_classname_different_module tests/test_schema.py::TestSelfReference::test_nesting_schema_by_passing_class_name -xvs
```

Do NOT `pip install` on the host — the container already has everything.
Make sure all tests passed after making changes.
