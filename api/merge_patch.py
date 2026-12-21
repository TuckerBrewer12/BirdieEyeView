from typing import Any, Mapping, Optional


def merge_patch(target: Any, patch: Any, *, match_lists_by: Optional[Mapping[str, str]] = None) -> Any:
    if not isinstance(patch, dict):
        return patch
    keys = match_lists_by or {}
    merged = dict(target) if isinstance(target, dict) else {}
    for name, value in patch.items():
        if value is None:
            merged.pop(name, None)
        elif name in keys and isinstance(value, list):
            merged[name] = _merge_matched(merged.get(name) or [], value, keys[name], keys)
        else:
            merged[name] = merge_patch(merged.get(name), value, match_lists_by=keys)
    return merged


def _merge_matched(current: list, patches: list, key: str, keys: Mapping[str, str]) -> list:
    items = list(current)
    for patch in patches:
        index = next((i for i, item in enumerate(items) if item.get(key) == patch.get(key)), None)
        if index is None:
            items.append(merge_patch(None, patch, match_lists_by=keys))
        else:
            items[index] = merge_patch(items[index], patch, match_lists_by=keys)
    return items
