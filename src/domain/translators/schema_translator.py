import inspect
from types import NoneType, UnionType
from typing import Annotated, Callable, TypeVar, ParamSpec, cast, get_args, get_origin
from collections.abc import Mapping

from pydantic import Field, create_model, BaseModel
from pydantic.fields import FieldInfo
from src.domain.capabilities import CapabilityDescription
from src.domain.types import Serializable, validate_serializable_type

T = TypeVar("T")

P = ParamSpec("P")
R = TypeVar("R")

class SchemaTranslator:
    """
    Schema 转换器：提供基于 Schema 的自动化推导与数据转换核心能力。
    
    设计意图：
    1. 统一元编程：整合原 tool_parser 的反射逻辑，实现代码到 Model/Schema 的单向流。
    2. 运行时高效：在 CapabilityDescription 中保留 Model 引用，实现极速校验与转换。
    3. 职责收敛：作为全系统唯一的 Schema 处理入口。
    """

    # --- 核心入口接口 ---

    @staticmethod
    def func_to_capability_description(func: Callable[P,R], tool_id: str, domain: str = "tool") -> CapabilityDescription:
        """
        核心接口：从 Python 函数一键生成完整的领域能力描述对象 (CapabilityDescription)。
        
        该方法封装了从函数反射、模型推导到 Schema 转换的完整流水线。
        
        参数:
            func: 目标函数，必须带有 Annotated 类型注解。
            tool_id: 工具的唯一标识符。
            domain: 所属领域，默认为 "tool"。
            
        返回:
            CapabilityDescription: 包含输入输出 Schema 及 Pydantic 模型的领域描述对象。
        """
        # 1. 解析函数签名，生成输入参数的 Pydantic 模型
        input_model = SchemaTranslator.func_to_input_model(func)
        # 2. 解析函数返回值，生成输出结果的 Pydantic 模型
        output_model = SchemaTranslator.func_to_output_model(func)
        
        return CapabilityDescription(
            capability_id=tool_id,
            domain=domain,
            name=func.__name__,
            # 优先使用函数的 docstring 作为描述，若无则使用默认格式
            description=(func.__doc__ or "").strip() or f"工具 {tool_id}",
            # 将模型转换为 LLM 友好的 JSON Schema
            input_schema=SchemaTranslator.model_to_schema(input_model, is_input=True, func=func),
            output_schema=SchemaTranslator.model_to_schema(output_model, is_input=False, func=func),
            input_model=input_model,
            output_model=output_model,
        )

    @staticmethod
    def func_to_input_model(func: Callable[P, R]) -> type[BaseModel]:
        """
        解析函数签名，动态生成一个聚合了所有参数的 Pydantic BaseModel 类。
        
        设计规范：
        1. 必须使用 Annotated[type, description] 或 Annotated[type, Field(description=...)] 标注参数。
        2. 自动跳过 self 和 cls 参数（适配类方法或实例方法）。
        3. 自动识别默认值，若无默认值则标记为必填 (...)。
        
        参数:
            func: 目标函数。
            
        返回:
            type[BaseModel]: 动态创建的模型类，类名为 "函数名Params"。
        """
        # 获取目标函数的签名对象，包含所有参数信息
        sig = inspect.signature(func)
        # 用于收集字段定义的字典：字段名 -> (类型注解, Field 对象)
        fields: dict[str, tuple[object, object]] = {}

        # 遍历函数签名中的每一个参数
        for name, param in sig.parameters.items():
            # 跳过类方法中的 self 或静态方法中的 cls，它们不属于外部输入
            if name in ("self", "cls"):
                continue

            # 解析参数上的 Annotated 注解，提取真正的类型与描述信息
            annotation, description = _parse_annotated_contract(
                annotation=cast(object, param.annotation),
                func=func,
                field_name=name,
                kind_label="parameter",
            )

            # 判断参数是否有默认值
            param_default = cast(object, param.default)
            has_default = param_default != inspect.Parameter.empty
            # 若有默认值则使用之，否则使用 Pydantic 的占位符 ... 表示必填
            default_val: object = param_default if has_default else ...

            # 构造 Pydantic Field 对象，将类型、默认值与描述一并封装
            fields[name] = (
                annotation,
                Field(default=default_val, description=description),
            )

        # 动态创建 Pydantic 模型类
        model = create_model(
            f"{func.__name__.capitalize()}Params",
            __config__=None,
            __doc__= None,
            __base__ = None,
            __module__=func.__module__,  # 保持与原函数同一模块，便于序列化与导入
            __validators__ = None,
            __cls_kwargs__ = None,
            __qualname__ = None,
            **fields
        )
        # 重新构建模型，确保前向引用等高级特性被正确处理
        _ = model.model_rebuild()
        return model

    @staticmethod
    def func_to_output_model(func: Callable[P, R]) -> type[BaseModel]:
        """
        解析函数返回值注解，返回一个包装了 'result' 字段的 Pydantic Model 类。
        
        设计意图：
        统一所有工具的输出格式为 {"result": ...}，便于 LLM 解析和系统流水线处理。
        
        参数:
            func: 目标函数。
            
        返回:
            type[BaseModel]: 动态创建的输出模型类，类名为 "函数名Result"。
        """
        return_annotation = cast(object, inspect.signature(func).return_annotation)
        # 解析返回值的 Annotated 注解
        annotation, description = _parse_annotated_contract(
            annotation=return_annotation,
            func=func,
            field_name="return",
            kind_label="return",
        )

        # 构造 result 字段定义
        result: object =(annotation, Field(default=..., description=description))
        model = create_model(
            f"{func.__name__.capitalize()}Result",
            __module__=func.__module__,
            result=result
        )
        _ = model.model_rebuild()
        return model

    @staticmethod
    def model_to_schema(
        model: type[BaseModel],
        is_input: bool = True,
        func: Callable[P, R] | None = None,
    ) -> dict[str, object]:
        """
        将 Pydantic Model 转换为 LLM 友好的 JSON Schema。
        
        该方法会对标准 JSON Schema 进行裁剪和优化：
        1. 移除冗余的 title 字段。
        2. 确保每个字段都有 description（即使 Pydantic 有时会丢失）。
        3. 处理 Optional 类型的 nullability，使 LLM 更易理解。
        
        参数:
            model: Pydantic 模型类。
            is_input: 是否为输入 Schema。
            func: 原始函数，用于辅助提取参数元数据。
            
        返回:
            dict[str, object]: 优化后的 JSON Schema 字典。
        """
        # 获取标准 JSON Schema
        schema = cast(dict[str, object], model.model_json_schema())
        # 移除 title，因为 LLM 通常不需要这个字段，且它会占用 Token
        _ = schema.pop("title", None)
        
        if "properties" not in schema:
            schema["properties"] = {}

        if is_input and func:
            # --- 输入 Schema 特有的 LLM 友好化处理 ---
            sig = inspect.signature(func)
            parameter_specs: list[dict[str, object]] = []
            for name, param in sig.parameters.items():
                if name in ("self", "cls"):
                    continue

                # 显式重新解析 Annotated 以获取描述
                _, description = _parse_annotated_contract(
                    annotation=cast(object, param.annotation),
                    func=func,
                    field_name=name,
                    kind_label="parameter",
                )

                # 收集参数规格，用于后续 Schema 规范化
                parameter_specs.append({
                    "name": name,
                    "description": description,
                    "is_optional": _is_optional_annotation(cast(object, param.annotation)),
                    "has_default": cast(object, param.default) != inspect.Parameter.empty,
                })
            # 执行输入 Schema 规范化逻辑
            return _normalize_input_schema_for_llm(schema, parameter_specs)
        else:
            # --- 输出 Schema 处理 ---
            properties = cast(dict[str, object], schema.get("properties", {}))
            assert isinstance(properties, Mapping)
            result_schema = properties.get("result")
            if isinstance(result_schema, dict):
                if func:
                    # 显式提取输出描述以确保注入到 result 字段
                    return_annotation = cast(
                        object, inspect.signature(func).return_annotation
                    )
                    _, description = _parse_annotated_contract(
                        annotation=return_annotation,
                        func=func,
                        field_name="return",
                        kind_label="return",
                    )
                    result_schema["description"] = description
                
                # 移除顶层的可选性包装（如 Union[T, None] 转为 T），简化输出描述
                properties["result"] = _strip_top_level_nullability(cast(dict[str, object], result_schema))
            
            schema["properties"] = properties
            schema["required"] = ["result"]
            return schema

    @staticmethod
    def validate_payload(model: type[BaseModel], payload: object) -> BaseModel:
        """
        验证输入数据 (Payload) 是否符合指定的模型定义。
        
        参数:
            model: Pydantic 模型类。
            payload: 待验证的原始字典数据。
            
        返回:
            BaseModel: 验证通过后的模型实例。
            
        异常:
            ValidationError: 数据不合法时抛出。
        """
        return model.model_validate(payload)

    @staticmethod
    def serialize_instance(model: type[BaseModel], instance: object) -> Serializable:
        """
        将原始计算结果验证并序列化为标准输出字典格式。
        
        该方法支持两种传入形式：
        1. 原始值 (如 int, str, list): 自动包装为 {"result": value}。
        2. 已包装好的字典: 直接校验。
        
        参数:
            model: 输出模型类 (Output Model)。
            instance: 待序列化的原始实例或结果。
            
        返回:
            dict[str, object]: 符合 JSON Schema 的序列化字典。
        """
        if not isinstance(instance, dict) or "result" not in instance:
            # 如果不是已经包装好的结构，进行包装
            obj = model.model_validate({"result": instance})
        else:
            obj = model.model_validate(cast(dict[str, object], instance))
        # 导出为 JSON 兼容的字典格式
        return cast(Serializable, obj.model_dump(mode="json"))


# --- 内部辅助函数 ---

def _parse_annotated_contract(
    annotation: object,
    func: Callable[P, R],
    field_name: str,
    kind_label: str,
) -> tuple[object, str]:
    """
    解析 Annotated 注解，提取底层的 Python 类型和描述字符串。
    
    设计要求：
    所有受本系统管理的函数参数和返回值必须使用 Annotated[Type, "description"] 形式。
    
    异常提示：
    若未按规范标注，会抛出详细的 TypeError 或 ValueError，包含源码位置，便于开发者修复。
    """
    try:
        # 尝试解包以获取原始函数（处理被装饰器包装的情况）
        raw_func = cast(Callable[..., object], inspect.unwrap(func))
        source_file = inspect.getsourcefile(raw_func)
        _, line_number = inspect.getsourcelines(raw_func)
    except Exception:
        source_file = "unknown"
        line_number = "unknown"
    
    # 构造错误发生的上下文位置信息
    location = f"File \"{source_file}\", line {line_number}, in {func.__qualname__}"

    # 1. 强制要求类型注解
    if annotation == inspect.Signature.empty:
        raise TypeError(f"{location}: {field_name} must use Annotated[...] and cannot omit type annotation")
    # 2. 强制要求使用 Annotated
    if get_origin(annotation) is not Annotated:
        raise TypeError(f"{location}: {field_name} must use Annotated[...] for {kind_label} schema parsing")
    
    # 提取 Annotated 的参数列表
    args = cast(tuple[object, ...], get_args(annotation))
    parsed_annotation = args[0]  # 第一个参数是真正的类型
    description: str | None = None
    
    # 遍历后续元数据，寻找描述信息（支持字符串或 Pydantic FieldInfo）
    for metadata in args[1:]:
        if isinstance(metadata, FieldInfo) and metadata.description:
            description = metadata.description.strip()
            break
        elif isinstance(metadata, str) and metadata.strip():
            description = metadata.strip()
            break
            
    # 3. 强制要求提供描述
    if not description:
        raise ValueError(f"{location}: {field_name} must provide description via Field(description=...) or Annotated string")
    
    # 4. 递归验证类型是否符合 Serializable 约束
    try:
        validate_serializable_type(parsed_annotation)
    except TypeError as e:
        raise TypeError(f"{location}: {field_name} is not serializable: {e}") from e

    return parsed_annotation, description

def _normalize_input_schema_for_llm(
    schema: dict[str, object],
    parameter_specs: list[dict[str, object]],
) -> dict[str, object]:
    """
    针对 LLM 使用场景规范化输入 Schema。
    
    优化动作：
    1. 注入显式的描述 (description)。
    2. 移除 default 字段（LLM 往往会因 default 而产生幻觉或困惑，由系统在调用层处理默认值）。
    3. 移除 title 字段。
    4. 对可选字段移除顶层的 null 类型包装。
    5. 精准维护 required 字段列表。
    """
    properties = cast(dict[str, object], schema.get("properties", {}))
    required_fields: list[str] = []
    
    for spec in parameter_specs:
        name = cast(str, spec["name"])
        field_schema = properties.get(name)
        if isinstance(field_schema, dict):
            normalized_field_schema = cast(dict[str, object], field_schema)
            # 移除不必要的元数据
            _ = normalized_field_schema.pop("default", None)
            _ = normalized_field_schema.pop("title", None)
            # 显式注入描述，防止 Pydantic model_json_schema 丢失或将其放入 $defs
            normalized_field_schema["description"] = spec["description"]
            # 简化可选类型的 Schema 结构
            if spec["is_optional"]:
                normalized_field_schema = _strip_top_level_nullability(
                    normalized_field_schema
                )
            properties[name] = normalized_field_schema
            
        # 只有既没有默认值也不是可选类型的字段，才是必填的
        if not spec["is_optional"] and not spec["has_default"]:
            required_fields.append(name)
            
    schema["required"] = required_fields
    schema["properties"] = properties
    return schema

def _strip_top_level_nullability(field_schema: dict[str, object]) -> dict[str, object]:
    """
    剥离 JSON Schema 顶层的可空性 (nullability)。
    
    例如将 {"anyOf": [{"type": "string"}, {"type": "null"}]} 简化为 {"type": "string"}。
    这样做是为了减小 Schema 体积并让 LLM 聚焦于核心类型，同时也避免了一些 LLM 对 null 类型的解析歧义。
    """
    for union_key in ("anyOf", "oneOf"):
        union_items = field_schema.get(union_key)
        if isinstance(union_items, list):
            union_items_list = cast(list[object], union_items)
            # 过滤掉类型为 null 的项
            non_null_items: list[dict[str, object]] = []
            for item in union_items_list:
                if isinstance(item, dict):
                    # 显式检查并转换
                    d_item = cast(dict[str, object], item)
                    if d_item.get("type") != "null":
                        non_null_items.append(d_item)
            
            # 如果存在 null 项且剩余项不为空
            if len(non_null_items) < len(union_items_list):
                if len(non_null_items) == 1:
                    # 如果只剩一个非空项，直接提升该项的内容
                    merged = dict(non_null_items[0])
                    for k, v in field_schema.items():
                        if k != union_key:
                            merged[k] = v
                    field_schema = merged
                else:
                    # 否则保留过滤后的非空项列表
                    field_schema[union_key] = non_null_items
                    
    # 处理 type 字段为列表的情况，如 ["string", "null"]
    expected_type = field_schema.get("type")
    if isinstance(expected_type, list):
        expected_type_list = cast(list[object], expected_type)
        non_null_types = [t for t in expected_type_list if t != "null"]
        if len(non_null_types) == 1:
            field_schema["type"] = non_null_types[0]
        elif len(non_null_types) > 1:
            field_schema["type"] = non_null_types
        
    return field_schema

def _is_optional_annotation(annotation: object) -> bool:
    """
    判断一个类型注解是否为“可选”类型（即是否包含 None）。
    支持 Union[T, None], T | None 以及被 Annotated 包装后的这些形式。
    """
    # 1. 处理 Annotated[T, ...] 包装的情况
    if get_origin(annotation) is Annotated:
        annotation = cast(tuple[object, ...], get_args(annotation))[0]
        
    # 2. 获取基准类型
    origin = get_origin(annotation)
    
    # 3. 检查是否为联合类型 (Union 或 UnionType)
    if origin is not UnionType and str(origin) != "typing.Union":
        return False
        
    # 4. 检查联合类型的参数中是否包含 NoneType (即 None)
    return any(arg is NoneType for arg in cast(tuple[object, ...], get_args(annotation)))
