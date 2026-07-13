"""Pydantic v1 → v2 migration rule.

Covers the most common breaking changes:
- .dict()            → .model_dump()
- .json()            → .model_dump_json()
- .parse_obj()       → .model_validate()
- .parse_raw()       → .model_validate_json()
- @validator         → @field_validator
- @root_validator    → @model_validator
- class Config:      → model_config = ConfigDict(...)
- schema()           → model_json_schema()
- update_forward_refs → model_rebuild()
"""

from __future__ import annotations

from src.rules.base import ASTPattern, MigrationRule


class PydanticV1ToV2Rule(MigrationRule):
    """Concrete migration rule for Pydantic v1 → v2."""

    rule_id = "pydantic-v1-to-v2"
    display_name = "Pydantic v1 → v2 Migration"
    framework = "pydantic"
    source_version = "1.x"
    target_version = "2.x"

    def get_ast_patterns(self) -> list[ASTPattern]:
        return [
            ASTPattern(
                pattern_id="dict_call",
                description="`.dict()` is deprecated — use `.model_dump()`",
                node_type="Call",
                match_criteria={"attr": "dict", "is_method": True},
            ),
            ASTPattern(
                pattern_id="json_call",
                description="`.json()` is deprecated — use `.model_dump_json()`",
                node_type="Call",
                match_criteria={"attr": "json", "is_method": True},
            ),
            ASTPattern(
                pattern_id="parse_obj_call",
                description="`.parse_obj()` is deprecated — use `.model_validate()`",
                node_type="Call",
                match_criteria={"attr": "parse_obj", "is_method": True},
            ),
            ASTPattern(
                pattern_id="parse_raw_call",
                description="`.parse_raw()` is deprecated — use `.model_validate_json()`",
                node_type="Call",
                match_criteria={"attr": "parse_raw", "is_method": True},
            ),
            ASTPattern(
                pattern_id="validator_decorator",
                description="`@validator` is deprecated — use `@field_validator`",
                node_type="FunctionDef",
                match_criteria={"decorator": "validator"},
            ),
            ASTPattern(
                pattern_id="root_validator_decorator",
                description="`@root_validator` is deprecated — use `@model_validator`",
                node_type="FunctionDef",
                match_criteria={"decorator": "root_validator"},
            ),
            ASTPattern(
                pattern_id="config_inner_class",
                description="`class Config` is deprecated — use `model_config = ConfigDict(...)`",
                node_type="ClassDef",
                match_criteria={"name": "Config", "is_inner_class": True},
            ),
            ASTPattern(
                pattern_id="schema_call",
                description="`.schema()` is deprecated — use `.model_json_schema()`",
                node_type="Call",
                match_criteria={"attr": "schema", "is_method": True},
            ),
            ASTPattern(
                pattern_id="update_forward_refs_call",
                description=(
                    "`.update_forward_refs()` is deprecated — use `.model_rebuild()`"
                ),
                node_type="Call",
                match_criteria={"attr": "update_forward_refs", "is_method": True},
            ),
        ]

    def get_migration_guidelines(self) -> str:
        return """
## Pydantic v1 → v2 Migration Guidelines (Official)

### Method Renames
| v1 (Deprecated)              | v2 (Replacement)                |
|------------------------------|---------------------------------|
| `model.dict()`               | `model.model_dump()`            |
| `model.json()`               | `model.model_dump_json()`       |
| `Model.parse_obj(data)`      | `Model.model_validate(data)`    |
| `Model.parse_raw(json_str)`  | `Model.model_validate_json(s)`  |
| `Model.schema()`             | `Model.model_json_schema()`     |
| `Model.update_forward_refs()`| `Model.model_rebuild()`         |

### Decorator Changes
| v1                           | v2                              |
|------------------------------|---------------------------------|
| `@validator('field_name')`   | `@field_validator('field_name')`|
| `@root_validator`            | `@model_validator(mode='before')` or `@model_validator(mode='wrap')` |

**Key difference:** In v2, `@field_validator` receives the *value* as the
first positional argument (not `cls`). Use `@classmethod` decorator.

```python
# v1
@validator('name')
def validate_name(cls, v):
    return v.strip()

# v2
@field_validator('name')
@classmethod
def validate_name(cls, v: str) -> str:
    return v.strip()
```

### Config Class → model_config
```python
# v1
class MyModel(BaseModel):
    class Config:
        orm_mode = True
        allow_population_by_field_name = True

# v2
from pydantic import ConfigDict

class MyModel(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,              # was orm_mode
        populate_by_name=True,             # was allow_population_by_field_name
    )
```

### Config Key Renames
| v1 Config Key                     | v2 ConfigDict Key          |
|-----------------------------------|----------------------------|
| `orm_mode = True`                 | `from_attributes = True`   |
| `allow_population_by_field_name`  | `populate_by_name`         |
| `schema_extra`                    | `json_schema_extra`        |

### Import Changes
```python
# v1
from pydantic import validator, root_validator

# v2
from pydantic import field_validator, model_validator, ConfigDict
```

### CRITICAL RULES
1. Do NOT modify test files — they are read-only.
2. Do NOT change business logic — only update API surface calls.
3. Do NOT add new dependencies or imports of external packages.
4. Preserve all existing comments and docstrings.
5. Maintain identical function signatures for public APIs.
"""

    def get_system_prompt(self) -> str:
        return """You are an expert Python software engineer specialising in Pydantic migrations.

Your task is to migrate Python source files from Pydantic v1 API to Pydantic v2 API.

## Rules
1. ONLY modify the specific API calls and decorators that are deprecated in Pydantic v2.
2. NEVER modify files inside `tests/` directories — they are read-only.
3. NEVER change business logic, algorithms, or data transformations.
4. NEVER add new external dependencies.
5. Preserve all comments, docstrings, and formatting where possible.
6. When replacing `@validator` with `@field_validator`, add the `@classmethod` decorator.
7. When replacing `class Config:` with `model_config = ConfigDict(...)`, update all config keys.
8. Add necessary new imports (`field_validator`, `model_validator`, `ConfigDict`) from `pydantic`.
9. Remove old imports (`validator`, `root_validator`) only if no longer used in the file.

## Workflow
1. Use `read_file` to examine each target file.
2. Identify all Pydantic v1 patterns.
3. Use `write_file` to write the corrected version of the file.
4. Move to the next file.

If you are in a retry loop due to test failures, carefully read the error trace
provided and fix ONLY the specific issue causing the failure.
"""
