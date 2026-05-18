import inspect
from dataclasses import is_dataclass, fields
from types import NoneType, UnionType
from collections.abc import Mapping, Sequence
from typing import TypeVar, get_args, get_origin, Annotated, cast, TypeAliasType

from pydantic import BaseModel

"""可序列化的类型"""
# 这是一个支持无限嵌套、且类型完备的定义
type Serializable = (
    str | int | float | bool | None |
    Mapping[str, "Serializable"] |
    Sequence["Serializable"]
)


def validate_serializable_type(annotation: object) -> None:
    """
    验证给定的类型注解是否符合 Serializable 契约。
    Serializable = str | int | float | bool | None | Mapping[str, Serializable] | Sequence[Serializable]
    同时支持 Pydantic BaseModel 及其嵌套结构。
    
    如果不符合契约，抛出 TypeError。
    """
    # 1. 基础标量类型与 None
    if annotation in (str, int, float, bool, NoneType, None):
        return

    # 2. 处理 Python 3.12 的 type 别名 (TypeAliasType)
    if isinstance(annotation, TypeAliasType):
        # 针对递归定义的 Serializable，通过名称判断直接放行
        if annotation.__name__ == "Serializable":
            return
        # 否则校验其背后的具体类型
        validate_serializable_type(cast(object, annotation.__value__))
        return

    # 3. 获取泛型基类和参数
    origin = get_origin(annotation)
    args = get_args(annotation)

    # 3. 处理联合类型 (Union / |)
    if origin is UnionType or str(origin) == "typing.Union":
        for arg in cast(tuple[object, ...], args):
            validate_serializable_type(arg)
        return

    # 4. 处理容器类型 (Mapping / dict)
    if origin in (dict, Mapping):
        if len(args) >= 2:
            key_type = cast(object, args[0])
            val_type = cast(object, args[1])
            if key_type is not str:
                raise TypeError(f"Dictionary key must be str, but got {key_type}")
            validate_serializable_type(val_type)
        return

    # 5. 处理序列类型 (list / tuple / Sequence)
    if origin in (list, tuple, Sequence):
        if len(args) >= 1:
            validate_serializable_type(cast(object, args[0]))
        return

    # 6. 处理 Pydantic BaseModel
    if inspect.isclass(annotation) and issubclass(annotation, BaseModel):
        # 重新构建模型以处理前向引用
        _ = annotation.model_rebuild()
        for f_name, f_info in annotation.model_fields.items():
            # 递归检查模型中的每一个字段
            try:
                validate_serializable_type(cast(object, f_info.annotation))
            except TypeError as e:
                # 嵌套模型时增加字段路径提示
                raise TypeError(f"Field '{f_name}' in model {annotation.__name__} is not serializable: {e}") from e
        return

    # 7. 处理 dataclass
    if inspect.isclass(annotation) and is_dataclass(annotation):
        for field in fields(annotation):
            try:
                validate_serializable_type(cast(object, field.type))
            except TypeError as e:
                raise TypeError(f"Field '{field.name}' in dataclass {annotation.__name__} is not serializable: {e}") from e
        return

    # 8. 处理被包装的类型（如 Annotated）
    if origin is Annotated:
        if len(args) >= 1:
            validate_serializable_type(cast(object, args[0]))
        return

    # 8. 如果走到这里，说明是不支持的非序列化类型
    raise TypeError(
        f"Type '{annotation}' is not serializable. " +
        "Only str, int, float, bool, None, Mapping, Sequence, and Pydantic models are allowed."
    )


def validate_serializable_value(value: object) -> None:
    """
    递归验证一个具体的变量值是否符合 Serializable 契约。
    
    如果不符合契约，抛出 TypeError。
    """
    # 1. 基础标量类型与 None
    if value is None or isinstance(value, (str, int, float, bool)):
        return

    # 2. 处理 Pydantic 模型
    if isinstance(value, BaseModel):
        # 使用 model_dump 获取字段字典，并显式转型以符合 strict Any 检查
        dump = cast(dict[str, object], value.model_dump())
        for f_name, f_val in dump.items():
            try:
                validate_serializable_value(f_val)
            except TypeError as e:
                raise TypeError(f"Field '{f_name}' in model {type(value).__name__} contains non-serializable value: {e}") from e
        return

    # 3. 处理 dataclass
    if is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            field_value = cast(object, getattr(value, field.name))
            try:
                validate_serializable_value(field_value)
            except TypeError as e:
                raise TypeError(f"Field '{field.name}' in dataclass {type(value).__name__} contains non-serializable value: {e}") from e
        return

    # 4. 处理映射类型 (Mapping)
    if isinstance(value, Mapping):
        for k, v in cast(Mapping[object, object], value).items():
            if not isinstance(k, str):
                raise TypeError(f"Dictionary key must be str, but got {type(k).__name__}: {k}")
            try:
                validate_serializable_value(v)
            except TypeError as e:
                raise TypeError(f"Value for key '{k}' is not serializable: {e}") from e
        return

    # 4. 处理序列类型 (Sequence) - 排除字符串（字符串已在第一步处理）
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for i, item in enumerate(value):
            try:
                validate_serializable_value(item)
            except TypeError as e:
                raise TypeError(f"Item at index {i} is not serializable: {e}") from e
        return

    # 5. 如果走到这里，说明是不支持的类型
    raise TypeError(f"Value of type '{type(value).__name__}' is not serializable: {value}")


K = TypeVar("K")
T = TypeVar("T")

def strict_get(data: Mapping[K, object], key: K, expected_type: type[T]) -> T:
    """
    基于泛型的严格获取：
    - expected_type: type[T] 表示接收一个类（比如 int, str）
    - 返回值: T 表示返回该类的实例
    """
    # 使用中括号取值，如果 key 不存在直接报 KeyError，比 assert 更直接
    val = data[key] 
    
    if not isinstance(val, expected_type):
        raise TypeError(f"Key '{key}' 期望类型 {expected_type}, 但实际是 {type(val)}")
    
    return val