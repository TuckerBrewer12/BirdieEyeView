import pytest

from api.merge_patch import merge_patch


@pytest.mark.parametrize(
    ("target", "patch", "result"),
    [
        ({"a": "b"}, {"a": "c"}, {"a": "c"}),
        ({"a": "b"}, {"b": "c"}, {"a": "b", "b": "c"}),
        ({"a": "b"}, {"a": None}, {}),
        ({"a": "b", "b": "c"}, {"a": None}, {"b": "c"}),
        ({"a": ["b"]}, {"a": "c"}, {"a": "c"}),
        ({"a": "c"}, {"a": ["b"]}, {"a": ["b"]}),
        ({"a": {"b": "c"}}, {"a": {"b": "d", "c": None}}, {"a": {"b": "d"}}),
        ({"a": [{"b": "c"}]}, {"a": [1]}, {"a": [1]}),
        (["a", "b"], ["c", "d"], ["c", "d"]),
        ({"a": "b"}, ["c"], ["c"]),
        ({"a": "foo"}, None, None),
        ({"a": "foo"}, "bar", "bar"),
        ({"e": None}, {"a": 1}, {"e": None, "a": 1}),
        ([1, 2], {"a": "b", "c": None}, {"a": "b"}),
        ({}, {"a": {"bb": {"ccc": None}}}, {"a": {"bb": {}}}),
    ],
)
def test_follows_rfc_7396(target, patch, result):
    assert merge_patch(target, patch) == result


def test_leaves_the_target_untouched():
    target = {"a": {"b": 1}}

    merge_patch(target, {"a": {"b": 2}})

    assert target == {"a": {"b": 1}}


def test_matches_list_items_by_their_key():
    target = {"holes": [{"number": 1, "strokes": 4, "putts": 2}, {"number": 2, "strokes": 5}]}

    patched = merge_patch(
        target,
        {"holes": [{"number": 2, "strokes": 4}, {"number": 1, "putts": None}, {"number": 3, "strokes": 3}]},
        match_lists_by={"holes": "number"},
    )

    assert patched == {
        "holes": [{"number": 1, "strokes": 4}, {"number": 2, "strokes": 4}, {"number": 3, "strokes": 3}]
    }


def test_a_matched_list_can_start_empty():
    patched = merge_patch({"holes": None}, {"holes": [{"number": 1}]}, match_lists_by={"holes": "number"})

    assert patched == {"holes": [{"number": 1}]}
