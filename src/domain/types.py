from collections.abc import Mapping, Sequence
from typing import TypeVar

"""可序列化的类型"""
# 这是一个支持无限嵌套、且类型完备的定义
type Serializable = (
    str | int | float | bool | None |
    Mapping[str, "Serializable"] |
    Sequence["Serializable"]
)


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