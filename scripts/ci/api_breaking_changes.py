#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

SPEC_PATH = "frontend/openapi.json"
OVERRIDE_LABEL = "breaking-api"
HTTP_METHODS = ("get", "put", "post", "delete", "patch", "head", "options")

Schema = dict[str, Any]


@dataclass(frozen=True)
class Shape:
    kind: str
    nullable: bool
    schema: Schema
    ref: str | None


class Spec:
    def __init__(self, document: dict[str, Any]):
        self.document = document
        self.schemas = document.get("components", {}).get("schemas", {})

    def operations(self) -> dict[tuple[str, str], dict[str, Any]]:
        return {
            (method.upper(), path): operation
            for path, item in self.document.get("paths", {}).items()
            for method, operation in item.items()
            if method in HTTP_METHODS
        }

    def shape(self, given: Schema | None) -> Shape:
        schema: Schema = given or {}
        ref = None
        while "$ref" in schema:
            ref = schema["$ref"]
            schema = self.schemas.get(ref.rsplit("/", 1)[-1], {})
        variants = schema.get("anyOf") or schema.get("oneOf")
        if variants:
            others = [variant for variant in variants if variant.get("type") != "null"]
            nullable = len(others) < len(variants)
            if len(others) == 1:
                inner = self.shape(others[0])
                return Shape(inner.kind, nullable or inner.nullable, inner.schema, inner.ref)
            return Shape("union", nullable, schema, ref)
        kind = schema.get("type") or ("object" if "properties" in schema else "any")
        if isinstance(kind, list):
            nullable = "null" in kind
            rest = [item for item in kind if item != "null"]
            return Shape(rest[0] if len(rest) == 1 else "union", nullable, schema, ref)
        return Shape(kind, False, schema, ref)


def _enum(schema: Schema) -> set[Any] | None:
    if "enum" in schema:
        return set(schema["enum"])
    if "const" in schema:
        return {schema["const"]}
    return None


def _kind_change(where: str, old: Shape, new: Shape) -> Iterator[str]:
    if old.kind != "any" and old.kind != new.kind:
        yield f"{where} changed type from {old.kind} to {new.kind}"


def response_changes(old_spec: Spec, new_spec: Spec, old: Schema, new: Schema, where: str, seen: set) -> Iterator[str]:
    old_shape, new_shape = old_spec.shape(old), new_spec.shape(new)
    key = (old_shape.ref, new_shape.ref)
    if old_shape.ref and key in seen:
        return
    seen.add(key)
    if new_shape.nullable and not old_shape.nullable:
        yield f"{where} can now be null"
    changed = list(_kind_change(where, old_shape, new_shape))
    if changed:
        yield from changed
        return
    old_enum, new_enum = _enum(old_shape.schema), _enum(new_shape.schema)
    if old_enum is not None:
        if new_enum is None:
            yield f"{where} is no longer limited to {', '.join(sorted(map(str, old_enum)))}"
        elif new_enum - old_enum:
            yield f"{where} can now be {', '.join(sorted(map(str, new_enum - old_enum)))}"
    if old_shape.kind == "array":
        yield from response_changes(
            old_spec, new_spec, old_shape.schema.get("items", {}), new_shape.schema.get("items", {}), f"{where}[]", seen
        )
    if old_shape.kind == "object":
        old_props = old_shape.schema.get("properties", {})
        new_props = new_shape.schema.get("properties", {})
        new_required = set(new_shape.schema.get("required", []))
        for name in sorted((set(old_shape.schema.get("required", [])) - new_required) & set(new_props)):
            yield f"{where}.{name} is no longer always sent"
        for name, old_prop in old_props.items():
            if name not in new_props:
                yield f"{where}.{name} was removed"
            else:
                yield from response_changes(old_spec, new_spec, old_prop, new_props[name], f"{where}.{name}", seen)
        old_extra, new_extra = old_shape.schema.get("additionalProperties"), new_shape.schema.get("additionalProperties")
        if isinstance(old_extra, dict) and isinstance(new_extra, dict):
            yield from response_changes(old_spec, new_spec, old_extra, new_extra, f"{where}{{}}", seen)


def request_changes(old_spec: Spec, new_spec: Spec, old: Schema, new: Schema, where: str, seen: set) -> Iterator[str]:
    old_shape, new_shape = old_spec.shape(old), new_spec.shape(new)
    key = (old_shape.ref, new_shape.ref)
    if old_shape.ref and key in seen:
        return
    seen.add(key)
    if old_shape.nullable and not new_shape.nullable:
        yield f"{where} no longer accepts null"
    changed = list(_kind_change(where, old_shape, new_shape))
    if changed:
        yield from changed
        return
    old_enum, new_enum = _enum(old_shape.schema), _enum(new_shape.schema)
    if new_enum is not None:
        if old_enum is None:
            yield f"{where} now accepts only {', '.join(sorted(map(str, new_enum)))}"
        elif old_enum - new_enum:
            yield f"{where} no longer accepts {', '.join(sorted(map(str, old_enum - new_enum)))}"
    if old_shape.kind == "array":
        yield from request_changes(
            old_spec, new_spec, old_shape.schema.get("items", {}), new_shape.schema.get("items", {}), f"{where}[]", seen
        )
    if old_shape.kind == "object":
        old_props = old_shape.schema.get("properties", {})
        new_props = new_shape.schema.get("properties", {})
        old_required = set(old_shape.schema.get("required", []))
        for name in sorted(set(new_shape.schema.get("required", [])) - old_required):
            yield f"{where}.{name} is now required"
        closed = new_shape.schema.get("additionalProperties") is False
        for name, old_prop in old_props.items():
            if name not in new_props and closed:
                yield f"{where}.{name} is no longer accepted"
            elif name in new_props:
                yield from request_changes(old_spec, new_spec, old_prop, new_props[name], f"{where}.{name}", seen)


def _json_schema(body: dict[str, Any] | None) -> Schema | None:
    content = (body or {}).get("content", {})
    return content.get("application/json", {}).get("schema") if "application/json" in content else None


def _parameters(operation: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return {(param["in"], param["name"]): param for param in operation.get("parameters", [])}


def operation_changes(old_spec: Spec, new_spec: Spec, old: dict[str, Any], new: dict[str, Any]) -> Iterator[str]:
    old_params, new_params = _parameters(old), _parameters(new)
    for key, param in new_params.items():
        if param.get("required") and not old_params.get(key, {}).get("required"):
            yield f"{key[0]} parameter `{key[1]}` is now required"
    for key, param in old_params.items():
        if key in new_params:
            yield from request_changes(
                old_spec, new_spec, param.get("schema", {}), new_params[key].get("schema", {}),
                f"{key[0]} parameter `{key[1]}`", set(),
            )

    old_body, new_body = old.get("requestBody"), new.get("requestBody")
    if new_body and new_body.get("required") and not (old_body and old_body.get("required")):
        yield "request body is now required"
    old_body_schema, new_body_schema = _json_schema(old_body), _json_schema(new_body)
    if old_body_schema is not None and new_body_schema is not None:
        yield from request_changes(old_spec, new_spec, old_body_schema, new_body_schema, "request body", set())

    new_responses = new.get("responses", {})
    for status, response in old.get("responses", {}).items():
        if not status.startswith("2"):
            continue
        if status not in new_responses:
            yield f"no longer answers {status}"
            continue
        old_schema, new_schema = _json_schema(response), _json_schema(new_responses[status])
        if old_schema is None:
            continue
        if new_schema is None:
            yield f"{status} reply is no longer JSON"
        else:
            yield from response_changes(old_spec, new_spec, old_schema, new_schema, f"{status} reply", set())


def breaking_changes(old_document: dict[str, Any], new_document: dict[str, Any]) -> list[str]:
    old_spec, new_spec = Spec(old_document), Spec(new_document)
    old_ops, new_ops = old_spec.operations(), new_spec.operations()
    found = []
    for (method, path), old_op in sorted(old_ops.items(), key=lambda item: (item[0][1], item[0][0])):
        route = f"{method} {path}"
        if (method, path) not in new_ops:
            found.append(f"{route}: route was removed")
            continue
        found.extend(f"{route}: {change}" for change in operation_changes(old_spec, new_spec, old_op, new_ops[method, path]))
    return list(dict.fromkeys(found))


def verdict(changes: list[str], labels: list[str]) -> tuple[bool, str]:
    if not changes:
        return True, "No change in this PR breaks the API contract that installed app builds rely on."
    listing = "\n".join(f"- {change}" for change in changes)
    if OVERRIDE_LABEL in labels:
        return True, f"These changes break installed app builds, and the `{OVERRIDE_LABEL}` label accepts them:\n\n{listing}"
    return False, (
        f"These changes break app builds that are already installed:\n\n{listing}\n\n"
        "Add the new shape beside the old one instead, or, once the owner has agreed to break old builds, "
        f"add the `{OVERRIDE_LABEL}` label."
    )


def spec_at(sha: str) -> dict[str, Any]:
    shown = subprocess.run(["git", "show", f"{sha}:{SPEC_PATH}"], capture_output=True, text=True)
    return json.loads(shown.stdout) if shown.returncode == 0 else {}


def main() -> int:
    with open(os.environ["GITHUB_EVENT_PATH"]) as event_file:
        pr = json.load(event_file)["pull_request"]
    changes = breaking_changes(spec_at(os.environ["BASE_SHA"]), spec_at(os.environ["HEAD_SHA"]))
    ok, message = verdict(changes, [label["name"] for label in pr.get("labels", [])])
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as out:
            out.write(f"### API contract\n\n{message}\n")
    print(message if ok else f"::error title=API contract::{message.replace(chr(10), '%0A')}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
