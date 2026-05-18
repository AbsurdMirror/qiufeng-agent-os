from collections.abc import Mapping
import json
from typing import cast

from src.domain.types import Serializable


def require_mapping(value: Mapping[str, Serializable], key: str) -> Mapping[str, Serializable]:
    nested = value.get(key)
    if not isinstance(nested, Mapping):
        raise ValueError(f"missing_{key}")
    return cast(Mapping[str, Serializable], nested)


def require_str(value: Mapping[str, Serializable], key: str) -> str:
    item = value.get(key)
    if not isinstance(item, str) or not item:
        raise ValueError(f"missing_{key}")
    return item


def optional_str(value: Mapping[str, Serializable], key: str) -> str | None:
    item = value.get(key)
    if item is None:
        return None
    if not isinstance(item, str):
        raise ValueError(f"invalid_{key}")
    return item


def parse_timestamp(value: str) -> int:
    try:
        return int(value)
    except ValueError as error:
        raise ValueError("invalid_timestamp") from error


def extract_user_id(sender_id: Mapping[str, Serializable]) -> str:
    user_id = sender_id.get("open_id")
    if not isinstance(user_id, str) or not user_id:
        raise ValueError("missing_user_id")
    return user_id


def load_json_dict(value: str) -> dict[str, Serializable]:
    try:
        return cast(dict[str, Serializable], json.loads(value))
    except json.JSONDecodeError as error:
        raise ValueError("invalid_message_content") from error
